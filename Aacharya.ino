// Aacharya keychain: touch, ask by voice, hear the answer.
//
// Flow:  touch -> record a few seconds -> send WAV to the bridge server
//        -> bridge: speech-to-text, the Aacharya brain (agents + retrieval + safety), text-to-speech
//        -> keychain plays the spoken answer.
//
// Made for elderly users: one touch to ask, a big countdown on screen, friendly eyes that move,
// and a touch right after an answer plays it again. When Aacharya asks a question back
// (header X-Aacharya-Next: listen) it listens again by itself, no touch needed.
//
// Touch (TTP223, active HIGH on GPIO13):
//   short touch                 ask a question (or hear the last answer again, right after one)
//   hold about two seconds      power off (deep sleep); hold again to wake it up
//   not used for ten minutes    power off by itself, to save the battery
//
// Not built yet: the wake word "Hey Aacharya". It needs a small always-on model on the device; touch-to-talk is
// used until then.

#include <Arduino_GFX_Library.h>
#include <ESP_I2S.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <Preferences.h>
#include <esp_sleep.h>
#include <driver/rtc_io.h>
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"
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

#define FW_VERSION "2.0"

#define SAMPLE_RATE 16000
#define RECORD_SECONDS 5          // used when PSRAM is available
#define RECORD_SECONDS_SMALL 3    // fallback without PSRAM
#define REPEAT_WINDOW_MS 8000     // touch within this time after an answer = hear it again
#define VOLUME 1.6f               // software gain for the speaker (1.0 = unchanged)
#define HTTP_TIMEOUT_MS 60000     // HTTPClient keeps this in 16 bits (65 s at most). The bridge answers within ~50 s: STT + model (28 s limit) + TTS
#define LONG_PRESS_HINT_MS 1000   // "keep holding" appears
#define LONG_PRESS_MS 2200        // power off
#define WAKE_HOLD_MS 1200         // a wake-up touch must be held this long (a bump in a pocket is ignored)
#define IDLE_SLEEP_MS (10UL * 60UL * 1000UL)
#define MAX_FOLLOWUPS 6           // questions Aacharya may ask back in a row without a touch

Arduino_DataBus *bus = new Arduino_ESP32SPI(TFT_DC, TFT_CS, TFT_SCL, TFT_SDA, GFX_NOT_DEFINED);
Arduino_GFX *gfx = new Arduino_GC9A01(bus, TFT_RST, 0, true);

I2SClass mic;
I2SClass spk;

uint8_t *recBuf = nullptr;   // WAV header + PCM
size_t recPcmBytes = 0;
unsigned long lastAnswerAt = 0;
unsigned long lastActivityAt = 0;
bool hasLastAnswer = false;
bool nextIsListen = false;   // the bridge said: ask the person to answer, listen again
String deviceId;

Preferences prefs;
String cfgSsid, cfgPass, cfgUrl;
String serialLine;

// ====================================================================================================
// Screen. Only the UI task draws; everything else just says what it wants to show.
// ====================================================================================================

enum UiMode : uint8_t { UI_SPLASH, UI_TEXT, UI_EYES, UI_OFF };
enum Expr : uint8_t { EX_IDLE, EX_LISTEN, EX_THINK, EX_SPEAK, EX_SLEEPY };

struct UiState {
  UiMode mode = UI_TEXT;
  Expr expr = EX_IDLE;
  char l1[28] = "";
  char l2[28] = "";
  uint16_t color = RGB565_WHITE;
  uint32_t version = 1;
};
UiState ui;
SemaphoreHandle_t uiLock;
volatile bool uiIsOff = false;

static void uiSet(UiMode m, Expr e, const char *a, const char *b, uint16_t c) {
  xSemaphoreTake(uiLock, portMAX_DELAY);
  ui.mode = m;
  ui.expr = e;
  strlcpy(ui.l1, a ? a : "", sizeof(ui.l1));
  strlcpy(ui.l2, b ? b : "", sizeof(ui.l2));
  ui.color = c;
  ui.version++;
  xSemaphoreGive(uiLock);
}

// Big word and a small line under it (set-up messages, errors).
void screen(const char *big, const char *small = "", uint16_t color = RGB565_WHITE) {
  uiSet(UI_TEXT, EX_IDLE, big, small, color);
}
// The face, with one line of text under it.
void face(Expr e, const char *caption = "", uint16_t color = RGB565_WHITE) {
  uiSet(UI_EYES, e, caption, "", color);
}
// Only the caption changes (a countdown): the eyes keep moving without a restart.
void caption(const char *text, uint16_t color = RGB565_WHITE) {
  xSemaphoreTake(uiLock, portMAX_DELAY);
  strlcpy(ui.l1, text, sizeof(ui.l1));
  ui.color = color;
  xSemaphoreGive(uiLock);
}

static void centerText(const char *text, int y, int size, uint16_t color) {
  gfx->setTextSize(size);
  gfx->setTextColor(color);
  int16_t x1, y1;
  uint16_t w, h;
  gfx->getTextBounds(text, 0, 0, &x1, &y1, &w, &h);
  gfx->setCursor((240 - w) / 2, y);
  gfx->print(text);
}

static const int EYE_Y = 100, EYE_LX = 72, EYE_RX = 168, EYE_R = 36;

static void drawEye(int cx, float open, int gx, int gy, uint16_t iris, Expr e, float t) {
  gfx->fillRect(cx - 46, EYE_Y - 46, 92, 92, RGB565_BLACK);
  int ry = (int)(EYE_R * open);
  if (ry < 3) {                                   // closed: a line
    gfx->fillRect(cx - EYE_R, EYE_Y - 1, 2 * EYE_R, 3, RGB565_WHITE);
    return;
  }
  gfx->fillEllipse(cx, EYE_Y, EYE_R, ry, RGB565_WHITE);
  int ir = (e == EX_LISTEN) ? 20 : (e == EX_THINK ? 14 : 17);
  int iry = (int)(ir * open);
  int px = cx + gx, py = EYE_Y + (int)(gy * open);
  gfx->fillEllipse(px, py, ir, iry < 2 ? 2 : iry, iris);
  gfx->fillEllipse(px, py, ir / 2, (ir / 2) * open < 2 ? 2 : (int)((ir / 2) * open), RGB565_BLACK);
  if (open > 0.6f) gfx->fillCircle(px - ir / 3, py - ir / 3, 3, RGB565_WHITE);   // a little shine
  if (e == EX_SPEAK) {                            // happy, slightly squinting eyes that move with the voice
    int lid = 30 + (int)(3 * sinf(t * 7.0f));
    gfx->fillEllipse(cx, EYE_Y + lid, EYE_R + 6, 22, RGB565_BLACK);
  } else if (e == EX_SLEEPY) {                    // heavy upper lids
    gfx->fillRect(cx - EYE_R - 2, EYE_Y - EYE_R - 2, 2 * EYE_R + 4, EYE_R - 8, RGB565_BLACK);
  }
}

static uint16_t irisColor(Expr e, uint16_t asked) {
  switch (e) {
    case EX_LISTEN: return RGB565_YELLOW;
    case EX_THINK:  return RGB565_CYAN;
    case EX_SPEAK:  return RGB565_GREEN;
    case EX_SLEEPY: return 0x7BEF;
    default:        return 0x04FF;                // a calm blue
  }
}

// The only task that talks to the display.
static void uiTask(void *) {
  uint32_t drawn = 0;
  UiMode lastMode = UI_TEXT;
  float t = 0;
  float gx = 0, gy = 0, tx = 0, ty = 0;           // gaze now and where it is going
  unsigned long nextGaze = 0, nextBlink = 2500, splashAt = 0;
  unsigned long blinkAt = millis() - 10000UL;     // no blink right at the start
  char shownCaption[28] = "";
  uint16_t shownColor = 0;
  for (;;) {
    UiState s;
    xSemaphoreTake(uiLock, portMAX_DELAY);
    s = ui;
    xSemaphoreGive(uiLock);
    unsigned long now = millis();

    if (s.mode == UI_OFF) {
      if (!uiIsOff) {
        gfx->fillScreen(RGB565_BLACK);
        gfx->displayOff();
        uiIsOff = true;
      }
      vTaskDelay(pdMS_TO_TICKS(100));
      continue;
    }
    if (uiIsOff) {
      gfx->displayOn();
      uiIsOff = false;
      drawn = 0;
    }

    if (s.mode != lastMode) {                     // a different kind of screen: start clean
      gfx->fillScreen(RGB565_BLACK);
      lastMode = s.mode;
      shownCaption[0] = 0;
      drawn = 0;
    }

    if (s.mode == UI_TEXT) {
      if (s.version != drawn) {
        gfx->fillScreen(RGB565_BLACK);
        centerText(s.l1, 95, 3, s.color);
        centerText(s.l2, 140, 2, RGB565_LIGHTGREY);
        drawn = s.version;
      }
      vTaskDelay(pdMS_TO_TICKS(80));
      continue;
    }

    if (s.mode == UI_SPLASH) {
      if (s.version != drawn) {
        drawn = s.version;
        splashAt = now;
      }
      float k = (now - splashAt) / 1100.0f;       // fade the name in
      if (k > 1) k = 1;
      uint8_t r = (uint8_t)(255 * k), g = (uint8_t)(140 * k), b = (uint8_t)(20 * k);
      uint16_t c = gfx->color565(r, g, b);
      gfx->fillRect(0, 70, 240, 60, RGB565_BLACK);
      centerText("Aacharya", 78, 4, c);
      if (k >= 1) centerText("Ayurveda saathi", 140, 2, RGB565_LIGHTGREY);
      vTaskDelay(pdMS_TO_TICKS(60));
      continue;
    }

    // ---- the eyes
    drawn = s.version;
    if (strcmp(shownCaption, s.l1) != 0 || shownColor != s.color) {
      gfx->fillRect(20, 160, 200, 50, RGB565_BLACK);
      centerText(s.l1, 170, 2, s.color);
      strlcpy(shownCaption, s.l1, sizeof(shownCaption));
      shownColor = s.color;
    }

    t += 0.07f;
    if (s.expr == EX_THINK) {                     // eyes wander in a slow circle
      tx = 12 * cosf(t * 1.3f);
      ty = -8 + 6 * sinf(t * 1.3f);
    } else if (s.expr == EX_LISTEN) {
      tx = 0; ty = 0;
    } else if (now >= nextGaze) {                 // idle: look somewhere new now and then
      tx = (float)((int)(esp_random() % 25) - 12);
      ty = (float)((int)(esp_random() % 15) - 7);
      nextGaze = now + 1200 + esp_random() % 2800;
    }
    gx += (tx - gx) * 0.35f;
    gy += (ty - gy) * 0.35f;

    float open = (s.expr == EX_SLEEPY) ? 0.8f : 1.0f;
    if (now >= nextBlink) {
      blinkAt = now;
      nextBlink = now + 2500 + esp_random() % 3500;
    }
    unsigned long since = now - blinkAt;
    if (since < 220) {                            // a blink takes about 0.2 s
      float p = since / 220.0f;
      float closing = p < 0.5f ? p * 2 : (1 - p) * 2;
      open *= (1.0f - 0.92f * closing);
    }
    uint16_t iris = irisColor(s.expr, s.color);
    drawEye(EYE_LX, open, (int)gx, (int)gy, iris, s.expr, t);
    drawEye(EYE_RX, open, (int)gx, (int)gy, iris, s.expr, t);
    vTaskDelay(pdMS_TO_TICKS(55));
  }
}

// ====================================================================================================
// Sound
// ====================================================================================================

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

// ====================================================================================================
// Settings (saved on the device)
// ====================================================================================================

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
      Serial.printf("AACHARYA %s ssid=%s url=%s wifi=%s id=%s\n", FW_VERSION, cfgSsid.c_str(),
                    cfgUrl.c_str(), WiFi.status() == WL_CONNECTED ? "ok" : "no", deviceId.c_str());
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

// ====================================================================================================
// Network
// ====================================================================================================

void connectWiFi() {
  if (!isConfigured()) {
    screen("Setup karein", "laptop se jodein", RGB565_YELLOW);
    return;
  }
  screen("Namaste", "WiFi jod raha hoon");
  Serial.printf("WIFI connecting to ssid=%s\n", cfgSsid.c_str());
  WiFi.mode(WIFI_STA);
  WiFi.begin(cfgSsid.c_str(), cfgPass.c_str());
  unsigned long start = millis();
  wl_status_t lastStatus = (wl_status_t)255;
  while (WiFi.status() != WL_CONNECTED && millis() - start < 20000) {
    handleSerial();
    wl_status_t st = WiFi.status();
    if (st != lastStatus) {                       // log every status change, not just the final result
      Serial.printf("WIFI status=%d t=%lums\n", (int)st, millis() - start);
      lastStatus = st;
    }
    delay(300);
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("WiFi OK, IP: ");
    Serial.println(WiFi.localIP());
    Serial.printf("WIFI rssi=%d gw=%s dns=%s\n", WiFi.RSSI(), WiFi.gatewayIP().toString().c_str(),
                  WiFi.dnsIP().toString().c_str());
  } else {
    Serial.printf("WIFI FAILED final_status=%d\n", (int)WiFi.status());
    // status meanings: 1=NO_SSID_AVAIL 4=CONNECT_FAILED 5=CONNECTION_LOST 6=DISCONNECTED 7=IDLE
    screen("WiFi nahi", "setup dekhiye", RGB565_RED);
    delay(3000);
  }
}

// Sends `body` (or nothing, for GET) and plays the WAV that comes back.
// Sets nextIsListen from the X-Aacharya-Next header.
bool requestAndPlay(const char *path, uint8_t *body, size_t bodyLen) {
  nextIsListen = false;
  if (WiFi.status() != WL_CONNECTED) connectWiFi();
  if (WiFi.status() != WL_CONNECTED) return false;

  String url = cfgUrl + path;
  {  // one-line network diagnosis, so a failed request can be understood from the log alone
    String host = url.substring(url.indexOf("://") + 3);
    int cut = host.indexOf('/'); if (cut >= 0) host = host.substring(0, cut);
    cut = host.indexOf(':'); if (cut >= 0) host = host.substring(0, cut);
    IPAddress ip;
    unsigned long dnsT0 = millis();
    int dns = WiFi.hostByName(host.c_str(), ip);
    Serial.printf("NET host=%s dns=%s ip=%s dns_ms=%lu rssi=%d heap=%u maxblock=%u\n", host.c_str(),
                  dns == 1 ? "ok" : "FAIL", ip.toString().c_str(), millis() - dnsT0, WiFi.RSSI(),
                  (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMaxAllocHeap());
  }
  HTTPClient http;
  WiFiClient plain;
  WiFiClientSecure secure;
  if (url.startsWith("https")) {
    secure.setInsecure();
    http.begin(secure, url);
  } else {
    http.begin(plain, url);
  }
  http.setTimeout(HTTP_TIMEOUT_MS);
  http.setConnectTimeout(15000);                  // separate, shorter timeout just for the TCP/TLS handshake
  http.addHeader("X-Device-Id", deviceId);        // the brain keeps one profile and one conversation per device
  const char *wanted[] = {"X-Aacharya-Next"};
  http.collectHeaders(wanted, 1);

  unsigned long reqT0 = millis();
  int code;
  if (body) {
    http.addHeader("Content-Type", "audio/wav");
    code = http.POST(body, bodyLen);
  } else {
    code = http.GET();
  }
  Serial.printf("HTTP %d req_ms=%lu\n", code, millis() - reqT0);
  if (code < 0) {
    char tls[100] = "";
    secure.lastError(tls, sizeof(tls));
    Serial.printf("NETERR %s | tls: %s | heap=%u\n", HTTPClient::errorToString(code).c_str(), tls, (unsigned)ESP.getFreeHeap());
    // negative codes are client/connection-side (e.g. -1 connection refused, -11 timed out):
    // these point at the server not answering / being asleep / TLS failing, not at Wi-Fi.
  } else if (code != 200) {
    Serial.printf("HTTP non-200 from server: %d\n", code);
    // positive non-200 codes (4xx/5xx) mean Wi-Fi + DNS + TLS all worked and the server itself replied with an error.
  }
  if (code != 200) {
    http.end();
    return false;
  }
  nextIsListen = http.header("X-Aacharya-Next").equalsIgnoreCase("listen");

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

  face(EX_SPEAK, "Suniye", RGB565_GREEN);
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

// ====================================================================================================
// Power: long touch = off, long touch again = on
// ====================================================================================================

static void armTouchWake() {
  rtc_gpio_pulldown_en((gpio_num_t)TOUCH_PIN);       // the pad is held low by the TTP223; this keeps it from floating
  rtc_gpio_pullup_dis((gpio_num_t)TOUCH_PIN);
  esp_sleep_enable_ext1_wakeup_io(1ULL << TOUCH_PIN, ESP_EXT1_WAKEUP_ANY_HIGH);
}

void goToSleep() {
  face(EX_SLEEPY, "Alvida", RGB565_ORANGE);
  delay(1400);
  uiSet(UI_OFF, EX_IDLE, "", "", RGB565_BLACK);       // the UI task blanks and switches the display off
  for (int i = 0; i < 30 && !uiIsOff; i++) delay(20);
  mic.end();
  spk.end();
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);
  while (digitalRead(TOUCH_PIN) == HIGH) delay(10);   // a finger still on the pad would wake it again at once
  delay(150);
  armTouchWake();
  esp_deep_sleep_start();
}

// ====================================================================================================
// Main actions
// ====================================================================================================

// Records and sends one question. Returns true if Aacharya asked something back and wants to listen again.
bool askQuestion() {
  int seconds = recBuf && recPcmBytes == (size_t)RECORD_SECONDS * SAMPLE_RATE * 2
                    ? RECORD_SECONDS : RECORD_SECONDS_SMALL;
  beep(150, 16);

  int16_t *pcm = (int16_t *)(recBuf + 44);
  size_t perSecond = SAMPLE_RATE * 2;
  face(EX_LISTEN, "Boliye...", RGB565_YELLOW);
  for (int s = 0; s < seconds; s++) {
    char num[16];
    snprintf(num, sizeof(num), "Boliye... %d", seconds - s);
    caption(num, RGB565_YELLOW);
    size_t done = 0;
    while (done < perSecond) {
      done += mic.readBytes((char *)pcm + s * perSecond + done, perSecond - done);
    }
  }
  beep(80, 10);

  size_t pcmBytes = seconds * perSecond;
  writeWavHeader(recBuf, pcmBytes);
  face(EX_THINK, "Soch raha hoon", RGB565_CYAN);

  if (requestAndPlay("/ask", recBuf, 44 + pcmBytes)) {
    hasLastAnswer = true;
    lastAnswerAt = millis();
    lastActivityAt = millis();
    face(EX_IDLE, nextIsListen ? "Boliye..." : "Phir sunein? chhuiye", RGB565_WHITE);
    return nextIsListen;
  }
  screen("Network", "dikkat hai", RGB565_RED);
  beep(100); delay(100); beep(100);
  delay(2500);
  face(EX_IDLE, "Chhuiye aur boliye");
  return false;
}

// One touch starts a conversation. If Aacharya asks something back it listens again by itself.
void conversation() {
  bool again = askQuestion();
  int n = 0;
  while (again && n < MAX_FOLLOWUPS) {
    n++;
    delay(250);
    again = askQuestion();
  }
  if (!hasLastAnswer) face(EX_IDLE, "Chhuiye aur boliye");
}

void repeatAnswer() {
  face(EX_SPEAK, "Phir se suniye", RGB565_GREEN);
  if (!requestAndPlay("/last", nullptr, 0)) screen("Network", "dikkat hai", RGB565_RED);
  lastAnswerAt = millis();
  lastActivityAt = millis();
  face(EX_IDLE, "Phir sunein? chhuiye");
}

void setup() {
  WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);   // TEMP: disable brownout detector for power debug - remove once confirmed stable
  Serial.begin(115200);
  pinMode(TOUCH_PIN, INPUT);

  // Woken from power-off by a touch: it must be a firm hold, not a bump. Otherwise go straight back to sleep
  // without ever lighting the screen.
  esp_sleep_wakeup_cause_t cause = esp_sleep_get_wakeup_cause();
  if (cause == ESP_SLEEP_WAKEUP_EXT1 || cause == ESP_SLEEP_WAKEUP_EXT0) {
    unsigned long t0 = millis();
    while (digitalRead(TOUCH_PIN) == HIGH && millis() - t0 < WAKE_HOLD_MS) delay(10);
    if (digitalRead(TOUCH_PIN) == LOW) {
      delay(100);
      armTouchWake();
      esp_deep_sleep_start();
    }
    while (digitalRead(TOUCH_PIN) == HIGH) delay(10);   // let go, then start
  }

  uiLock = xSemaphoreCreateMutex();
  gfx->begin();
  gfx->fillScreen(RGB565_BLACK);
  xTaskCreatePinnedToCore(uiTask, "ui", 6144, nullptr, 1, nullptr, 0);

  uiSet(UI_SPLASH, EX_IDLE, "", "", RGB565_WHITE);     // "Aacharya" on power-on
  deviceId = WiFi.macAddress();
  deviceId.replace(":", "");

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
  delay(1700);                                          // let the name show before the Wi-Fi messages
  connectWiFi();
  if (isConfigured()) face(EX_IDLE, "Chhuiye aur boliye");
  lastActivityAt = millis();
}

void loop() {
  handleSerial();
  if (!isConfigured()) {
    delay(30);
    return;
  }
  if (hasLastAnswer && lastAnswerAt != 0 && millis() - lastAnswerAt > REPEAT_WINDOW_MS) {
    lastAnswerAt = 0;
    face(EX_IDLE, "Chhuiye aur boliye");
  }
  if (millis() - lastActivityAt > IDLE_SLEEP_MS) goToSleep();

  if (digitalRead(TOUCH_PIN) == HIGH) {
    unsigned long t0 = millis();
    bool hint = false;
    while (digitalRead(TOUCH_PIN) == HIGH) {
      unsigned long held = millis() - t0;
      if (held >= LONG_PRESS_HINT_MS && !hint) {
        hint = true;
        face(EX_SLEEPY, "Band: pakdiye", RGB565_ORANGE);
      }
      if (held >= LONG_PRESS_MS) goToSleep();            // never returns
      delay(10);
    }
    lastActivityAt = millis();
    if (hasLastAnswer && lastAnswerAt != 0 && millis() - lastAnswerAt <= REPEAT_WINDOW_MS) {
      repeatAnswer();
    } else {
      conversation();
    }
  }
  delay(30);
}