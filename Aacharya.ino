// Aacharya keychain: touch, ask by voice, hear the answer.
//
// Flow:  touch -> record a few seconds -> send WAV to the bridge server
//        -> bridge runs speech-to-text, AyurParam, safety check, text-to-speech
//        -> keychain plays the spoken answer.
//
// Made for elderly users: one touch to ask, a big countdown on screen,
// and a touch right after an answer plays it again.

#include <Arduino_GFX_Library.h>
#include <ESP_I2S.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <Preferences.h>
#include "pins.h"

// Wi-Fi name, password and bridge URL are saved on the device itself
// (set them from the installer page in Chrome). An optional config.h can
// give defaults for people who build with Arduino IDE.
#if __has_include("config.h")
#include "config.h"
#endif
#ifndef WIFI_SSID
#define WIFI_SSID ""
#endif
#ifndef WIFI_PASS
#define WIFI_PASS ""
#endif
#ifndef BRIDGE_URL
#define BRIDGE_URL ""
#endif

#define FW_VERSION "1.0"

#define SAMPLE_RATE 16000
#define RECORD_SECONDS 5        // used when PSRAM is available
#define RECORD_SECONDS_SMALL 3  // fallback without PSRAM
#define REPEAT_WINDOW_MS 8000   // touch within this time after an answer = hear it again
#define VOLUME 1.6f             // software gain for the speaker (1.0 = unchanged)

Arduino_DataBus *bus = new Arduino_ESP32SPI(TFT_DC, TFT_CS, TFT_SCL, TFT_SDA, GFX_NOT_DEFINED);
Arduino_GFX *gfx = new Arduino_GC9A01(bus, TFT_RST, 0, true);

I2SClass mic;
I2SClass spk;

uint8_t *recBuf = nullptr;   // WAV header + PCM
size_t recPcmBytes = 0;
unsigned long lastAnswerAt = 0;
bool hasLastAnswer = false;

Preferences prefs;
String cfgSsid, cfgPass, cfgUrl;
String serialLine;

// ---------- screen ----------

void centerText(const char *text, int y, int size, uint16_t color) {
  gfx->setTextSize(size);
  gfx->setTextColor(color);
  int16_t x1, y1;
  uint16_t w, h;
  gfx->getTextBounds(text, 0, 0, &x1, &y1, &w, &h);
  gfx->setCursor((240 - w) / 2, y);
  gfx->print(text);
}

void screen(const char *big, const char *small = "", uint16_t color = RGB565_WHITE) {
  gfx->fillScreen(RGB565_BLACK);
  centerText(big, 95, 3, color);
  centerText(small, 140, 2, RGB565_LIGHTGREY);
}

// ---------- sound ----------

void beep(int ms = 120, int halfPeriod = 20) {
  int16_t buf[160];
  int loops = ms * SAMPLE_RATE / 1000 / 160;
  for (int n = 0; n < loops; n++) {
    for (int i = 0; i < 160; i++) buf[i] = ((i / halfPeriod) % 2) ? 5000 : -5000;
    spk.write((uint8_t *)buf, sizeof(buf));
  }
}

void playPcm(int16_t *samples, size_t count) {
  for (size_t i = 0; i < count; i++) {
    float v = samples[i] * VOLUME;
    if (v > 32767) v = 32767;
    if (v < -32768) v = -32768;
    samples[i] = (int16_t)v;
  }
  spk.write((uint8_t *)samples, count * 2);
}

// ---------- WAV ----------

void writeWavHeader(uint8_t *h, uint32_t pcmBytes) {
  uint32_t byteRate = SAMPLE_RATE * 2;
  memcpy(h, "RIFF", 4);
  uint32_t v = 36 + pcmBytes; memcpy(h + 4, &v, 4);
  memcpy(h + 8, "WAVEfmt ", 8);
  v = 16; memcpy(h + 16, &v, 4);
  uint16_t s = 1; memcpy(h + 20, &s, 2);       // PCM
  s = 1; memcpy(h + 22, &s, 2);                // mono
  v = SAMPLE_RATE; memcpy(h + 24, &v, 4);
  memcpy(h + 28, &byteRate, 4);
  s = 2; memcpy(h + 32, &s, 2);                // block align
  s = 16; memcpy(h + 34, &s, 2);               // bits
  memcpy(h + 36, "data", 4);
  memcpy(h + 40, &pcmBytes, 4);
}

// ---------- settings (saved on the device) ----------

void loadConfig() {
  prefs.begin("aacharya", true);
  cfgSsid = prefs.getString("ssid", WIFI_SSID);
  cfgPass = prefs.getString("pass", WIFI_PASS);
  cfgUrl = prefs.getString("url", BRIDGE_URL);
  prefs.end();
  while (cfgUrl.endsWith("/")) cfgUrl.remove(cfgUrl.length() - 1);
}

bool isConfigured() { return cfgSsid.length() > 0 && cfgUrl.length() > 0; }

// The installer page talks to the device over USB:
//   "PING\n"                       -> device replies with its status
//   "CFG\t<ssid>\t<pass>\t<url>\n" -> device saves settings and restarts
void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c != '\n') {
      if (serialLine.length() < 300) serialLine += c;
      continue;
    }
    String line = serialLine;
    serialLine = "";
    if (line == "PING") {
      Serial.printf("AACHARYA %s ssid=%s url=%s wifi=%s\n", FW_VERSION, cfgSsid.c_str(),
                    cfgUrl.c_str(), WiFi.status() == WL_CONNECTED ? "ok" : "no");
    } else if (line.startsWith("CFG\t")) {
      int a = line.indexOf('\t', 4);
      int b = a < 0 ? -1 : line.indexOf('\t', a + 1);
      if (a < 0 || b < 0) {
        Serial.println("ERR format");
        continue;
      }
      prefs.begin("aacharya", false);
      prefs.putString("ssid", line.substring(4, a));
      prefs.putString("pass", line.substring(a + 1, b));
      prefs.putString("url", line.substring(b + 1));
      prefs.end();
      Serial.println("OK saved");
      screen("Save ho gaya", "restart...", RGB565_GREEN);
      delay(800);
      ESP.restart();
    }
  }
}

// ---------- network ----------

void connectWiFi() {
  if (!isConfigured()) {
    screen("Setup karein", "laptop se jodein", RGB565_YELLOW);
    return;
  }
  screen("Namaste", "WiFi jod raha hoon");
  WiFi.mode(WIFI_STA);
  WiFi.begin(cfgSsid.c_str(), cfgPass.c_str());
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 20000) {
    handleSerial();
    delay(300);
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("WiFi OK, IP: ");
    Serial.println(WiFi.localIP());
  } else {
    screen("WiFi nahi", "setup dekhiye", RGB565_RED);
    delay(3000);
  }
}

// Sends `body` (or nothing, for GET) and plays the WAV that comes back.
bool requestAndPlay(const char *path, uint8_t *body, size_t bodyLen) {
  if (WiFi.status() != WL_CONNECTED) connectWiFi();
  if (WiFi.status() != WL_CONNECTED) return false;

  String url = cfgUrl + path;
  HTTPClient http;
  WiFiClient plain;
  WiFiClientSecure secure;
  if (url.startsWith("https")) {
    secure.setInsecure();
    http.begin(secure, url);
  } else {
    http.begin(plain, url);
  }
  http.setTimeout(120000);  // the model can take a while

  int code;
  if (body) {
    http.addHeader("Content-Type", "audio/wav");
    code = http.POST(body, bodyLen);
  } else {
    code = http.GET();
  }
  Serial.printf("HTTP %d\n", code);
  if (code != 200) {
    http.end();
    return false;
  }

  WiFiClient *stream = http.getStreamPtr();
  int remaining = http.getSize();  // -1 if unknown
  uint8_t header[44];
  size_t got = 0;
  unsigned long t0 = millis();
  while (got < 44 && millis() - t0 < 10000) {
    if (stream->available()) got += stream->readBytes(header + got, 44 - got);
    else delay(2);
  }
  if (remaining > 0) remaining -= got;

  screen("Suniye", "jawab chal raha hai", RGB565_GREEN);
  static int16_t chunk[512];
  uint8_t *bytes = (uint8_t *)chunk;
  size_t carry = 0;  // keep samples aligned to 2 bytes
  t0 = millis();
  while (http.connected() && (remaining > 0 || remaining == -1)) {
    size_t avail = stream->available();
    if (avail) {
      size_t want = sizeof(chunk) - carry;
      if (remaining > 0 && (int)want > remaining) want = remaining;
      if (want > avail) want = avail;
      size_t n = stream->readBytes(bytes + carry, want);
      if (remaining > 0) remaining -= n;
      size_t total = carry + n;
      size_t even = total & ~1u;
      playPcm(chunk, even / 2);
      carry = total - even;
      if (carry) bytes[0] = bytes[even];
      t0 = millis();
    } else {
      if (millis() - t0 > 15000) break;
      delay(1);
    }
  }
  http.end();
  return true;
}

// ---------- main actions ----------

void askQuestion() {
  int seconds = recBuf && recPcmBytes == (size_t)RECORD_SECONDS * SAMPLE_RATE * 2
                    ? RECORD_SECONDS : RECORD_SECONDS_SMALL;
  beep(150, 16);

  int16_t *pcm = (int16_t *)(recBuf + 44);
  size_t perSecond = SAMPLE_RATE * 2;
  for (int s = 0; s < seconds; s++) {
    char num[4];
    snprintf(num, sizeof(num), "%d", seconds - s);
    screen(num, "Boliye...", RGB565_YELLOW);
    size_t done = 0;
    while (done < perSecond) {
      done += mic.readBytes((char *)pcm + s * perSecond + done, perSecond - done);
    }
  }
  beep(80, 10);

  size_t pcmBytes = seconds * perSecond;
  writeWavHeader(recBuf, pcmBytes);
  screen("Soch raha", "hoon...", RGB565_CYAN);

  if (requestAndPlay("/ask", recBuf, 44 + pcmBytes)) {
    hasLastAnswer = true;
    lastAnswerAt = millis();
    screen("Phir sunein?", "chhuiye", RGB565_WHITE);
  } else {
    screen("Network", "dikkat hai", RGB565_RED);
    beep(100); delay(100); beep(100);
    delay(2500);
    screen("Chhuiye", "aur boliye");
  }
}

void repeatAnswer() {
  screen("Phir se", "suna raha hoon", RGB565_GREEN);
  if (!requestAndPlay("/last", nullptr, 0)) screen("Network", "dikkat hai", RGB565_RED);
  lastAnswerAt = millis();
  screen("Phir sunein?", "chhuiye", RGB565_WHITE);
}

void setup() {
  Serial.begin(115200);
  pinMode(TOUCH_PIN, INPUT);
  gfx->begin();

  mic.setPins(MIC_SCK, MIC_WS, -1, MIC_SD);
  mic.begin(I2S_MODE_STD, SAMPLE_RATE, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);
  spk.setPins(SPK_BCLK, SPK_LRC, SPK_DIN);
  spk.begin(I2S_MODE_STD, SAMPLE_RATE, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);

  // Recording buffer: PSRAM if the board has it, otherwise a shorter clip in normal RAM.
  recPcmBytes = (size_t)RECORD_SECONDS * SAMPLE_RATE * 2;
  recBuf = (uint8_t *)ps_malloc(44 + recPcmBytes);
  if (!recBuf) {
    recPcmBytes = (size_t)RECORD_SECONDS_SMALL * SAMPLE_RATE * 2;
    recBuf = (uint8_t *)malloc(44 + recPcmBytes);
  }
  if (!recBuf) {
    screen("Memory", "kam hai", RGB565_RED);
    while (true) delay(1000);
  }

  loadConfig();
  connectWiFi();
  if (isConfigured()) screen("Chhuiye", "aur boliye");
}

void loop() {
  handleSerial();
  if (!isConfigured()) {
    delay(30);
    return;
  }
  if (hasLastAnswer && millis() - lastAnswerAt > REPEAT_WINDOW_MS && lastAnswerAt != 0) {
    lastAnswerAt = 0;
    screen("Chhuiye", "aur boliye");
  }

  if (digitalRead(TOUCH_PIN) == HIGH) {
    while (digitalRead(TOUCH_PIN) == HIGH) delay(10);  // wait for release
    if (hasLastAnswer && lastAnswerAt != 0 && millis() - lastAnswerAt <= REPEAT_WINDOW_MS) {
      repeatAnswer();
    } else {
      askQuestion();
    }
  }
  delay(30);
}
