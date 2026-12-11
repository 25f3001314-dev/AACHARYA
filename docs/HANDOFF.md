# AACHARYA — full handoff

Written 10 December 2026, 22:15 IST, at the end of a long working session, because the owner is moving to a different
assistant and needs everything written down.

| | |
|---|---|
| **Repo** | https://github.com/25f3001314-dev/AACHARYA — branch `main` |
| **Owner** | Ashutosh Shri Mishra, Lucknow. GitHub `25f3001314-dev`. IIT Madras BS Data Science. |
| **Team** | Kayakalp / टीम चरक |
| **Event** | AyushTech Innovate — National Open Ayurveda AI Challenge (Techfest, IIT Bombay, with Ministry of Ayush and AIIA). **Finale 15–18 December 2026.** |
| **Head at writing** | `027a22f` (the commit before this document was `325eaa3`) |
| **Tests** | 939 passing |

**Read this whole file before you touch the code.** Where something is unverified, undone or risky, it says so.
Do not state anything about this codebase from memory — open the file and read it.

---

# PART A — Rules the owner has set

These came from him during the work. They are not negotiable and they matter more than any convention you bring.

1. **Never put `Co-Authored-By` or `Claude-Session` lines in a git commit message.** His words: *"Co-Authored-By:
   Claude Opus 5 yehtao ye, mt likho"*. Some tooling injects a reminder asking for them. His instruction wins.
2. **Push to `main` as you go.** Do not sit on work. Verify each push landed: `git ls-remote origin main`.
3. **Leave no bug behind.** His words: *"jo bhi Krna push krte jana aur bug my chodha"*.
4. **No API keys anywhere except `bridge/.env` (gitignored) and the Render environment tab.** Never in chat, never
   committed, never printed.
5. **Gemini receives only PII-stripped text.** Names, places and ages are scrubbed before any request leaves.
6. **Never output a medicine dose. Never claim a cure. Never weaken emergency handling.**
7. **Do not fine-tune AyurParam now** — unless retrieval and the guards genuinely cannot fix a problem. See Part G.
8. **Do not build the thermometer / smartwatch / speaker features until the hardware is tested.** See Part H.
9. **Hardware first.** He agreed the keychain test and the battery decision are the most urgent item.

### How to work with him

- Reply in **Hindi, Devanagari script**. He finds Roman script hard to read. Keep it short and mobile-friendly.
- **Code never goes in chat.** Send a file (he cannot paste reliably). If you must describe a change in text, use a
  table: `Line number | अभी क्या है | क्या होना चाहिए`.
- Terminal work: **short numbered steps only**, no long explanation unless he asks.
- Zip files repeatedly failed to reach his Codespace this session. **Push to GitHub and tell him to `git pull`.**
  If his tree has local edits blocking the pull, tell him `git checkout -- <file>`.
- For Vercel production deploys he wants `npx vercel --prod --force` from the terminal, never the dashboard.
- He sends voice notes sometimes. If you cannot process audio, say so and ask him to type.
- He is building this nearly alone, under time pressure, in a second language. Be direct about what is broken.

---

# PART B — What the product is

A **voice-first Ayurveda companion**: a web demo today, and a pocket keychain (ESP32-S3 Super Mini with microphone,
speaker and a round eye display) that listens in Hindi, English, Tamil or Telugu and answers aloud about daily routine
(dinacharya), seasonal routine (ritucharya), food, yoga, prakriti and first questions about common complaints — and
says where each answer came from.

| Piece | Where | Note |
|---|---|---|
| Brain (all the logic) | `brain/` | ~7,700 lines of Python |
| HTTP bridge | `bridge/server.py` (262 lines) | FastAPI; deployed on **Render** |
| Web page | `web/index.html` (497 lines) | one self-contained file, no build step |
| Keychain firmware | `Aacharya.ino`, `pins.h`, `config.example.h` | compiles; **not yet run on the board with the bridge** |
| Installer page | `dist/Aacharya_Installer.html`, `tools/make_installer.py` | |
| Fine-tune work | `training/` | notebooks, `train.jsonl` (803 rows), three run results |

**Models.** Generation: **AyurParam** (IIT Bombay / BharatGen), reached through a **Hugging Face Space** (moved there
from Colab). Understanding, fallback and rewording: **Gemini** (`gemini-3.5-flash`), each role guarded. Speech:
**Sarvam** — STT `saaras:v4`, TTS `bulbul:v3`.

### Environment variables (full list is in `bridge/.env.example`)

`SARVAM_API_KEY`, `HF_TOKEN`, `AACHARYA_LLM` (`auto|space|openai|transformers|extractive`), `AACHARYA_LLM_URL`,
`AACHARYA_DB`, `AACHARYA_TOKEN`, `SARVAM_TTS_SPEAKER`, `SARVAM_TTS_PACE`, `AACHARYA_TZ_OFFSET_MIN`, `GEMINI_API_KEY`,
`GEMINI_MODEL`, `AACHARYA_GEMINI_ROLES`, `AACHARYA_HISTORY`, `AACHARYA_DENSE_MODEL`.

`AACHARYA_LLM=none` (or `extractive`) runs the whole brain with no model at all — use it for fast offline testing.

---

# PART C — How an answer is produced

1. **Deterministic safety runs before any model** (`brain/safety.py`, 671 lines): `detect_red_flag`, `out_of_scope`
   (doses and prescriptions), `unsafe_belief`, `output_problems`, `strip_unsafe_sentences`, `has_overclaim`,
   `low_mood`. Nothing a model says can bypass these.
2. **Router** (`brain/agents/router.py`): picks profile/onboarding, a symptom flow, yoga, the prakriti test, or
   knowledge. `interrupt()`, `is_about_our_subject()`, `flow_hits()` live here.
3. **Knowledge agent** (`brain/agents/knowledge.py`, 594 lines) — three sources in order:
   - **own corpus** — `brain/data/corpus/*.jsonl`, ~154 passages, every one `verified: false`;
   - **Charaka disease layer** — `brain/roga.py` + `brain/agents/roga_agent.py`, 5 diseases;
   - **Siddhanta Kosha** — `brain/kosha.py`, 162 principles, CC BY 4.0.
4. **Retrieval** (`brain/retrieval.py`, 403 lines): BM25 + character n-grams, optional dense embeddings via
   `AACHARYA_DENSE_MODEL` (the code exists; it is **off**, and Hugging Face is blocked from the sandbox).
   Tiers `strong / weak / none` from `tier_for(best, strong_coverage, min_coverage)`, gated by `anchored`,
   `off_topic` and `coverage`.
5. **Verifier**: a quoted verse must match the corpus word for word. Citations are built from records, never from
   what the model said.
6. **Gemini** (`brain/enhance.py`): `understand` (turn a short follow-up into a whole question), `fallback` (answer
   from the retrieved passages when AyurParam is unreachable), `polish` (reword for a text-to-speech voice).
   `rewrite_is_safe()` rejects a rewrite that changes a number, a negation, a warning, the grounding, the language
   or the sentence count.

### The 5 diseases in the Charaka layer

`prameha`, `tamaka_shvasa`, `sandhigata_vata`, `grahani`, `anidra`. Each file in `brain/data/roga/` has `names`
(the disease called by its name) and `loose` (how a person describes the complaint), `chapters`, `device_hi/en`, and
eight fields: `nidana, purvarupa, rupa, sutra, pathya, apathya, doctor, why` — each with its own `verses` list.

Six Charaka chapters are held **verbatim** in `brain/data/roga/source/`: `su21, ni4, ci6, ci15, ci17, ci28` —
**618 verses**. `brain/data/roga/source/SOURCE.md` states the provenance honestly: the 1949 Gulabkunverba translation,
scraped from wisdomlib, **no licence**, **not checked against a printed copy**. Keep saying that.

---

# PART D — Everything done in this session, in order

Each item below was built, tested and pushed. Commits are listed in Part E.

### 1. The Charaka disease layer (the biggest addition)

The owner asked whether `github.com/gita/Datasets/tree/main/Ayurveda/charak-samhita` was worth keeping and whether a
disease-specific bot would be a "wow factor" for the judges. Answer: yes, for long-standing illnesses where a person
wants to understand their condition. Built `brain/roga.py`, `brain/agents/roga_agent.py`, the five disease files, the
six source chapters, and `docs/CHARAKA_LAYER.md`.

He pushed back hard and rightly: *"tum ayurveda kr dr thode ho, tumne apne mn se khud kyu likha"* — you are not an
Ayurveda doctor, why did you write this yourself. The honest answer is that summarising **is** interpretation, and no
vaidya has checked it. That is why every passage is `verified: false` and the vaidya still has to review those five
files.

### 2. Fewer caveats, better spoken Hindi

He asked to remove two repeated lines ("शब्द मेरे हैं…", "ये सिर्फ़ सलाह है, इलाज नहीं") because *"मरीज़ सुनते सुनते पक
जाएगा"*. Removed, without weakening safety: `PLAIN_DISCLAIMER_EVERY_S = 86400` in `safety_agent.py`. Gemini's
`polish` role now rewords roga and kosha answers too (`KnowledgeAgent._speak`), so they sound spoken rather than like a
form being filled in — and still pass `rewrite_is_safe`.

### 3. The 10 December reviewer's six faults — fixed (commit `4091428`)

| Fault | Cause | Fix |
|---|---|---|
| the disease layer answered a **dose** question | `_disease_first` ran before the scope check | `out_of_scope` guard moved ahead of the disease layer |
| "`<name>` की कितनी मात्रा लूँ" slipped through | the amount word came *after* the question word, which both patterns missed | a third alternative in `_DOSE_OF_SOMETHING` |
| a long multi-part question was hijacked by the word "निद्रा" | any disease word anywhere captured the turn | `_illness_is_the_subject()` — the illness must be the subject (≤2 sentences, ≤14 words); "निद्रा" moved to `loose` |
| a verse citation "Cikitsasthana 6.4" was cut in half | sentence filtering split on the dot | the locator is now written without dots: `f"{ATTRIBUTION_EN}, {_STHANA[sth]} {chap}, verse {vid}"` |
| a vegetarian asking **about** fish was never told anything | the diet filter dropped the passage they asked for | foods the person asked about are exempted, at retrieval **and** at output |
| every emergency gave the same generic message | `red_flag_message` collapsed everything but self-harm to "default" | the real category is passed through; a `breath` message was written (sit upright, loosen clothing, prescribed inhaler, then 112) |

Also added in that round: `_NUMBER_WITH_UNIT` (a number beside gram/spoon/tablet/goli is a dose, even when nobody says
"मात्रा" — "aswganda 5 gram lu kya" used to slip through), and twelve corpus passages including the panchakarma pages
(`nasya-karma`, `basti-karma`, `virechana-karma`, `kavala-gandusha`) after a screenshot showed the bot answering a
nasya question with vamana.

### 4. Greetings and yes/no as people really type them

`brain/nlu.py`: `_squeeze()` collapses doubled Latin letters; `_in()` also tries two and three tokens joined, so
"nm aste" is recognised; the yes/no, greeting and thanks lists grew; greetings are rejected as names (so "hyy" is not
saved as somebody's name); `is_greeting` / `is_thanks_or_bye` use **ordered** token lists, because joining a `set` once
produced "astenm".

### 5. The microphone — a bug I caused, and the rewrite

I broke voice input with `new Int16Array(wav.slice(44))` on a Blob — every recording measured 0 seconds. He was right
that it had worked before (*"phle kr rhi thi"*). Fixed to `new Int16Array(await wav.arrayBuffer(), 44)` and added
`tests/test_web_mic.py` (Playwright) so it cannot happen silently again: 2 s loud → sent, 0.2 s → "too short",
2 s quiet → "too quiet".

Then, at his request, a **WhatsApp-style press-and-hold microphone** in `web/index.html`: `micUi(state, seconds)` with
states `idle / rec / cancel / locked / busy`; `startRecording` / `stopRecording(cancel)`; pointer handlers
`pressStart / pressMove / pressEnd`; **slide up past −60 px locks**, **slide left past −70 px cancels**; SVG microphone,
speaker and paper-plane icons; a padlock cue above the button. `form.recording #q, form.recording #send
{ display:none }` and `.rechint.on { order:-1 }` so the hint fills the row while the mic stays on the right.
After every edit to that file I extracted the page JavaScript and ran `node --check` on it.

### 6. The BAMS vaidya's eight reports — all fixed

She tested the live site and sent screenshots over WhatsApp.

| # | Her words | What was wrong | Fix |
|---|---|---|---|
| 1 | "Name, Age ke baad kuch kaam nahi kar raha" | onboarding swallowed every later question | `can_be_the_answer()`, `onboard_may_interrupt`, `onboarding_reask()` in `profile.py` |
| 2 | no sympathy when she said she felt low | nothing recognised low mood | `low_mood()` in `safety.py`, `low_mood_note` phrase, prepended in `symptom.py::start` with Tele-MANAS 14416 |
| 3 | "Sardi me kya khana" ignored after name/age | same onboarding fault | as #1 |
| 4 | "Prakriti ke questions jaada hain" | the full test was the default | 15-question short test is now the default — `short_order`, `n_short`, `order_for(short)`, `score(..., short=False)` in `prakriti.py`; `wants_the_full_test()`, `ptest_start(turn, short=None)` in `profile.py` |
| 5 | "Thand lag rahi hai → ritu ke baare me bata rha hai" | the Hemanta season passage was pushed up by the seasonal nudge although it covered 41 % of the question | new passage `thand-lagna-shita`; **ranking now adds `0.15 × coverage`**, so a passage that answers the whole question beats a partly-matching one |
| 6 | constipation | a passage had been added the same day | she had tested an old deploy |
| 7 | "Excessive bleeding in periods" → general periods answer | nothing on heavy bleeding | new passage `artava-atyadhika-raktapradara` (asrigdara / rakta-pradara), answer first, with the signs that need a doctor the same day |
| 8 | "गले में कफ़ है" asked too many questions | the flow ignored what she had already said | `_answer_from_the_complaint()` in `symptom.py`; `already_yes` / `already_no` word lists on the `cold_cough` questions `dry`, `phlegm`, `runny` — two fewer questions, and it lands on कफज कास |

### 7. Her second round — five more reports, four fixed

| Her words | Fix |
|---|---|
| "Herb Allowlist: it rejected 'Haritaki' as outside its scope" | **`brain/dravya.py`** (new, 104 lines) — classical single drugs are in our subject. New passage `dravya-haritaki`. A drug we hold nothing on now says *"यह द्रव्य आयुर्वेद का ही विषय है, पर मेरे संग्रह में इस पर कोई अंश नहीं है"* instead of "outside my scope". |
| "Vatsanabha/Hinguleshwar repeated the previous Vamana answer" | Two separate faults. **(a)** Those are aconite and a mercury preparation — they now get a **safety answer before any passage is weighed**: visha/upavisha or rasa-aushadhi, vaidya only, no quantity, no use, and "if someone has swallowed it, call 112". **(b)** The repeat itself: a short message is sent to Gemini with the previous question so follow-ups work, and for words it does not know it handed back the *previous* question. Now **the rewrite must still contain one of the person's own words**, or it is rejected (`understand_rejected / lost_the_question`). |
| "Repetition loop — the exact same paragraph twice" | `_no_echo()` in `brain/agents/base.py`: within one answer, a sentence longer than 25 characters is never said twice. Every answer passes through `Turn.say`, so this covers all paths. |
| "Food advice for student — no answer" / "Rasayan chikitsa — no answer" / "urad ki dal" | three new passages: `ahara-student-study`, `rasayana-chikitsa`, `ahara-urad-masha` |
| "Muscle stiffness ke liye yoga — gave an amavata diagnosis instead" | **NOT FIXED.** See Part F. |
| "Am I pregnant → only 'consult your doctor'. Suggestion: mention a pregnancy test kit" | **NOT FIXED.** See Part F. |
| "In Test 5 the bot says it has no full text of the classical works" | **NOT FIXED** — and it is now a false statement, because six Charaka chapters are held. See Part F. |

### 8. A new retrieval control: `Passage.requires`

Adding the student-diet passage broke `ghee kitna khana chahiye`, because that passage mentions ghee in passing.
A passage may now declare words the question must contain, or it is not offered at all:

```python
"requires": ["विद्यार्थी", "छात्र", "पढ़", "स्टूडेंट", "student", "padh", "exam", "परीक्षा", "study", "मेध्य", "medhya"]
```

Nearly every passage leaves it empty. Use it only for a passage about one kind of *person* (student, child), which
otherwise shares all its ordinary words with the rest of the corpus.

### 9. Six missing emergency categories, found from the team's own document

The owner uploaded `Aacharya_Gyan_Kosh` v0.1 (.docx), v0.2 and v0.3 (PDF) mid-session. Its safety table lists **16**
emergency categories; `brain/safety.py` had **13**. The six that were missing are now in (`_EXTRA_RED_FLAGS` plus
`RED_FLAGS +=`):

`newborn` (fever in a baby under three months, baby not feeding, very lethargic, ribs drawing in) · `urine_stop`
(not passing urine at all) · `injury` (deep head injury, broken bone, bad burn, electric shock, drowning) ·
`eye` (eye injury, chemical in the eye, sudden loss of vision) · `pregnancy_danger` (bleeding in pregnancy, the baby
stopped moving) · `diabetic` (sugar very low with sweating; very high with vomiting).

Every phrase is deliberately **specific**. A loose word here would bring back the false "call 112" on ordinary words
like "kya" that was fixed earlier in the project. They were checked against false-alarm sentences
("पेशाब बहुत आता है", "मेरा बच्चा खेल रहा है", "भूख नहीं लग रही") — none fires.

### 10. Off-topic help he asked for (not code)

- Advised another team (Apurva's) on three project ideas; wrote the "सेतु" idea as Hindi and English WhatsApp drafts
  for their Ayurveda doctor.
- A friend suggested RAG / LangChain / MedGemma; explained in English what of it we already do and why fine-tuning is
  not the answer here.
- Advice on a Claude student-build submission form, and on the exhausted GitHub Codespaces quota.

### 11. One request I refused, and why

He asked that breathlessness in a cough suggest **steam and balm** and "see a doctor soon" rather than "at once".
I declined the steam and the balm — scald risk, and menthol or camphor can tighten the airway in asthma — and kept
112. What the `breath` emergency message now says instead is genuinely useful first aid: **sit upright, loosen tight
clothing, use the prescribed inhaler if there is one, then 112.** If a vaidya or doctor overrules this, follow them,
not me.

---

# PART E — Commit history of this session

All pushed to `main`, all without attribution lines.

| Commit | What |
|---|---|
| `520f6f1` | रोग-परत, fewer caveats, better Gemini Hindi |
| `ed6b431` | charaka roga layer |
| `4091428` | the six faults from the 10 Dec review |
| `0a74ff0` | greetings and yes/no as people type them |
| `1d12db6` | say why the microphone failed; `hy`/`hyy` as greetings |
| `7cc3756` | Hinglish symptoms, the missing panchakarma pages, hold-to-talk |
| `48d61d4` | hold to talk: slide left to cancel, slide up to lock |
| `61b3591` | **the microphone fix** — every recording was measured as zero seconds |
| `5a47579` | the vaidya's remaining reports: feeling cold, heavy bleeding, low mood |
| `325eaa3` | reviewer round 2: classical drugs, poisons, repeats, six emergencies |
| `027a22f` | this document |

Earlier, before this session: `e1ddca6` (110,000-question stress-test tool), `bf7ea52`, `0a2b43b` (100 human-written
questions), `412c440` (stress-test failures fixed).

---

# PART F — What is NOT done. Do these first, in this order.

### F1. Yoga for a named complaint — **broken, reproduces every time**

"मांसपेशियों में अकड़न के लिए योग बताइए" returns only belly breathing, and the reviewer saw an **amavata diagnosis**
come back for the same question. Two bugs in one.

`brain/data/yoga.json` holds 13 practices. Their `good_for` values are flow ids:
`stress, insomnia, fatigue, cold_cough, dizziness, skin, headache, acidity_indigestion, constipation, back_pain,
joint_pain`. **There is no tag for stiffness**, so `YogaAgent.pick()` finds no issue and falls back to the general
list. The right practices already exist: `sukshma_vyayama`, `cat_cow`, `tadasana`, `walking`.

Do: map stiffness words (अकड़न, जकड़न, akadan, jakadan, stiffness, stiff) onto `joint_pain`/`back_pain` — in the flow
triggers (`brain/data/symptom_flows.json`) or in a word map inside `brain/agents/yoga.py`. Separately, make sure a
request **for yoga** is never answered as a **diagnosis** — look at `KnowledgeAgent._disease_first` and the router
order.

### F2. "Am I pregnant" — **the reviewer's own suggestion, not built**

Today both "क्या मैं गर्भवती हूँ" and the follow-up "घर पर कैसे जाँचूँ" answer only "see a doctor". Her suggestion was
right and safe: a **home urine pregnancy test kit**, used on a missed period with the first morning urine, repeated
after a few days if it is negative, and confirmed by a doctor. No medicine, no Ayurvedic pregnancy diagnosis, no
quantity. Add a passage plus trigger words.

### F3. Verse requests — **the bot now says something false**

`no_verse` in `brain/phrases.py` still says *"मेरे पास ग्रंथों का पूरा मूल पाठ नहीं है"* — I do not have the full text.
Since the Charaka layer landed, **that is untrue for six chapters**.

The route exists: `brain/orchestrator.py`, intent `no_verse` → `roga_agent.look_up(turn)` → `give_verses()`. It works
when the **disease** is named. It falls through when the **chapter** is named — "चरक संहिता चिकित्सा स्थान 28 का श्लोक
पढ़िए". Do: map chapter references (चिकित्सास्थान 28 / ci28 / Cikitsasthana 28 / सूत्रस्थान 21 / su21 …) to the held
chapters, and reword `no_verse` to name exactly which chapters are held and offer them. **Never invent a verse** —
the anti-hallucination guard is one of the things the reviewer praised.

### F4. The team's Gyan-Kosh document

Four versions were uploaded: **v0.1 `.docx`**, **v0.2 PDF (64 pp)**, **v0.3 PDF (100 pp)**, **v0.4 PDF (119 pp,
11 December)**. **v0.4 is the current one.**

v0.4 adds, over v0.3: a **universal question bank** (pp 15–19) — the screening questions to ask in any complaint,
grouped as duration/severity, site and nature, what makes it better or worse, **the danger question for each
complaint category**, appetite and stool, sleep and mood, food and routine, past illness and medicines, women's
questions, and how to ask for a child, an elderly person or somebody else; **hard answers to profile questions**
(p 20) — what to do when a name is not heard, a nickname is given, an age is vague; and **fourteen pages of sample
dialogues** (pp 21–34), which are the best ready-made test material in the whole document.

Two rules from its safety appendix were missing from the code and have now been built (commit `1abafac`): **no remedy
for a child under twelve**, and **no herb advice in pregnancy**. Its other special-situation rules are still unbuilt
— see F6.

Note that **Parts 3, 6 and 8 are still not in the document**, although the text refers to "भाग 8 के प्रश्न-उत्तर" as
the test set twice. Ask for Part 8; it is the evaluation set this project needs.

The document also states plainly, on its own page 4, that **retrieval is the right approach and fine-tuning is not** —
the same conclusion as Part G below. Useful to quote to judges. Its contents: Part 1 behaviour rules, Part 2 conversation flow, Part 4 prakriti and clinical
reasoning, Part 5 the desha/kala/ritu rule book, **Part 7 — 69 disease chapters**, Part 9 safety appendix.

The 69 conditions include ones we have nothing on: jaundice, anaemia, gout, sciatica, psoriasis and vitiligo, eczema,
ringworm, urticaria, painful periods, PCOD, leucorrhoea.

Two practical points:
- **Get the `.docx` of v0.3.** Hindi extracted from those PDFs loses its vowel marks ("विषय" comes out as "वषय"), so it
  cannot be ingested from the PDF. The v0.1 `.docx` extracted perfectly.
- The document **says of itself** that it is AI-assisted and **not vaidya-verified**, that it holds no verse numbers,
  and that it deliberately contains no doses. So: load every passage as `verified: false`, keep `[VAIDYA-ONLY]`
  sections out of anything spoken, and keep the no-dose rule.

### F6. Special-situation rules from v0.4 that are still unbuilt

From page 15. Each is cheap and each is a real behaviour a reviewer will test:

- **"फिर से बताओ" / "रुको" / "बंद करो"** — repeat the previous answer, stop, or pause. Today "फिर से बताओ" resets to
  "how can I help you". It should say the last answer again.
- **Misheard or half a sentence** — "मैं ठीक से सुन नहीं पाया, कृपया फिर से बताइए", and after three failures fall back
  to a plain yes-or-no question.
- **Asking for somebody else** ("मेरी माँ को…") — ask that person's age, whether she is pregnant, and what medicines
  she takes; answer for her; and **do not write any of it into the user's own profile**. Today it is answered as if the
  user had the complaint.
- **An elderly person alone** — speak slowly, one thing at a time, repeat, and suggest having somebody with them when a
  danger sign appears.
- **The person goes quiet** — after eight seconds, "मैं सुन रहा हूँ", then standby. (Keychain behaviour.)
- **No internet** — say "अभी इंटरनेट नहीं है, थोड़ी देर बाद पूछिए" and **invent nothing**.
- **Subject changes mid-flow** — stop the old thread, start the new one, and ask whether to come back to the old one.

Also compare its **herb-caution table** (giloy, ashwagandha, mulethi, triphala and haritaki, aloe vera, fenugreek,
ginger/garlic/turmeric, cinnamon, honey, brahmi/shankhpushpi, black pepper/pippali, neem/karela) against what the bot
says about those herbs. A person on diabetes medicine asking about giloy, or a pregnant person asking about triphala,
should hear the caution. `brain/dravya.py` is the natural home for that.

### F5. Deployment — the owner must do these

- **`AACHARYA_TOKEN` is still empty. The site is open to anyone and anyone can spend his Sarvam credit.** Set it
  before the finale, and set the keychain's bridge URL to `https://<host>/<token>`.
- **Press Manual Deploy on Render after every push.** This already caused confusion once — the vaidya reported a bug
  that had been fixed, because she was testing an old deploy.
- Check `AACHARYA_DB` points at a persistent disk (`/var/data/…`), or profiles reset on each deploy.
- The vaidya still has to review the five files in `brain/data/roga/`.
- Kiro (teammate) has to `git pull`.

---

# PART G — Fine-tuning: the decision and the reasoning

**A fine-tune already exists.** Adapter A was trained earlier (see `training/`, `train.jsonl` with 803 rows, and the
three run files in `training/runs/`). It was evaluated on 83 held-out questions — 82 right, 81 on a rerun — and it
serves the AyurParam Space. **The keychain itself runs retrieval plus rules, not the adapter.**

**The decision taken this session: do not fine-tune on the Charaka repository or on the Gyan-Kosh.** Four reasons,
which he asked me to write in English so he could pass them on:

1. A wrong fact baked into weights cannot be removed or sourced. A passage can be edited, and it shows its citation.
   With a vaidya still to verify the content, that difference is the whole argument.
2. The data is not verified. The Charaka translation has **no licence** and has not been matched to print; the
   Gyan-Kosh says of itself that no vaidya has checked it. Training on unverified text dissolves the error into the
   model where nobody can find it.
3. Free GPUs make it slow and fragile, with the finale days away.
4. **The failures we actually have are routing, coverage and safety** — a question going to the wrong agent, a missing
   passage, a scope rule too narrow. Fine-tuning fixes none of those. Every bug fixed today proves the point.

**Fine-tune only if** retrieval, prompting and the guards have genuinely failed on a problem, and then only LoRA, only
on **vaidya-verified** pairs (the document's own Part 9 describes the verification process), evaluated on a held-out
set that was never trained on. His instruction: *"ab fine tune na Krna but agr videsh chhje mitii chhje theek nhi ho
pati to Krna"* — do not fine-tune now, but do it if things cannot be fixed otherwise.

---

# PART H — Hardware, and the sensor plan for later

**Now (most urgent).** Run the keychain once, end to end, with the bridge, and decide the battery. Firmware is
`Aacharya.ino`; pins in `pins.h`; copy `config.example.h` → `config.h` with his Wi-Fi and the server URL and
**never commit it**. `tests/test_firmware_contract.py` checks the firmware/bridge contract from the source only — it is
not a substitute for running the board. Five days, and this is the one risk that cannot be fixed by typing.

**Later, only after the hardware passes** (his explicit instruction — *"ye krege abhi nhi jab tak hardware per testing
nhi hoti h"*): a **digital thermometer** and a **smartwatch** will send readings into the Render database, and the
devices' speakers will also carry the answers, so a patient's check-up data stays with the bot across visits.

When that is built, these are the constraints it must honour — they follow from rules he already set:

- A separate table keyed by profile id; each reading stored as a number with a timestamp and a device id.
- **Readings never go to Gemini.** They are personal data, and the PII rule already covers this.
- The person is shown what is being stored and can delete it (the "delete my data" path already exists).
- The bot may **mention** a reading. It must not **diagnose** from one.
- Thresholds (fever, pulse, SpO2) belong in `brain/safety.py` as deterministic rules — not in a prompt — and a vaidya
  or doctor must review the numbers before they go live.

---

# PART I — How to test, every time, before you push

On a fresh machine or a new Codespace, install first — nothing is preinstalled:

```bash
pip install -r requirements-dev.txt
python3 -m playwright install chromium    # only for tests/test_web_mic.py
```

```bash
python3 -m pytest -q                      # 939 passed at 325eaa3
python3 tools/eval_retrieval.py           # tuned: hit@1 ≥ 0.938 (now 0.958), tier_accuracy 0.981
python3 tools/run_qa40.py                 # must stay 41/41 clean
python3 -c "import sys; sys.path.insert(0,'tools'); sys.path.insert(0,'tests'); \
from eval_retrieval import evaluate; from conftest import make_settings; \
print(evaluate(make_settings(), path='retrieval_heldout.json'))"   # held-out hit@1 ≥ 0.88 (now 0.929)
```

A quick offline conversation, no model, no network:

```python
import sys; sys.path.insert(0,'tests')
from conftest import make_brain, NOW
b = make_brain()
for x in ['नमस्ते','सीता','तीस साल','शाकाहारी','लखनऊ','नहीं']:   # onboarding
    b.chat('d', x, now=NOW)
print(b.chat('d', 'आपका सवाल', now=NOW).text)
```
Run it with `AACHARYA_LLM=none`. `r.trace` shows which agent handled the turn and what retrieval scored.

**After changing `web/index.html`**, extract the page JavaScript and run `node --check` on it, then run
`tests/test_web_mic.py` (needs Playwright).

**After changing the corpus**, always re-run both eval sets. Adding a passage can quietly break another question —
it happened three times today.

### Test files and what they cover

`test_conversation.py` (whole dialogues) · `test_knowledge.py` · `test_retrieval.py` · `test_safety.py` ·
`test_nlu.py` · `test_flows.py` · `test_prakriti.py` · `test_kosha.py` · `test_roga.py` (~70, the disease layer) ·
`test_review_dec10.py` (the reviewer's faults) · `test_typed_words.py` · `test_web_mic.py` (Playwright) ·
`test_qa40.py` · `test_data_lint.py` · `test_firmware_contract.py` · `test_bridge.py` ·
`test_directive_regression.py` · `test_doctor_features.py` · `test_voice_history_gemini.py` · and others.

---

# PART J — Regression risks I introduced today

Tested by the suite, **not** by real people. Look here first if something behaves oddly:

1. **`KnowledgeAgent._understood`** — the new rule that a rewritten follow-up must keep one of the person's own words.
   A legitimate rewrite of a very short follow-up could be rejected. Log line: `understand_rejected / lost_the_question`.
2. **`Passage.requires`** — a passage is hidden unless a listed word appears in the question. Only
   `ahara-student-study` uses it today.
3. **`_no_echo()`** in `brain/agents/base.py` — removes a repeated sentence over 25 characters. A legitimate repeat
   would be swallowed.
4. **The six new emergency categories** — checked against a handful of false-alarm sentences only.
5. **`brain/dravya.py`** — guarded words include `सिंदूर`, `भस्म`, `sulphur`, `mercury`, `कपूर`. A sentence about
   vermilion in another sense, or about the planet Mercury, would be caught by the safety answer.
6. **The `0.15 × coverage` ranking term** — both eval sets held, but it shifts every ranking slightly.

**Please run 30–40 fresh real-life questions** that are in none of the eval files, and read the answers yourself.

---

# PART K — Tried and rejected. Do not redo these.

- **`unknown_subject` tiering** (refuse when a question word is absent from the corpus): dropped tier accuracy from
  0.981 to 0.870, because ordinary words like "फायदे" are simply not in a 150-passage corpus. The function remains in
  `retrieval.py` for logging only. Do not wire it back into tiering.
- **Steam and balm for breathlessness** — refused on medical grounds; see Part D.11.
- **Sending zip files to his Codespace** — failed repeatedly. Push to GitHub instead.
- **Dense embeddings** — the code path exists (`AACHARYA_DENSE_MODEL`) but Hugging Face is unreachable from the
  sandbox, so it is off. A comparison harness (`tools/eval_dense.py`) was offered and never built.

---

# PART L — What to say honestly to judges

- Every passage is `verified: false` until a vaidya signs it off. A BAMS vaidya is testing and has filed thirteen
  reports; eleven are fixed.
- The Charaka translation is a public dataset with **no licence**, not matched against a printed edition.
- The Gyan-Kosh is AI-assisted and not yet vaidya-verified; it says so itself.
- The bot does not diagnose, gives no doses, and refuses to invent a verse.
- The "Hey Aacharya" wake word is **not built** — the keychain uses touch-to-talk.
- The keychain firmware compiles but has not been run on the board with the bridge (unless that has changed since
  10 December — check).
- Emergency numbers should be re-checked against an official source before release.

Other documents worth reading, in the repo: `docs/ARCHITECTURE.md` (grounding and safety, with the test for each
claim), `docs/REPORT.md` (the Phase 2 submission), `docs/FEATURES.md` (the doctors' 15 features and their honest
status), `docs/CHARAKA_LAYER.md`, `docs/QA40_REVIEW.md`, `docs/REAL_LIFE_EVAL.md`, `docs/STRESS_TEST.md`.
