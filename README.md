# Aacharya

**Your pocket Ayurvedic daily-routine companion.** A keychain you talk to in Hindi, English, Tamil or Telugu. It answers
about daily routine (dinacharya), seasonal routine (ritucharya), food, yoga and first questions on common complaints,
and **says where each answer comes from**. Built on IIT Bombay / BharatGen's open **AyurParam** model for the
*AyushTech Innovate: National Open Ayurveda AI Challenge*.

> **Status, honestly.** The brain (agents, retrieval, safety, languages) is built and covered by 758 automated tests.
> The keychain firmware **compiles** but has **not yet been run on the real board together with the bridge**.
> The corpus is 106 chapter-level summaries written for this project, all marked `verified: false`: **not reviewed by a
> physician**. The "Hey Aacharya" wake word is **not built** (touch-to-talk). A fine-tune (adapter A) was tested on 83 held-out questions (82 right, 81 on a rerun) and serves the AyurParam Space; the keychain itself runs retrieval plus rules, not the adapter. See the report.
> Aacharya is not a medical device. See [docs/REPORT.md](docs/REPORT.md) §9.

## Read these

| Document | What is in it |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Grounding & Safety Architecture: pipeline, retrieval tiers, verification, safety layers, failure modes |
| [docs/REPORT.md](docs/REPORT.md) | Technical & Impact report: evaluation numbers, limits, next steps |
| [docs/FEATURES.md](docs/FEATURES.md) | The doctors' 15 features: what is built, tested, or not built |

## How it works

```
 speech ─► bridge ─► Language ─► Safety ─► Router ─┬─► Profile  (name, age, diet, place, prakriti test)
 (Sarvam STT)                                       ├─► Symptom  (13 flows: warning signs → questions → possible cause)
                                                    ├─► Yoga
                                                    └─► Knowledge (Retriever → Generator → Verifier)
                       speech ◄─ Language ◄─ Safety (check, disclaimer) ◄───────┘
                       (Sarvam TTS)
```

* **RAG:** BM25 + character n-gram retrieval over the corpus, with three confidence tiers: *strong* (cited answer),
  *weak* ("related, not direct") and *none* (general answer, no citation, or a refusal if off-topic).
* **Verifier:** the model's text is checked against its sources; doses, named drugs and definite diagnoses are cut; if
  the model fails or is not grounded, the passage itself is spoken.
* **Safety first:** warning signs (chest pain, breathing trouble, stroke signs, heavy bleeding, poisoning...) and
  self-harm are handled **before** any retrieval or model, in four languages, with 112 and Tele-MANAS 14416.
* **Personal:** each device keeps a small profile (name, age, diet, place, prakriti). Transcripts are not stored unless
  you switch that on. "Delete my information" works by voice or by `DELETE /profile`.

## Run the brain and the web demo

Needs Python 3.10+.

```
pip install -r bridge/requirements.txt
export SARVAM_API_KEY=your_key            # keychain voice, and the web page's Bulbul voice and microphone (optional there)
export GEMINI_API_KEY=your_key            # optional, see "Gemini" below
uvicorn bridge.server:app --host 0.0.0.0 --port 8000      # run from the repo root
```

Open `http://<computer-ip>:8000/app` for the demo (type or press the microphone; with `SARVAM_API_KEY` the answer is read aloud in Sarvam Bulbul and speech is
recognised by Sarvam, otherwise the browser's own voice is used; earlier conversation is shown again on reload; agent trace and citations are shown) and
`http://<computer-ip>:8000/` for a health check. Settings are in `bridge/.env.example`. With no model configured the
system still answers: it speaks the best matching passage (`AACHARYA_LLM=extractive`).

Where the language model lives (`AACHARYA_LLM`): `auto` / `space` (the AyurParam Hugging Face Space; set `HF_TOKEN` to
use your own quota instead of the shared one), `openai` (our fine-tuned GGUF behind llama.cpp or Ollama), `transformers`
(in process), `extractive` (no model).

**Gemini (optional, `GEMINI_API_KEY`; model name in `GEMINI_MODEL`, check ai.google.dev for the current one).** The answer always
comes from AyurParam. Gemini only (1) turns a short follow-up into a full question, (2) words an answer from the same retrieved
sources when the AyurParam model cannot be reached, and (3) rewords an answer the model already gave in simpler speech. Names,
phone numbers and addresses are removed before anything is sent (`brain/privacy.py`); a rewording is spoken only if it keeps every
number, every "do not / avoid", every doctor/112 warning, adds no dose, drug or diagnosis, and stays grounded
(`brain/enhance.py::rewrite_is_safe`); otherwise the model's own answer is spoken. `AACHARYA_GEMINI_ROLES=understand,fallback,polish`
chooses which of the three are on. Without a key nothing changes.

**History.** The last `AACHARYA_HISTORY_MAX` (500) turns of each device are kept in SQLite so the web page can show the earlier
conversation; `AACHARYA_HISTORY=0` turns it off, and "मेरी जानकारी मिटाएँ" / `DELETE /profile` erases it with the profile.

**Three sources.** Aacharya's own corpus (136 passages) answers first, because it is written for a person at home
describing a complaint.

Where somebody calls an illness by its name — "ग्रहणी दोष क्या है", "प्रमेह में क्या खाऊँ" — a **disease layer**
answers instead, from the Charaka Samhita: five long-term illnesses (प्रमेह, तमक श्वास, सन्धिगत वात, ग्रहणी दोष,
अनिद्रा) written up in Hindi in Charaka's own order — निदान, पूर्वरूप, रूप, चिकित्सा सूत्र, पथ्य, अपथ्य, कब डॉक्टर —
with the chapter and verses named for every field, so a vaidya can check any sentence quickly. Under an answer that
already stands on its own it adds one line: why the advice is what it is. The six cited chapters are kept verbatim in
`brain/data/roga/source/`, whose `SOURCE.md` states the chain of custody plainly, including that the dataset it came
from carries no licence and that nobody here has checked a verse against a printed text. See
[docs/CHARAKA_LAYER.md](docs/CHARAKA_LAYER.md).

Where neither has anything, a **third source** is asked: the Siddhanta Kosha dataset of 162 classical principles with
their verses, by Sparsh Varshney, used under CC BY 4.0 and credited in `brain/data/kosha/SOURCE.md` and in every
answer that uses it. It is never consulted for a personal health question, and a verse is quoted only when the dataset
actually holds one.

No source overrides a safety decision: emergencies, dose refusals and unsafe beliefs are settled before any of the
three is asked, and a dose question that names one of the five illnesses is still refused.

To put it online (for example on Render): start command `uvicorn bridge.server:app --host 0.0.0.0 --port $PORT`;
set `AACHARYA_LLM=space`, `HF_TOKEN`, `SARVAM_API_KEY`, optionally `GEMINI_API_KEY`, and `AACHARYA_TOKEN` so that strangers cannot use your credit (every route then lives under
`/<token>/`). Use a persistent disk for `AACHARYA_DB`.

## Tests and evaluation

```
pip install -r requirements-dev.txt
python3 -m pytest tests -q                       # 939 tests, about 2.5 min, no network
python3 tools/eval_retrieval.py                  # tuning set (54 questions)
python3 tools/eval_retrieval.py --heldout        # held-out set (34 questions, written before tuning)
```

Retrieval: Hit@1 0.917 / Hit@3 1.0 on the tuning set; Hit@1 0.929 / Hit@3 1.0 on the held-out set. These are small
question sets written by the authors; see [docs/REPORT.md](docs/REPORT.md) §3.2 before quoting them.

## Fine-tuning (optional)

`training/make_train_jsonl.py` generates `training/train.jsonl` (803 examples) from our own corpus, in the exact
prompt format the system uses. `training/Aacharya_FineTune.ipynb` is a Colab notebook for it and `training/Aacharya_FineTune_Kaggle.ipynb` the
same for Kaggle (free T4 GPU; add your Hugging Face token, if needed, as the secret `HF_TOKEN`; never paste it into
the notebook; AyurParam is a gated model, so your Hugging Face account must have been granted access).
**Results (held-out 83 questions): with the repetition penalty on, 63 right and garbled Hindi; with it off (same adapter), 80 right, clean Hindi and all four emergency numbers correct. It is promising but not yet deployed** (it still has to be merged and served); the verifier and the rule layers do not depend on it.
Details and numbers: [docs/REPORT.md](docs/REPORT.md) §7. The adapter's `adapter_config.json` stores the base model as a
local path; change `base_model_name_or_path` to `bharatgenai/AyurParam` before loading it elsewhere. The system works
without it.

## The keychain

### Made for elderly users

- **One touch to ask.** Touch the pad, wait for the beep, speak. A big countdown shows the time left.
- **Short, slow answers.** Three sentences at most, spoken a little slower.
- **Follow-up questions without touching again** during a conversation (symptom questions, prakriti test).
- **Friendly eyes** that blink, look around, and wander while it is thinking.
- **Hold the pad for about 2 seconds to power off** (deep sleep); hold again to wake. It also sleeps by itself after
  10 minutes unused.
- **Safety first.** Warning signs skip the model and say to see a doctor or call 112.

### Hardware

| Part | Role |
| --- | --- |
| ESP32-S3 Super Mini | Main board |
| GC9A01 round display | Screen |
| INMP441 | I2S microphone |
| MAX98357A + 4 ohm 40mm speaker | Audio out |
| TTP223 | Touch pad (also the wake-up pin) |
| TP4056 + battery | Charging and battery |
| 1N5819 diode, 470uF capacitor | Power protection and smoothing |

**Battery: to be decided.** The earlier build notes say a 1000 mAh LiPo; the enclosure plan mentions an 18650 cell.
Pick one before closing the case; the TP4056 charger suits either, but the cell and holder do not.

### Wiring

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

#### Power rails

- **3V3 rail:** ESP32 3V3 pad feeds display VCC, mic VDD and touch VCC.
- **GND rail:** ESP32 GND pad feeds every GND. Mic L/R goes to GND (left channel).
- **BAT+ rail (3.7-4.2 V):** only TP4056 OUT+, amp VIN, the 470uF capacitor and the diode. Nothing else.
- **ESP32 5V pad** gets BAT+ through the 1N5819 diode (silver bar side to the 5V pad).
- **Capacitor:** long leg (+) to VIN, short leg (-) to GND.
- **Battery:** + (red) to TP4056 B+, - (black) to B-. TP4056 OUT+ to BAT+, OUT- to GND.
- **Speaker:** amp SPK+ and SPK- to the speaker + and -.

**Check the battery plug polarity and the capacitor leg before powering on. Test on USB first, add the battery last.**

### Install on the keychain (easiest way)

1. Open `dist/Aacharya_Installer.html` in **Chrome or Edge on a computer** (it works offline; everything is inside the file).
2. Plug the keychain in with a USB cable and press **Install karein**. Pick the device in the pop-up.
3. When it finishes, fill in the Wi-Fi name, password and the bridge address, then press **Save**.
4. The screen shows "Aacharya", joins Wi-Fi, then "Chhuiye aur boliye". Touch and ask.

If the device does not connect, hold the **BOOT** button while plugging the cable in, then try again.

### Firmware setup (Arduino IDE, for developers)

1. Install Arduino IDE and the ESP32 board package **3.x**.
2. Select board **ESP32S3 Dev Module** and enable **USB CDC On Boot**.
3. If your board has PSRAM, enable it under **Tools > PSRAM** (5-second recordings need it; without it the keychain
   records 3 seconds).
4. Install the library **GFX Library for Arduino** from Library Manager.
5. Put `pins.h`, `Aacharya.ino` and `config.example.h` in a folder named `Aacharya`.
6. Optional: copy `config.example.h` to `config.h` with your Wi-Fi and bridge URL as defaults. Otherwise set them later
   from the installer page.
7. Upload. The screen shows "Aacharya", joins Wi-Fi, then "Chhuiye aur boliye". Touch the pad and ask a question.

To rebuild the installer after changing the firmware: `python3 tools/make_installer.py` (see the script's header).

## Project files

```
brain/            the agents, retrieval, safety, language and state          (Python)
brain/data/       corpus, symptom flows, yoga, prakriti test and results     (JSON)
bridge/           FastAPI server between the keychain / web demo and the brain
web/              browser demo with agent trace and citations
Aacharya.ino      keychain firmware (with pins.h, config.example.h)
dist/             one-file Chrome installer
training/         fine-tuning data generator, train.jsonl, Colab notebook
tools/            evaluation script, installer builder
tests/            488 tests and the two evaluation sets
docs/             ARCHITECTURE.md, REPORT.md, FEATURES.md
```

## Known limits

- Needs Wi-Fi and a running bridge.
- The shared AyurParam Space has a small daily GPU quota; when it runs out, answers fall back to the best passage.
- Warning-sign detection is keyword-based: it catches common emergencies, not every one.
- Tamil and Telugu answers depend on a translation service.
- Full list: [docs/REPORT.md](docs/REPORT.md) §9.

## Safety note

Aacharya gives general diet and lifestyle guidance only. It is not a doctor and does not diagnose, treat or prescribe.
For any health problem, see a qualified doctor. In an emergency call **112**.

## Credits

- **AyurParam** by BharatGen (IIT Bombay)
- **Sarvam AI** for speech and translation
- The doctors who set the 15-feature list and provided the prakriti questionnaire
- The Team Charak `aacharya_phase2` repository, studied while planning this phase
- Built by Ashutosh Shri Mishra

## License

MIT (see `LICENSE`)
