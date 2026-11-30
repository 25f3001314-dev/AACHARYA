# AACHARYA
Your Pocket Ayurvedic Dincharya Assistant
# Aacharya Keychain

A pocket-sized AI companion built on IIT Bombay's **AyurParam** model.
Ask by voice in Hindi or English. Aacharya suggests diet and lifestyle routines (Dinacharya and Ritucharya) based on your Prakriti, the season and the time of day.

Every answer is designed to pass a safety layer. Red-flag symptoms are referred to a doctor, and replies come with classical-text citations.

> **Status: early prototype.** The keychain firmware and the bridge server that connects it to AyurParam are written. They have not yet been tested together on real hardware. Classical-text citations are still planned (see Roadmap).

## What it does (target)

- Voice question in Hindi or English
- Routine suggestions by Prakriti, season and time of day
- Safety layer: red-flag symptoms go to a doctor, not to a routine
- Classical-text citation with every answer
- Round display and touch pad on a keychain body

## How the keychain talks to AyurParam

The ESP32 is too small to run AyurParam or do speech recognition itself, so a small **bridge server** does the heavy work and keeps the API keys off the device.

```
 Keychain (ESP32-S3)                    Bridge server (bridge/server.py)
 ───────────────────                    ───────────────────────────────
 touch pad                              1. Sarvam speech-to-text (Hindi/English)
 record 5 s of voice   ── WAV ──►       2. Safety check: red-flag symptoms
                                           -> "see a doctor / call 108"
                                        3. AyurParam (Hugging Face Space)
                                        4. Keep the answer short (3 sentences)
 play the answer       ◄── WAV ──       5. Sarvam text-to-speech, slightly slower
 round display shows status
```

### Made for elderly users

- **One touch to ask.** Touch the pad, wait for the beep, and speak. A big countdown (5, 4, 3...) shows how long is left.
- **Short, slow answers.** The bridge cuts the answer to three sentences and speaks a little slower than normal.
- **Hear it again.** Touch the pad within 8 seconds after an answer to hear it once more.
- **Safety first.** Questions about chest pain, breathing trouble, fainting, bleeding, stroke or poisoning skip the model and say to see a doctor or call 108.
- **Simple screen words:** "Chhuiye aur boliye" (touch and speak), "Soch raha hoon" (thinking), "Suniye" (listen).

## Bridge server setup

1. Get a Sarvam API key from [dashboard.sarvam.ai](https://dashboard.sarvam.ai).
2. On a laptop on the same Wi-Fi as the keychain:
   ```
   cd bridge
   pip install -r requirements.txt
   export SARVAM_API_KEY=your_key      # Windows: set SARVAM_API_KEY=your_key
   uvicorn server:app --host 0.0.0.0 --port 8000
   ```
3. Open `http://<laptop-ip>:8000/` in a browser. It should show `"ok": true`.
4. Or deploy `bridge/` on Render as a web service (start command `uvicorn server:app --host 0.0.0.0 --port $PORT`) and set `SARVAM_API_KEY` in its Environment tab.

Other settings are in `bridge/.env.example` (language, voice, speaking pace, optional Hugging Face token).

## Hardware

| Part | Role |
| --- | --- |
| ESP32-S3 Super Mini | Main board |
| GC9A01 round display | Screen |
| INMP441 | I2S microphone |
| MAX98357A + 4 ohm 40mm speaker | Audio out |
| TTP223 | Touch pad |
| TP4056 + LiPo 1000mAh | Charging and battery |
| 1N5819 diode, 470uF capacitor | Power protection and smoothing |

## Wiring

| Device pin | ESP32-S3 pin |
| --- | --- |
| Display SCL | GPIO8 |
| Display SDA | GPIO9 |
| Display DC | GPIO10 |
| Display CS | GPIO11 |
| Display RST | GPIO12 |
| Touch OUT | GPIO13 |
| Mic SCK | GPIO4 |
| Mic WS | GPIO2 |
| Mic SD | GPIO1 |
| Amp BCLK | GPIO7 |
| Amp LRC | GPIO6 |
| Amp DIN | GPIO5 |

### Power rails

- **3V3 rail:** ESP32 3V3 pad feeds display VCC, mic VDD and touch VCC.
- **GND rail:** ESP32 GND pad feeds every GND. Mic L/R goes to GND (left channel).
- **BAT+ rail (3.7-4.2 V):** only TP4056 OUT+, amp VIN, the 470uF capacitor and the diode. Nothing else.
- **ESP32 5V pad** gets BAT+ through the 1N5819 diode (silver bar side to the 5V pad).
- **Capacitor:** long leg (+) to VIN, short leg (-) to GND.
- **Battery:** LiPo + red to TP4056 B+, black to B-. TP4056 OUT+ to BAT+, OUT- to GND.
- **Speaker:** amp SPK+ and SPK- to the speaker + and -.

**Check the LiPo plug polarity and the capacitor leg before powering on. Test on USB first, add the battery last.**

## Install on the keychain (easiest way)

1. Open `dist/Aacharya_Installer.html` in **Chrome or Edge on a computer** (it also works offline, everything is inside the file). The file can be shared on WhatsApp.
2. Plug the keychain in with a USB cable and press **Install karein**. Pick the device in the pop-up.
3. When it finishes, fill in Wi-Fi name, password and the bridge address, then press **Save**.
4. The screen shows "Chhuiye aur boliye". Touch and ask.

If the device does not connect, hold the **BOOT** button while plugging the cable in, then try again.

## Firmware setup (Arduino IDE, for developers)

1. Install Arduino IDE and the ESP32 board package **3.x**.
2. Select board **ESP32S3 Dev Module** and enable **USB CDC On Boot**.
3. If your board has PSRAM, enable it under **Tools > PSRAM** (5-second recordings need it; without it the keychain records 3 seconds).
4. Install the library **GFX Library for Arduino** from Library Manager.
5. Put `pins.h`, `Aacharya.ino` and `config.example.h` in a folder named `Aacharya`.
6. Optional: copy `config.example.h` to `config.h` with your Wi-Fi and bridge URL as defaults. Otherwise set them later from the installer page (they are saved on the device).
7. Upload. The screen shows "Namaste", joins Wi-Fi, then "Chhuiye aur boliye". Touch the pad and ask a question.

## Project files

```
Aacharya.ino          keychain firmware: touch, record, send, play
pins.h                pin map
config.example.h      optional default Wi-Fi and bridge URL (copy to config.h)
dist/
  Aacharya_Installer.html   one-file installer for Chrome (firmware inside)
tools/
  installer_template.html   installer page source
  make_installer.py         rebuilds the installer from compiled firmware
bridge/
  server.py           speech-to-text -> safety -> AyurParam -> text-to-speech
  requirements.txt
  .env.example        settings template
```

## Roadmap

- [x] Wiring and pin map
- [x] Hardware test firmware (untested on all boards)
- [x] Record voice and send it to the AyurParam backend (written, not yet tested on hardware)
- [x] Speech to text and text to speech in Hindi and English via Sarvam (written, not yet tested end to end)
- [x] Basic safety layer: red-flag symptoms get a doctor referral instead of an answer
- [x] One-file Chrome installer with Wi-Fi setup over USB (firmware compiles; not yet tested on a real board)
- [ ] Prakriti, season and time-of-day logic
- [ ] Classical-text retrieval and citations

## Known limits

- The keychain needs Wi-Fi and a running bridge server.
- AyurParam runs on a free Hugging Face ZeroGPU Space with a small daily GPU quota. When it runs out, the keychain says "jawab nahi mil paaya" and the user should try later. Setting `HF_TOKEN` on the bridge uses your account's quota instead of the shared one.
- The red-flag list is keyword-based. It catches common emergencies, not every one.

## Safety note

Aacharya gives general diet and lifestyle guidance only. It is not a doctor and does not diagnose, treat or prescribe. For any health problem, see a qualified doctor.

## Credits

- AyurParam by BharatGen (IIT Bombay)
- Built by Ashutosh Shri Mishra

## License

MIT