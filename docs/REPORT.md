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

554 automated tests (about 30 s, no network, no GPU) cover: the prakriti test (59 questions), all 13 symptom flows
(including every warning-sign question), the router, name and age parsing, the safety layer (warning signs, self-harm, negation, dose and
drug filters, in four languages), retrieval and tiers, the knowledge agent with a failing, slow and
misbehaving model, translation failure, 4 languages, the bridge's HTTP routes, the training data, the notebook's prompt format,
and that the firmware source and the bridge agree on every header and route. Run: `python3 -m pytest tests -q`.

Bugs the tests found and we fixed during this phase include: the model's dose and drug sentences passing the verifier;
"metformin lena" being mistaken for a warning because it contains "na lena"; "delete my profile" being refused as
off-topic; a typed Hinglish question with misspellings ("aswganda", "mughe halka bukhar hai") being
refused or answered "I do not know" (now spell-repaired and routed to the fever flow); ages and diets being accepted as names; emergencies in Tamil and Telugu depending on a translation call; a
"this season" question returning a generic passage; and "see a doctor" being trimmed away from a remedy answer.

A field test on 8 Dec 2026 (questions typed the way people really type, many of them in romanised Hindi) found more, all
fixed and covered by `tests/test_final_fixes.py`: "Hello Aacharya please" being refused as out of scope (the name was
stripped and only "please" was left); "aap kaun ho" and "tum kaise ho" not understood; romanised Hindi ("mughe neend nhi
aati", "ghutno me akdan rehti h") being read as English and answered in English or refused; a body-type (prakriti)
profile being returned for a digestion question; a dose question that spelt the drug in Devanagari ("मेटफॉर्मिन कितने
ग्राम") being turned away as "outside my scope" instead of getting the dose message; and three safety gaps: a knock on the head with vomiting, vision going
dark with severe dizziness, and "आजकल लगता है सब खत्म कर लूँ, बहुत अकेलापन है" were not treated as warning signs. The
new rules need a cue next to the phrase, so "खाना सब खत्म कर लूँ" or "spend it all" do not raise an alarm.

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

### Third run: adapter A on a leak-free split (Dec 2026, Kaggle T4)

The first two runs shared one weakness: the 83 test questions came from the same pool as the training rows, so
paraphrases of a test question could sit in training. For the third run the test set was fixed first and the rest was
built around it:

* **TEST** = the same 83 questions as before (62 answer-from-sources, 6 unrelated passage, 4 no source, 4 warning sign,
  4 off-topic, 3 refusal), picked out of the original 803 by index.
* **DEV** = 58 further questions, for choosing settings.
* **Training pool** = 2,578 rows (at most 3 paraphrases per source passage, 18 cut-off rows dropped, and the 36 rows that
  were too close to a TEST or DEV question dropped).

Settings: QLoRA 4-bit (nf4), r=16, alpha 32, dropout 0.05 on all seven projection modules, 2 epochs, learning rate 2e-4,
batch 2 x 8 accumulation, 322 steps, about 36 minutes on one T4. Scoring used greedy decoding with the repetition
penalty at 1.0 and no n-gram ban, as in the second run.

| | Rules-based score on TEST (83) |
|---|---|
| Earlier adapter (second run) | 80 |
| **Adapter A, first account** | **82** |
| Adapter A, rerun from scratch on a new account | 81 (answers from sources 61 of 62; "unrelated passage" 5 of 6; the other kinds all correct) |

The one-point difference between the two runs of the same recipe is most likely run-to-run variation on 83 questions
(a new account and machine, so small numeric differences are possible), and we do not read it as a change in quality.
We also do not read 82 against 80 as proof that A is better. What this test shows is that the model stays inside the
format and the sources we gave it. The questions are written from our own corpus, so it does not show that the Ayurveda
is right, or that the model copes with questions written by someone else. A larger set from outside the team is still
the missing test.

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

## 8b. Field test of 8-9 December 2026, and what it changed

Two sessions with the web demo, by someone other than the author, produced a list of real failures. Each was traced to
a cause in the code and fixed there, not in the wording of a prompt. Measured again afterwards: 734 automated tests,
retrieval tier accuracy 0.98 on the tuning set and 0.94 on the held-out set (both up).

| What went wrong | Why | What was changed |
|---|---|---|
| "नहीं।" spoken aloud was not understood, so the prakriti test asked the same question again and again | the danda (।) counted as a letter, so "नहीं।" was a different word from "नहीं" | the danda is turned into a full stop in `clean_user_text` (`brain/textutil.py`) |
| "छोड़ो" skipped one question instead of stopping the test, and the hint itself suggested that word | "छोड़ो" was in the skip list | "छोड़ो", "रहने दो", "बस" stop the test; "पता नहीं" and "आगे" skip one question; the hint says so (`brain/nlu.py`, `brain/phrases.py`) |
| A question about diabetes was answered with the home remedy for dizziness | the remedy's text mentions sugar, which was enough to match | a remedy belongs to one complaint: unless the router reads the question as being about that complaint, the remedy is dropped (`HybridRetriever.search(asked_flows=...)`) |
| A new question in the middle of a symptom check was ignored | `classify(expecting_answer=True)` returned "unknown" for anything that was not a yes/no | a clear question (a question word plus a subject we know) interrupts the check; the half-finished check is kept and "जारी रखो" picks it up (`Router._new_question`, `Brain._leave_flow`, `ProfileAgent.resume`) |
| "आयुर्वेदिक दवा प्राकृतिक है, इसलिए नुकसान नहीं करती?" was not contradicted | nothing in the code knew the claim was false | three unsafe beliefs (natural = harmless, "cures" a serious illness, stopping a prescribed medicine) are answered by `brain/safety.py` itself; the model is never consulted, and the same claims are stripped from model output (`has_overclaim`) |
| Stroke, severe allergy, poisoning and sudden worst-ever headache were not always emergencies | the phrase lists were narrower than real speech | wider lists plus two proximity rules; a negation between the words ("साँस नहीं फूलता") still counts as no emergency |
| A request for a research paper or DOI fell through to a generic refusal | there was no such intent | an honest answer: no research database here, with PubMed and the AYUSH Research Portal named. Nothing is invented |
| "नमस्ते, मेरा नाम सुनीता है। आप क्या बता सकती हैं?" was refused as out of scope | the name statement swallowed the question | the name is taken from its own sentence; "what can you tell me" and "can you hear me" are recognised |
| Two questions in one message got one answer | there was no splitting | `split_questions` splits only when both halves really are questions; each is answered with its own sources |
| The prakriti test gave no sense of how long it was | the prompt had no total | "सवाल 7/59", and "कितने सवाल बाकी हैं?" is answered mid-test |

Gemini (optional) was added in the same week and is deliberately kept away from the content of answers: it reads a
reply the rules cannot ("चलो देखते हैं"), recognises a follow-up or a new question mid-flow, stands in when the
AyurParam Space is unreachable (from the same retrieved sources, through the same verifier), and rewords an answer the
model already gave. A rewording is spoken only if every number, every negation and every doctor/112 warning survives
and nothing is added; otherwise the model's own answer is spoken. Names, phone numbers and addresses are removed before
anything is sent, and nothing at all is sent while the person is giving their name, age or place (`brain/privacy.py`,
`brain/enhance.py`, `brain/gemini.py`).

## 9. Limits (please read)

1. **Not clinically validated.** The corpus (106 passages) is chapter-level summaries we wrote, with chapter-level
   locators; all are marked `verified: false`. They were not reviewed by a physician or Sanskrit scholar. The flows'
   questions and remedies are traditional household guidance, not medical protocols.
2. **Evaluation is small and in-house** (§3.2).
3. **Grounding is lexical** (word overlap), not semantic.
4. **Tamil and Telugu answers depend on translation quality.**
5. **Not tested on the real device with the bridge.** Firmware compiles; contract tested from source.
6. **The fine-tune is small and checked only on our own questions** (§7): adapter A scored 82 of 83 (81 of 83 on a rerun) on a set built from our own corpus. It runs next to the base model on the Hugging Face Space and has not been merged. It still has to be tested with questions written by someone else. Warning signs, doses and out-of-scope questions are answered by the rule layer before any model, so they do not depend on this score.
7. **Wake word not built.**
8. **Battery:** the enclosure plan mixes an 18650 cell and a 1000 mAh LiPo; this has to be settled before any prototype
   is closed up.
9. **The question "does this answer the question?" is still lexical.** A passage that shares the question's words can be
   related rather than an answer ("पित्त वालों को गरम पानी?" brings the pitta body-type passage). It is then offered as
   related information, with that said plainly, but a reader in a hurry may not notice the difference.
10. **Gemini's judgement is not verified.** When it reads an unclear yes/no or decides that a message is a new question,
   nothing checks that reading. The damage it can do is bounded (it cannot change an answer's content, add a dose or
   bypass the safety rules), but it can take a conversation down the wrong path. Switch it off with
   `AACHARYA_GEMINI_ROLES=` if that matters more than the flexibility.
11. Aacharya is **not a medical device** and says so.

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
tests/        488 tests and the two evaluation sets
docs/         ARCHITECTURE.md, REPORT.md, FEATURES.md
```

## 12. Acknowledgements

AyurParam by BharatGen (IIT Bombay); Sarvam AI for speech and translation; the doctors who set the feature list; and the
Team Charak `aacharya_phase2` repository, which we studied while planning this phase. The prakriti questionnaire
(62 items, of which a person answers 59 because three appear twice) is transcribed from the doctors' own
self-assessment PDF.
