# Aacharya: Technical & Impact Report

*AyushTech Innovate: National Open Ayurveda AI Challenge. Phase 2 submission.*

## 1. Summary

**Aacharya** is a pocket-sized Ayurveda companion: a keychain (ESP32-S3 with microphone, speaker and a round eye
display) that listens in Hindi, English, Tamil or Telugu and answers by voice about daily routine, seasonal routine,
food, yoga and first questions on common complaints, using the open **AyurParam** model. The same brain also runs as a
web demo and as an API.

The submission is built around the judging criteria rather than around the model:

| Criterion | What we did | Where |
|---|---|---|
| Clinical accuracy & source traceability | Every answer comes from a retrieved passage with work, locator, licence and a `verified` flag; three confidence tiers decide whether the answer is cited, hedged or general; a verifier checks the model's text against the sources. | `docs/ARCHITECTURE.md` §3 |
| Safety & guardrails | Warning-sign detection first (Hindi, English, Tamil, Telugu), self-harm routing, dose/drug/diagnosis filters, child and pregnancy handling, vegetarian filter, disclaimers, delete-my-data. | §4 |
| Technical quality (retrieval precision) | BM25 + character n-gram retrieval with a bilingual lexicon, evaluated on a tuning set and a held-out set written before tuning. | §3 below |
| Multilingual usability | Hindi, English, Tamil, Telugu, voice in and out; the answer comes back in the language of the question. | §5 |

**Pattern required by the problem statement:** both RAG and a multi-agent pipeline (Language, Safety, Router, Profile,
Symptom, Yoga, Knowledge with Retriever/Generator/Verifier).

## 2. The problem

People ask a family elder or a Vaidya small, daily questions: what to eat this season, how to sleep better, what to do
about acidity or a cold. Existing chatbots answer from memory, without saying where an answer comes from, and do not
know when to stop. The people who most want such help often prefer speaking to typing, and are not served in English.

Our reading of the brief: the value is not a model that knows more but **a system that says where its answer comes
from, refuses what it should not answer, and sends a person to a doctor when it matters.**

## 3. Evaluation

### 3.1 What we measured, and how

Two small question sets, written by the authors in Hindi, English and romanised Hindi:

* `tests/retrieval_eval.json`, 54 questions, used while tuning the retriever;
* `tests/retrieval_heldout.json`, 34 questions, **written before the tuning started** and not used to tune.

Each question lists the passage that should answer it (or none, for off-topic questions). Run with
`python3 tools/eval_retrieval.py [--heldout]`.

| Set | n | with an answer in the corpus | Hit@1 | Hit@3 | MRR | Tier accuracy |
|---|---|---|---|---|---|---|
| Tuning | 54 | 48 | 0.917 | 1.000 | 0.958 | 0.981 |
| **Held-out** | 34 | 28 | **0.929** | **1.000** | **0.958** | **0.941** |

*Tier accuracy* is whether the system picked the right confidence tier (strong, weak or none).

### 3.2 How to read these numbers

* They are **small sets written by the same people who wrote the system.** They show that the retriever does what we
  designed it to do; they do not show how it performs on questions we would not have thought of.
* The held-out set is a little lower than the tuning set on tiers (0.941 vs 0.981), which is the expected direction.
* Two held-out questions are given the "strong" tier by the retriever although they should be "none": *what is the
  weather today* and *who is the Prime Minister*. They are caught later in the pipeline (the router answers "I have no
  weather information; by the calendar it is Hemanta" and "that is outside my scope"), so the person does not hear a
  wrong cited answer, but the retriever on its own is not perfect on them.
* The eval measures retrieval, not the correctness of the Ayurvedic content, and not the model.

### 3.3 Software tests

471 automated tests (about 37 s, no network, no GPU) cover: the prakriti test (59 questions), all 13 symptom flows
(including every warning-sign question), the router, name and age parsing, the safety layer (warning signs, self-harm, negation, dose and
drug filters, in four languages), retrieval and tiers, the knowledge agent with a failing, slow and
misbehaving model, translation failure, 4 languages, the bridge's HTTP routes, the training data, the notebook's prompt format,
and that the firmware source and the bridge agree on every header and route. Run: `python3 -m pytest tests -q`.

Bugs the tests found and we fixed during this phase include: the model's dose and drug sentences passing the verifier;
"metformin lena" being mistaken for a warning because it contains "na lena"; "delete my profile" being refused as
off-topic; a typed Hinglish question with misspellings ("aswganda", "mughe halka bukhar hai") being
refused or answered "I do not know" (now spell-repaired and routed to the fever flow); ages and diets being accepted as names; emergencies in Tamil and Telugu depending on a translation call; a
"this season" question returning a generic passage; and "see a doctor" being trimmed away from a remedy answer.

### 3.4 Speed

With a stand-in model, the brain (everything except the language model and speech) takes a median of 3 ms and 6 ms at
the 95th percentile per turn, and builds its index in 0.4 s. The real delay is speech and the model: the keychain waits
up to 60 s for a whole question, and the bridge gives the model 28 s before it speaks the passage instead.

## 4. Safety summary

See `docs/ARCHITECTURE.md` §4 for the full table. In short: a warning sign, self-harm or a dose request is handled
**before** retrieval or the model; the model's output is checked **after**; a symptom result is always called a
"possible cause" with a note that it is a guess, never a diagnosis; and the disclaimer is on every symptom result.

## 5. Multilingual use

| Language | Understand | Answer | Emergency words |
|---|---|---|---|
| Hindi | direct | direct | direct |
| English | direct | direct | direct |
| Tamil | Sarvam translate → English | English answer translated back | **direct, own script** |
| Telugu | Sarvam translate → English | English answer translated back | **direct, own script** |

Speech in and out use Sarvam (`saaras` and `bulbul`). If translation fails, the reply is in English rather than
nothing. Names are never translated.

## 6. Hardware and the doctors' feature list

The doctors who guided this project asked for 15 features. Their status is in `docs/FEATURES.md`. In brief: the brain
features (prakriti test and result, answers shaped by place, season and prakriti, cross-questions leading to a
possible cause, home remedies, yoga, warning signs, languages) are built and tested; the keychain features (name on
power-on, Wi-Fi, long-press sleep, eye animation) are written and compile, but have **not yet been run on the real
board with the bridge**; the wake word "Hey Aacharya" is **not built** (the device uses touch-to-talk).

## 7. Model: AyurParam and our fine-tuning data

Aacharya works with AyurParam as it is. As an optional step we prepared a fine-tuning set and a Colab notebook
(`training/`): 803 examples (grounded answers 571, "no source, say so" 64, unrelated passage 60, warning-sign 52,
refusals 32, off-topic 24; Hindi 408, English 395), generated **from our own corpus**, in exactly the prompt format the
running system uses. The point of the set is to teach the model to **stay with its sources, say when it has none, and
refuse doses**, not to teach it new Ayurveda.

Not done: the notebook has not yet been run to completion on a GPU, so we **cannot claim any improvement** from the
fine-tune. The system works without it.

## 8. Impact

* **Access:** speaking, not typing; Hindi first; a small device that a
  family can keep in a kitchen or a shop.
* **Habit, not treatment:** the product is routine, season and food, which is where Ayurveda is strongest and the risk
  of harm lowest, with a hard line against doses and diagnoses.
* **Open:** MIT licence; the corpus, the flows, the tests and the evaluation sets are all in the repository and can be
  read, corrected and extended; `corpus_mode=reviewed` lets a reviewing body lock the system to passages it has signed
  off.
* **Honest about itself:** `verified: false` is visible to the person in the citation.

We have no usage data and make no claims about user outcomes.

## 9. Limits (please read)

1. **Not clinically validated.** The corpus (106 passages) is chapter-level summaries we wrote, with chapter-level
   locators; all are marked `verified: false`. They were not reviewed by a physician or Sanskrit scholar. The flows'
   questions and remedies are traditional household guidance, not medical protocols.
2. **Evaluation is small and in-house** (§3.2).
3. **Grounding is lexical** (word overlap), not semantic.
4. **Tamil and Telugu answers depend on translation quality.**
5. **Not tested on the real device with the bridge.** Firmware compiles; contract tested from source.
6. **Fine-tune not run;** no claim made.
7. **Wake word not built.**
8. **Battery:** the enclosure plan mixes an 18650 cell and a 1000 mAh LiPo; this has to be settled before any prototype
   is closed up.
9. Aacharya is **not a medical device** and says so.

## 10. Next steps

1. Review by a qualified Vaidya or physician of the 106 passages and 13 flows, setting `verified: true` where approved.
2. A larger, independent question set, including real users' recordings.
3. Run the fine-tune and evaluate it on held-out grounded and no-source cases.
4. Test on the real hardware; add an always-on wake word model.
5. Dense retrieval (a multilingual embedding model is supported behind `AACHARYA_DENSE_MODEL`) once there is enough
   evaluation data to know whether it helps.

## 11. Repository map

```
brain/        the agents, retrieval, safety, language, state          (Python)
brain/data/   corpus, symptom flows, yoga, prakriti test and results  (JSON)
bridge/       FastAPI server between the keychain / web demo and the brain
web/          browser demo with agent trace and citations
Aacharya.ino  keychain firmware (ESP32-S3), with pins.h and config.example.h
dist/         one-file Chrome installer for the firmware
training/     fine-tuning data generator, train.jsonl, Colab notebook
tools/        evaluation scripts
tests/        471 tests and the two evaluation sets
docs/         ARCHITECTURE.md, REPORT.md, FEATURES.md
```

## 12. Acknowledgements

AyurParam by BharatGen (IIT Bombay); Sarvam AI for speech and translation; the doctors who set the feature list; and the
Team Charak `aacharya_phase2` repository, which we studied while planning this phase. The prakriti questionnaire
(62 items, of which a person answers 59 because three appear twice) is transcribed from the doctors' own
self-assessment PDF.
