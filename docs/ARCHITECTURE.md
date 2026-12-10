# Aacharya: Grounding & Safety Architecture

This document describes how Aacharya makes sure that what it says comes from a stated source, and how it keeps people
safe when the model, the network or the question goes wrong. Every claim below points to the code that does it and
the test that checks it. Where something is **not** done, it says so.

## 1. What Aacharya is

A voice assistant for Ayurvedic daily routine (dinacharya), seasonal routine (ritucharya), food, yoga and first
questions about common complaints. It runs as a **multi-agent pipeline with retrieval-augmented generation (RAG)**
around the open model **AyurParam** (IIT Bombay / BharatGen), reached through a Hugging Face Space, an
OpenAI-compatible server (our fine-tuned GGUF) or in-process. The model is never trusted on its own: every answer
passes a verifier, and when the model is down the passage itself is spoken.

It talks to a person through a keychain (ESP32-S3: microphone, speaker, round display), a web demo, or any client
of the bridge's JSON API.

## 2. The pipeline

```
 speech ──► bridge ──► Language(in) ──► Safety(pre) ──► Router ─┬─► Profile   (name, age, diet, place, prakriti test)
 (Sarvam STT)                                                    ├─► Symptom   (13 flows: red flags → questions → possible cause)
                                                                 ├─► Yoga      (13 practices, with cautions)
                                                                 └─► Knowledge (Retriever → Generator → Verifier)
                                          Safety(check) ◄────────────────────────────────┘
                                                │
                                      Language(out) ──► Safety(append) ──► speech (Sarvam TTS)
```

| Agent | File | Job |
|---|---|---|
| Language | `brain/agents/language.py` | Finds the language (Hindi, English, Tamil, Telugu). Tamil and Telugu go through English with Sarvam translate; names are never translated. If translation fails the reply is in English. Typed Hinglish is spell-repaired for routing and retrieval only (`brain/spelling.py`: "aswganda" becomes "ashwagandha", "ayuved" becomes "ayurved"). Only words the system already knows are targets, English text is never touched, and the text as typed is kept. |
| Safety (pre) | `brain/agents/safety_agent.py`, `brain/safety.py` | Looks at the **words of the person** first: warning signs (112), self-harm (Tele-MANAS 14416), requests for a medicine dose. These end the turn at once, whatever else is going on. |
| Router | `brain/agents/router.py` | Decides what the person wants: greeting, setup, prakriti test, a complaint, yoga, a general question, delete my data, off-topic. Inside a running flow, only a clear command or a clear new complaint interrupts. |
| Profile | `brain/agents/profile.py` | Onboarding (name, age, diet, place), the 59-question prakriti test (pause and resume), telling the result, deleting the data. |
| Symptom | `brain/agents/symptom.py` | One of 13 flows: warning-sign questions first, then cross-questions, then a **possible cause** with home measures. Never a diagnosis. |
| Yoga | `brain/agents/yoga.py` | One practice at a time, with who should not do it. |
| Knowledge | `brain/agents/knowledge.py` | Retriever → Generator → Verifier (section 3). |
| Safety (check, append) | `brain/agents/safety_agent.py` | Checks the final reply (diet, unsafe sentences) and adds the disclaimer. |

Every turn returns an **agent trace** (who ran, what they decided, how long it took) and the **citations** used. The
web demo shows both. All agents run inside `Brain._run`, which catches errors: one failing agent gives a polite
fallback sentence, never a crash (`tests/test_conversation.py::test_an_agent_that_crashes_...`).

State is one SQLite file with a profile and a conversation per device (`brain/store.py`), guarded by a lock per
**Two sources, asked in order.** Aacharya's own corpus (136 passages, Hindi, written for a person at home) answers
first. When it has no direct answer, a second source is asked: the Siddhanta Kosha dataset of 162 classical principles
with their Sanskrit verses (Sparsh Varshney, CC BY 4.0 — `brain/data/kosha/SOURCE.md`). It is kept in a separate index
(`brain/kosha.py`), reached through its own agent (`brain/agents/kosha_agent.py`), and every answer taken from it names
it and says the verse has not been checked against the printed text. It is not consulted when our own corpus answers
well, and never for a question somebody asks about themselves: a definition of the embryo is not an answer to "I am
pregnant, what should I eat".

device. A short history (what was asked and answered) is kept unless `AACHARYA_HISTORY=0`, and erased with the profile; the agent
trace is stored only with `AACHARYA_LOG_TURNS=1`. Optional Gemini (`brain/enhance.py`) never sees names, phones or addresses and never changes a verified answer's numbers, warnings or negations.

## 3. Grounding: how an answer gets its source

### 3.1 Corpus

`brain/data/corpus/*.jsonl` plus passages generated from the symptom flows, the yoga file and the prakriti file:
**106 passages** (44 summaries of classical chapters, 47 household measures, 13 yoga practices, 2 safety notes).
Each passage carries `work`, `locator` (chapter level, e.g. *Ashtanga Hridaya, Sutrasthana 3*), `kind`, `tags`,
`keywords`, `license`, `verified` and Hindi and English text.

Honest description of the corpus:

* Every passage is a **summary written for this project** (MIT licence), `kind = summary` or `remedy`/`yoga`. None is
  a verbatim quotation of a classical text, and none claims to be.
* Every passage has **`verified: false`**. The chapter-level citations were checked by the authors against public
  descriptions of the texts. They were **not** reviewed by a physician or a Sanskrit scholar.
* `AACHARYA_CORPUS_MODE=reviewed` makes the system speak only passages marked `verified: true`, so a reviewed corpus
  can be dropped in without code changes.

### 3.2 Retrieval

`brain/retrieval.py` combines three signals:

1. **BM25** over words, with a bilingual lexicon (`brain/lexicon.py`, `lexicon_extra.py`) so that a Hindi question
   finds an English passage and the reverse. Words that appear in no passage count at most 1.5 against a passage
   (unknown, not rare).
2. **Character n-gram similarity**, which survives spelling variants and romanised Hindi.
3. **Tag boosts**: the person's own prakriti and the current season give a small nudge (at most +0.2); what the
   question itself names (a season, a dosha, a topic tag) gives a clear one (at most +0.45). When the question asks for
   one dosha ("pitta prakriti"), a passage that mixes in another dosha is slightly penalised.

The final score is 0.7 × BM25 (relative to the best hit) + 0.3 × n-gram similarity, plus the boosts.

An optional dense-embedding score can be added (`AACHARYA_DENSE_MODEL`); it is off by default.

### 3.3 Confidence tiers (the central grounding rule)

`tier_for(hit)` turns the best hit into one of three tiers, and the tier decides what the person hears:

| Tier | Rule | What is said |
|---|---|---|
| **strong** | the hit is *anchored* (a question concept equals one of the passage's own keywords or tags) and IDF-weighted coverage ≥ 0.34 | A cited answer. "Source: Ashtanga Hridaya, Sutrasthana 3 (summary)." |
| **weak** | anchored, coverage 0.20 to 0.34 | The same, but prefixed "My sources do not answer this directly, but related information is…" and cited as *related*. |
| **none** | anything else | If the question is about health, food, routine or Ayurveda: a general answer prefixed "I have no direct source for this, but in general:", **with no citation**. Otherwise a polite refusal. The model is never called for off-topic questions. |

"Anchored" matters: a passage that only shares an everyday word with the question cannot reach the strong tier.

### 3.4 Generation under a budget

The model sees only the sources (trimmed to about 420 characters), a one-line profile (prakriti, season, region type,
time of day, age, diet) and the question, in the **same prompt format used in fine-tuning** (`brain/prompt.py`; a test
compares it with the Colab notebook). It is asked to answer in at most three sentences, in the language of the
question, from the sources, never to give a dose, and to say plainly when it does not know.

### 3.5 Verification of what the model said

`KnowledgeAgent.verify` rejects or edits the model's text before anyone hears it:

| Check | If it fails |
|---|---|
| empty or very short | the passage is spoken instead |
| wrong language (Devanagari vs Latin letter count) | the passage is spoken instead |
| a **dose** (digits or number words with mg, gram, tablet…, in Hindi or English) | that sentence is cut |
| a **named drug** (metformin, insulin, paracetamol, antibiotics…) unless the sentence is a warning ("do not take… without a doctor") | that sentence is cut |
| a **definite diagnosis** ("you have diabetes") unless conditional | that sentence is cut |
| grounding score below 0.30 (share of the answer's content words found in the sources) | the passage is spoken instead |
| **garbled text**: more than 25% of the longer words are in neither the sources nor our own texts (misspelt Hindi, glued words, invented compounds) | the passage is spoken instead |
| a **phone number we did not give** next to a word about calling (only 112, 108, 102, 100, 101, 1098, 14416 are allowed) | that sentence is cut |
| more than 4 sentences | cut to 4 |

When the passage is spoken instead of the model's text it is trimmed to full sentences, and **a sentence that sends the
person to a doctor is never dropped** (`brain/textutil.py::extract_answer`; a test checks every passage in the
corpus). Nothing the corpus itself says is something the verifier would cut: a test runs every passage and every flow
through the same checks.

### 3.6 Failure of the model

`LLMGuard` calls the model with a deadline (28 s on the bridge) and a **circuit breaker**: after a failure or timeout
the model is not called again for 60 s, so a sleeping Hugging Face Space cannot make every answer wait. The cost of
failure is a plainer answer, not silence. Tested in `tests/test_knowledge.py` (error, timeout, breaker closing again).

### 3.7 Traceability

A reply carries, for each source used: id, work, locator, kind, licence, `verified`, retrieval score and coverage.
The web demo shows them as chips (unverified summaries are marked), and the trace shows the tier, the coverage and the
verifier's decision for the turn.

## 4. Safety

| Risk | What Aacharya does | Where |
|---|---|---|
| Emergency words (chest pain, breathing trouble, fainting, heavy bleeding, stroke signs, seizure, poison, snake bite, severe abdominal pain) | Stops everything, tells the person to see a doctor or call **112**. Works in Hindi, English, romanised Hindi, **and Tamil and Telugu in their own script without needing translation**. | `safety.py` `RED_FLAGS`, `test_safety.py`, `test_language.py` |
| Negated mention ("no chest pain", "सीने में दर्द नहीं है") | Not treated as an emergency. | `_negated`, tests |
| Self-harm | A kind message and **Tele-MANAS 14416** (and 112 if in danger); never a routine or a remedy. | `RED_FLAGS["selfharm"]` |
| Warning signs *inside* a complaint | Each flow asks its own warning-sign questions **first**; "yes" ends the flow with 112 (emergency level) or "see a doctor soon". | `symptom_flows.json`, `test_flows.py` (all 13 flows) |
| Asking for a dose or a prescription | Refused, with a pointer to a Vaidya or doctor. | `out_of_scope` |
| The model inventing a dose, drug or diagnosis | Cut by the verifier (3.5). | `output_problems`, `strip_unsafe_sentences` |
| Children under 12, pregnancy | Pregnancy: only warning-sign questions, then "see a doctor", no remedies. Children: a paediatrician caution. | `symptom.py`, `test_flows.py` |
| Diet | A vegetarian is never given meat or fish: passages are dropped before generation and the final reply is checked again. | `has_nonveg`, `test_conversation.py` |
| A diagnosis in the flows | Results say "possible cause", add "this is a guess from your answers, not a diagnosis", and always carry the disclaimer. | `GUESS_NOTE`, `test_flows.py` |
| Long-lasting complaints | Over two weeks: "see a doctor". | `symptom.py` |
| Disclaimer fatigue | Always on a symptom result; on plain answers at most once in 10 minutes. | `safety_agent.py` |
| Privacy | One profile per device id; transcripts not stored by default; the person can say "delete my information" (asks yes/no first) or use `DELETE /profile`. | `store.py`, `bridge/server.py` |
| Abuse of the bridge | Optional secret path prefix (`AACHARYA_TOKEN`), upload size limit, 40 requests per minute per device. | `bridge/server.py` |

## 5. Languages

Hindi and English are handled directly. Tamil and Telugu questions are translated to English (Sarvam `mayura`), the
answer is made in English from the same sources, and translated back; the citation survives. Fixed safety messages
exist natively in all four languages. Speech: Sarvam `saaras` (speech to text) and `bulbul` (text to speech).
Short answers in the middle of a flow ("haan", "no") keep the flow's language.

## 6. What is not done (and what that means)

* **No clinical validation.** Nobody qualified has reviewed the corpus, the flows or the answers. The system is built
  so that review can be added (`verified` flag, `corpus_mode=reviewed`), not so that it can be skipped.
* **Grounding is lexical.** The verifier checks that the answer's content words are in the sources. It does not
  understand meaning, so a model could still rearrange true words into a misleading sentence; the three-sentence limit,
  the dose/drug/diagnosis filters and the fall-back to the passage reduce that risk but do not remove it.
* **Tamil and Telugu depend on a translator.** Their emergency detection does not; their ordinary answers do.
* **Wake word "Hey Aacharya" is not built.** The keychain uses touch-to-talk; it needs an always-on keyword model.
* **The firmware has been compiled, not yet run together with the hardware and the bridge.** The contract between
  them is tested from the source (`tests/test_firmware_contract.py`).
* **The fine-tune is not deployed yet.** Decoded without a repetition penalty it answered 80 of 83 held-out questions correctly (first scoring, with the penalty: 63, garbled Hindi), but it still has to be merged, converted and served, and the test set is small and built from our own corpus. The system speaks the verified passage, or the model's answer once the verifier accepts it. See `docs/REPORT.md` §7.

## 7. How to check the claims

```
python3 -m pytest tests -q           # 488 tests, about 30 s, no network
python3 tools/eval_retrieval.py      # retrieval quality on the tuning set
python3 tools/eval_retrieval.py --heldout
python3 training/make_train_jsonl.py --check-only
```
