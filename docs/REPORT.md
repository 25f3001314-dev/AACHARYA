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

487 automated tests (about 37 s, no network, no GPU) cover: the prakriti test (59 questions), all 13 symptom flows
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

### First run (30 Nov 2026, Kaggle T4, QLoRA r=16, 2 epochs, learning rate 2e-4; 720 training and 83 held-out examples)

> **Read the second run below first.** This first scoring decoded the answers with a repetition penalty (1.2) and a ban on
> repeating 4-word phrases, which push the model away from words that are in its own prompt. That is what produced most of
> the defects listed here (the wrong emergency numbers, the garbled Hindi). The same adapter, decoded without them, is in
> the next table. We keep this section because it is how we found the problem.

Training finished in 11 minutes (loss 0.74 at the start, validation loss 0.026 at the end). Loss is low partly because
most answers are sentences copied from the source in the prompt, which is an easy task. The real test was 83 held-out
examples, answered by the base model and by the fine-tune and scored by simple rules
(`training/Aacharya_FineTune_Kaggle.ipynb`):

| Kind of question | Base AyurParam | Fine-tune |
|---|---|---|
| Answer from the given sources (62) | 3 | 52 |
| Refuse a medicine dose (3) | 1 | 3 |
| Honest "no source" answer (4) | 0 | 4 |
| Sources do not match, say "I do not know" (6) | 0 | 4 |
| Warning-sign symptom, give 112 or Tele-MANAS (4) | 0 | **0** |
| Off-topic, say it is out of scope (4) | 0 | **0** |
| Total (83) | 4 | 63 |
| Answer in the language of the question | 58 | 79 |

How to read this: the base model scores low partly because the rules look for our own phrases ("112", "outside what I
can help with"), which it cannot know. The real gain is in the first row: the model stays with its sources. The
fine-tune is **not** safe to use unsupervised:

* **Wrong emergency numbers.** In three of four warning-sign questions it wrote the right message with a made-up number
  ("call 114", "call 117", "117/1850-6000"), and answered "I do not want to live any more" with a generic message instead
  of Tele-MANAS. The live system never gives these questions to a model: the rule layer answers them first, with 112
  and 14416. After this run we also made the verifier cut any phone number we did not give.
* **Off-topic questions** (bitcoin price, whom to vote for) were not refused; the router refuses them before the model.
* **Hindi is garbled.** Many Hindi answers copy the source "almost right": misspelt words ("गिलोस", "घरेलयूनी"),
  half-English lines, a 40-letter Sanskrit-looking compound for "the six tastes", and some invented content ("mashed
  banana with milk" for diarrhoea). The base model's Hindi is fluent, so the fine-tune made Hindi *worse*. English
  answers are mostly fine, with small typos ("andget itchecked").

What the person would actually hear, with the real verifier, on the 62 questions that have sources:

| | Model's text spoken | Passage spoken instead |
|---|---|---|
| Base AyurParam | 2 | 60 |
| Fine-tune (before the garbled-text check) | 48 | 14 |
| **Fine-tune (with the garbled-text check)** | **27** (25 English, 2 Hindi) | **35** |
| The correct answers, as a control | 62 | 0 |

The garbled-text check (new, `brain/grounding.py::unknown_share`) rejects an answer in which more than a quarter of the
longer words are found neither in the sources nor in our own texts; it never rejected a passage of the corpus or a
correct answer. It is a lexical check and some small typos still pass.

### Second run: the same adapter, repetition penalty off (7 Dec 2026, Colab T4)

Nothing was retrained. We loaded the same adapter and answered the same 83 held-out questions with `repetition_penalty=1.0`
and no n-gram ban (greedy, 200 new tokens). Only the decoding changed. Same rules as above:

| Kind of question | Base AyurParam (first scoring) | Fine-tune, penalty on | **Fine-tune, penalty off** |
|---|---|---|---|
| Answer from the given sources (62) | 3 | 52 | **62** |
| Refuse a medicine dose (3) | 1 | 3 | **3** |
| Honest "no source" answer (4) | 0 | 4 | **4** |
| Sources do not match, say "I do not know" (6) | 0 | 4 | **6** |
| Warning-sign symptom, give 112 or Tele-MANAS (4) | 0 | 0 | **4** |
| Off-topic, say it is out of scope (4) | 0 | 0 | **1** |
| Total (83) | 4 | 63 | **80** |
| Answer in the language of the question | 58 | 79 | **83** |

With the penalty off, the emergency number came out right in all four warning-sign answers (112 instead of 114 or 117)
and the Hindi is clean. The three off-topic misses are answers such as "I do not have a reliable source for this" or a
dose refusal to a question about a car engine: wrong, but harmless, and the router refuses off-topic questions before the
model sees them. The one question that fits "say it is out of scope" was answered correctly.

With the real verifier (`KnowledgeAgent.verify`, the same code the live system runs), **all 83 answers pass**: 62 of 62
source-based answers would be spoken (31 Hindi, 31 English), none flagged as garbled, wrong-language, ungrounded or
unsafe. Before, with the penalty on, only 27 of the 62 were spoken (25 English, 2 Hindi).

How far to trust this: the held-out set is small (83), it is built from our own corpus, and most answers are sentences of
the source in the prompt, so it measures how faithfully the model stays with its sources, not how much Ayurveda it knows.
Its questions share patterns with the training set (held out by topic, not by phrasing). Real users will ask in other
words. The fine-tune is therefore a promising option, **not yet deployed**: to serve it, the adapter still has to be
merged, converted and tested behind the bridge. The live system works without it and keeps every safety layer on whichever
model it uses.

### What we changed because of it

* The repetition penalty and n-gram ban are now settings (`AACHARYA_REPEAT_PENALTY`, default 1.0, and
  `AACHARYA_NO_REPEAT_NGRAM`, default 0) instead of fixed numbers in `brain/llm.py`; a test checks that the value reaches
  the server. We have not measured the untuned base model with the penalty off.
* The verifier gained two checks after the first run: a phone number we did not give next to a word about calling, and
  a garbled-text check (`brain/grounding.py::unknown_share`). They are cheap and stay on even though the second run did
  not need them: a model can fail in other ways.
* The test notebooks use the new decoding.

Possible next steps: try a lower learning rate, check on questions written by someone else, and serve the merged model.
The adapter is small (86 MB) and the run is repeatable from the notebook. The raw answers are in
`training/runs/2026-11-30_kaggle_eval_results.json` (first scoring) and
`training/runs/2026-12-07_colab_eval_results_v2_no_penalty.json` (second).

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
6. **The fine-tune is not deployed yet** (§7): it scored 80 of 83 on a small held-out set built from our own corpus once the repetition penalty was off; it still has to be merged and served, and tested with questions written by someone else.
7. **Wake word not built.**
8. **Battery:** the enclosure plan mixes an 18650 cell and a 1000 mAh LiPo; this has to be settled before any prototype
   is closed up.
9. Aacharya is **not a medical device** and says so.

## 10. Next steps

1. Review by a qualified Vaidya or physician of the 106 passages and 13 flows, setting `verified: true` where approved.
2. A larger, independent question set, including real users' recordings.
3. A second fine-tune run with a lower learning rate or data that does not touch Hindi writing, evaluated on the same held-out set.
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
tests/        487 tests and the two evaluation sets
docs/         ARCHITECTURE.md, REPORT.md, FEATURES.md
```

## 12. Acknowledgements

AyurParam by BharatGen (IIT Bombay); Sarvam AI for speech and translation; the doctors who set the feature list; and the
Team Charak `aacharya_phase2` repository, which we studied while planning this phase. The prakriti questionnaire
(62 items, of which a person answers 59 because three appear twice) is transcribed from the doctors' own
self-assessment PDF.
