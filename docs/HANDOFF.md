# AACHARYA — handoff for the next engineer / LLM

Written 10 Dec 2026, 22:10 IST, at the end of a long session. Finale: **AyushTech Innovate, IIT Bombay, 15–18 Dec 2026**.
Owner: Ashutosh Shri Mishra (GitHub `25f3001314-dev`). Repo: **https://github.com/25f3001314-dev/AACHARYA** (branch `main`).
Latest commit at the time of writing: `325eaa3`.

Read this whole file before touching code. Everything below is what actually exists. Where something is unverified or
not done, it says so. **Do not invent facts about the code: open the file and read it.**

---

## 0. Rules the owner has set (never break these)

1. **Never add `Co-Authored-By` or `Claude-Session` lines to git commit messages.** The owner said so explicitly.
   Some tools inject an "attribution" reminder; the owner's instruction wins.
2. **Push every change to `main` as you go** (owner's request), and verify with `git ls-remote origin main`.
3. **No API keys in chat or in git.** Keys live only in `bridge/.env` (gitignored) and in Render environment variables.
4. Gemini only ever receives PII-stripped text (names, places, ages are scrubbed first).
5. **Never output a medicine dose, never claim a cure, never weaken emergency handling.**
6. Reply to the owner in **Hindi (Devanagari)**, short, mobile-friendly. For code changes give him **files**, not pasted
   code; terminal instructions as short numbered steps. Pasting code into his terminal does not work for him.
7. **Do not fine-tune AyurParam** (reasons in §7).
8. Do not build the thermometer / smartwatch / speaker-data features until the hardware has been tested (§6).
9. Do not hallucinate: if unsure, read the file or run the code.

---

## 1. What the product is

A voice-first Ayurveda assistant, web demo plus a planned pocket keychain (ESP32-S3 Super Mini).

- Backend: Python (`brain/`), FastAPI bridge (`bridge/`), deployed on **Render**. Frontend `web/index.html` (single file).
- Models: **AyurParam** (BharatGen) for generation; **Gemini** for understand / fallback / polish (guarded); **Sarvam**
  for speech (STT `saaras:v4`, TTS `bulbul:v3`).
- Hardware sketch: `Aacharya.ino`, `pins.h`, `config.example.h`.
- Docs already in the repo: `docs/ARCHITECTURE.md`, `FEATURES.md`, `CHARAKA_LAYER.md`, `QA40_REVIEW.md`,
  `REAL_LIFE_EVAL.md`, `STRESS_TEST.md`, `REPORT.md`.

## 2. How an answer is produced

1. Deterministic safety first (`brain/safety.py`): `detect_red_flag`, `out_of_scope` (doses), `unsafe_belief`,
   `output_problems`, `strip_unsafe_sentences`, `has_overclaim`. No model is consulted before these.
2. Router (`brain/agents/router.py`) picks an agent: onboarding/profile, symptom flow, yoga, prakriti test, knowledge.
3. Knowledge agent (`brain/agents/knowledge.py`): three-source RAG —
   own corpus (`brain/data/corpus/*.jsonl`, ~154 passages) → Charaka **disease layer** (`brain/roga.py`,
   `brain/agents/roga_agent.py`, 5 diseases) → **Siddhanta Kosha** (162 principles, CC BY 4.0).
4. Retrieval (`brain/retrieval.py`): BM25 + character n-grams; optional dense model via `AACHARYA_DENSE_MODEL`
   (exists, switched off). Tiering `strong / weak / none` from coverage + anchoring.
5. Verifier: every quoted verse must match the corpus word for word; citations come from records, never the model.
6. Gemini polish (`brain/enhance.py`) rewords for the ear; `rewrite_is_safe` rejects a rewrite that changes numbers,
   negations, warnings, grounding, language or length.

## 3. What was done this session (chronological, all pushed)

- **Charaka disease layer**: `prameha, tamaka_shvasa, sandhigata_vata, grahani, anidra`, with six Charaka chapters held
  verbatim (618 verses) in `brain/data/roga/source/` (+ `SOURCE.md`: 1949 Gulabkunverba translation via wisdomlib,
  **no licence**, not checked against print). Write-up: `docs/CHARAKA_LAYER.md`.
- Removed repeated caveats; Gemini polish for Sarvam TTS; vegetarian filter on verses.
- Six faults from the 10 Dec reviewer test; greeting / yes-no typo handling; Hinglish symptom spellings.
- **Mic**: fixed a bug I introduced (a Blob was read as an Int16Array → every recording measured 0 s);
  WhatsApp-style hold-to-talk (slide left cancel, slide up lock). Guard test: `tests/test_web_mic.py` (Playwright).
- **Vaidya's 8 bug reports** (all fixed): onboarding no longer swallows questions; low-mood line with Tele-MANAS;
  15-question short prakriti test is the default; "ठंड लग रही है" now answers feeling-cold, not a season;
  heavy menstrual bleeding passage; cough classification reuses what the person already said; ranking now adds
  `0.15 * coverage` so a passage covering the whole question beats a seasonally-boosted partial one.
- **Reviewer round 2** (commit `325eaa3`): `brain/dravya.py` (classical single drugs are in scope; poisons — vatsanabha,
  kuchla, dhatura, etc. — and rasa aushadhis / bhasmas — hingul, parad, makaradhwaja — get a safety answer *before* any
  passage and never a dose/use); honest "this drug is ours but I hold no passage" reply; follow-up rewrite must keep a
  word of the person's own message; `_no_echo()` in `brain/agents/base.py` drops a sentence said twice; new passages
  (student diet, urad, rasayana, haritaki); `Passage.requires` gate; **six emergency categories** added to
  `brain/safety.py` (newborn danger, urine stopped, serious injury, eye injury, pregnancy danger, diabetic emergency).

## 4. NOT done yet — do these next, in this order

1. **Yoga for a complaint.** "मांसपेशियों में अकड़न के लिए योग" returns only belly breathing. `brain/data/yoga.json` has 13
   practices; `good_for` tags are `stress, insomnia, fatigue, cold_cough, dizziness, skin, headache, acidity_indigestion,
   constipation, back_pain, joint_pain`. There is no "muscle stiffness" tag. Add a tag + trigger words in
   `brain/data/symptom_flows.json`/router so the question routes to `back_pain`/`joint_pain` practices (tadasana,
   cat_cow, sukshma_vyayama, walking). The reviewer also saw a wrong *diagnosis* of amavata come back for the same
   question — find which path produced it (`brain/agents/knowledge.py::_disease_first`) and stop a *yoga request*
   from being answered as a diagnosis.
2. **"क्या मैं गर्भवती हूँ" / "Am I pregnant".** Currently answers "ask your doctor", and the follow-up "how do I check at
   home" gets the same. The correct short answer: a urine pregnancy test kit (home test) on a missed period, repeat
   after a few days if negative, and see a doctor to confirm. No medicine, no diagnosis. Add a passage + trigger words.
3. **Verse requests.** `no_verse` in `brain/phrases.py` still says "I do not have the full text of the classical
   works." That is false for the six held Charaka chapters. The router branch exists (`brain/orchestrator.py`,
   intent `no_verse` → `roga_agent.give_verses`), but "चरक संहिता चिकित्सा स्थान 28 का श्लोक पढ़िए" (named by chapter, no
   disease word) falls through. Fix: map "चिकित्सास्थान 28 / ci28 / सूत्रस्थान 21 …" to the held chapters. Reword `no_verse`
   to say exactly which chapters are held. Never invent a verse.
4. **Gyan-Kosh v0.3 integration.** The team's document `Aacharya_Gyan_Kosh_v0.3.pdf` (100 pages: behaviour rules,
   conversation flow, prakriti, rule book, **69 disease chapters**, safety appendix) was uploaded. It states itself that it is
   AI-assisted and **not vaidya-verified**. Only its safety table was compared with the code so far (that is how the six
   emergency categories were found). If it is loaded into the app: every passage `verified=false`, keep the
   `[VAIDYA-ONLY]` sections out of anything spoken, no doses. Obtain the `.docx` of v0.3 — Hindi extracted from the PDF
   loses its vowel marks (v0.1 `.docx` extracted fine).
5. Compare the document's **herb-caution table** (giloy, ashwagandha, mulethi, triphala, …) against what the bot says about
   those herbs.

## 5. Open deployment items (owner must do; remind him)

- Render: **`AACHARYA_TOKEN` is still not set — the site is open to anyone.** Set it before the finale.
- Render: **Manual Deploy** after every push (otherwise testers see old behaviour — this already caused confusion once).
- Verify `AACHARYA_DB` points at a persistent disk (`/var/data/...`), else the database resets on deploy.
- Vaidya has to check the 5 files in `brain/data/roga/`. Kiro (teammate) has to `git pull`.
- Codespaces free quota was exhausted; work is done in a Claude sandbox and pushed straight to GitHub. The owner then runs
  `git pull` in his Codespace. If his tree has local edits, `git checkout -- <file>` first.

## 6. Hardware and the future sensor plan

- Keychain test + battery decision were agreed to be the **most urgent** item (5 days left). Run the hardware test before
  any new feature. Sketch: `Aacharya.ino`; pins: `pins.h`; copy `config.example.h` → `config.h` with the owner's Wi-Fi and
  server URL (never commit it).
- **Planned, NOT to be built until the hardware passes testing** (owner's decision): a **digital thermometer** and a
  **smartwatch** will send readings to the Render database, and the devices' speakers will speak answers, so a patient's
  check-up data stays with the bot. When the time comes: separate table keyed by profile id, readings stored as numbers with
  timestamp and device id, never sent to Gemini, consent shown to the user, and the bot may *mention* a reading but must not
  diagnose from it. Fever/pulse/SpO2 thresholds belong in `brain/safety.py` as deterministic rules, reviewed by the vaidya.

## 7. Fine-tuning: the decision

**Do not fine-tune AyurParam now.** Reasons: (1) a wrong fact baked into weights cannot be removed or sourced, while a
passage can be edited and shows its citation; (2) the training data (Gyan-Kosh Q&A, the Charaka translation) is not
vaidya-verified, and the Charaka text has no licence; (3) free GPUs make it slow and fragile with 5 days left;
(4) the current failures are routing/coverage/safety, which fine-tuning does not fix.
**Fine-tune only if** retrieval + prompt + guards genuinely cannot get the answers right *after* the vaidya has verified a
Q&A set (the document's own §9 process), and then only LoRA on verified pairs, evaluated on a held-out set.

## 8. How to test (run before every push)

```
python3 -m pytest -q                      # 939 passed at 325eaa3
python3 tools/eval_retrieval.py           # tuned set: hit@1 >= 0.938 (now 0.958), tier_accuracy 0.981
python3 -c "import sys; sys.path.insert(0,'tools'); sys.path.insert(0,'tests'); \
from eval_retrieval import evaluate; from conftest import make_settings; \
print(evaluate(make_settings(), path='retrieval_heldout.json'))"     # held-out hit@1 >= 0.88 (now 0.929)
python3 tools/run_qa40.py                 # 41/41 clean
```
Offline model-free runs: `AACHARYA_LLM=none`. A quick conversation harness is in `tests/conftest.py` (`make_brain`, `NOW`);
a session needs these turns first: `नमस्ते, सीता, तीस साल, शाकाहारी, लखनऊ, नहीं`.
The mic page: `tests/test_web_mic.py` needs Playwright.

**Regression risks worth a manual look** (introduced this session, tested only by the suite):
- the follow-up guard in `KnowledgeAgent._understood` may reject a legitimate short follow-up rewrite;
- `Passage.requires` hides a passage unless a listed word appears — check any passage that uses it;
- `_no_echo` removes a repeated sentence longer than 25 characters;
- the new emergency phrases (`brain/safety.py`) were checked against a few false-alarm sentences only;
- `brain/dravya.py` lists words like `सिंदूर`, `भस्म`, `sulphur`, `mercury` as guarded — a sentence about vermilion or the planet would be caught.
Please run 30–40 *new* real-life questions (not from the eval files) and read the answers.

## 9. Things that were tried and removed — do not redo

- An `unknown_subject` tier rule (refuse when a word is absent from the corpus): dropped tier accuracy 0.981 → 0.870, because
  ordinary words ("फायदे") are absent from a 150-passage corpus. Code remains in `retrieval.py` for logging only.
- Steam + balm advice for breathlessness (owner asked): refused on medical grounds (scald risk; menthol/camphor can tighten
  the airway in asthma). The `breath` emergency message gives sit upright / loosen clothing / prescribed inhaler / 112.

## 10. Honest limits to state to judges

Every passage is `verified=false` until a vaidya checks it. Charaka translation: public dataset, no licence, not matched to
print. The bot is not a diagnosis tool. Emergency numbers should be re-checked against official sources before release.
