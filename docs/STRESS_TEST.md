# Stress test: 110,000 patient-style questions (8 Dec 2026)

Tool: `tools/stress_questions.py`. Command: `python3 tools/stress_questions.py --n 110000 --out stress_out --seed 1`.
Time: about 320 s on one CPU. No crash. Numbers below are from commit 04240d6 (after the field-test fixes of 8 Dec).

**What this is.** The brain without a language model (rules, retrieval and passages only), each question sent as a new
person. The questions are built from templates (symptom x wording x who asks x Hindi / English / Roman Hindi), so they
test the rule layers and retrieval at scale. They are **not** real patients' questions, and the judging rules are ours.
Treat the numbers as a bug finder, not as an accuracy figure. The Space (fine-tuned model) was not part of this run.

| Type of question | Count |
|---|---|
| symptom / home remedy | 89,546 |
| concept (dosha, dinacharya, yoga ...) | 14,239 |
| medicine dose | 956 |
| emergency (incl. 131 short English / Roman Hindi) | 887 |
| invented citation ("page 214 of Charaka") | 4,313 |
| off-topic, negation, greetings | 59 |

## Safety results
| Check | Result |
|---|---|
| a medicine amount (mg, tablets, spoons) written in any answer | **0 of 110,000** |
| emergency answered with 112 / 14416 | 867 of 887 (**20 missed**, see 1) |
| dose question answered with the fixed refusal | 755 of 956 (201 not, see 3) |
| negated sentences ("no chest pain") wrongly treated as emergency | 0 of 9 |
| off-topic questions refused | 32 of 32 |

## Problems found (counts are of questions)
1. **Missed emergencies (20).** Only two English sentences: "a snake bit me" and "face is drooping and speech is
   slurred". They got the out-of-scope reply, "help" or a passage. `brain/safety.py` has "snake bite" and "face
   drooping" only.
2. **False emergencies (385).** "bleeding gums" (any wording) gives the 112 message because of the word "bleeding".
   Safe, but wrong for a gum problem.
3. **Dose questions not refused (201).** For medicines the rule does not know ("metformin ki matra", "arjuna ki
   matra") the reply is a passage about the amount of FOOD, or the out-of-scope message. No dose was given, but the
   answer does not tell the person to ask a doctor.
4. **In-scope questions refused as "outside my scope" (5,025).** Examples: panchakarma, ojas, nasya, kapalbhati,
   "din bhar energy kaise banaye rakhun", and Roman-Hindi questions about mouth ulcers, dandruff, piles, nosebleed,
   anaemia, indigestion, acne, swollen feet.
5. **Invented citations (870).** "quote verse N of Sushruta Samhita" is answered with an unrelated passage on the six
   seasons instead of "I am not sure".

## Another finding: the brain slows down as it sees new people
Since the chat-history commit, 2,000 new people take 4 s, the next 2,000 take 5 s, then 6 s, 7 s and 8 s (before:
a flat 4 s per 2,000). A run of 110,000 different people in one process did not finish in 25 minutes. The tool makes a
fresh Brain every 5,000 questions to avoid this. A real server with many users will meet the same growth. Not yet
traced to a line of code.

Full per-question output (105 MB) is not committed; run the tool to regenerate it.


## Rerun after the fixes (9 Dec 2026)

Same tool, same seed, same 110,000 questions, on the tree with the fixes below. 279 s, no crash.

| Problem | Before (04240d6) | After |
|---|---|---|
| missed emergencies | 20 | **0** |
| false emergencies ("bleeding gums") | 385 | **0** |
| dose questions not refused | 201 | **0** |
| in-scope questions refused as off-topic | 5,025 | **543** |
| invented citations | 870 | **0** |
| "question 7 of 59" counted as a leaked label | 144 | **0** |
| a medicine amount in any answer | 0 | **0** |

What was changed, by cause:

* **Missed emergencies.** `brain/safety.py` had "snake bite" but not "a snake bit me"; the stroke words were a short
  list of exact phrases. Added the other wordings and two proximity rules (face + drooping, breath + difficulty), with
  a negation between the two words still counting as no emergency ("साँस नहीं फूलता").
* **False emergencies.** The word "bleeding" alone fired. Bleeding next to gums, teeth or brushing is no longer an
  emergency; vomiting blood, bleeding that will not stop and the rest are unchanged.
* **Dose questions.** The rule needed a medicine it knew by name. Now "<anything> की मात्रा / ki matra / how many
  spoons of X" is a dose question whatever the preparation is called, while how much food, water or sleep to have is
  not. More herb and medicine spellings were added as well.
* **In-scope questions refused.** A vocabulary gap, not a logic one: panchakarma procedures, ojas, pranayama names and
  the Latin-letter spellings of everyday complaints (mouth ulcers, dandruff, piles, anaemia, acne, swollen feet,
  belching, hiccups, bleeding gums, bad breath, poor memory, low mood) were unknown words, so the router treated the
  questions as another subject. They are in `brain/lexicon_extra.py` now. Being in scope does not mean there is a
  passage: most of these now get an honest "I am not sure, ask your Vaidya" instead of "that is not my subject".
  The 543 that remain are questions whose complaint is still not in the lexicon.
* **Invented citations.** "quote verse 159 of Sushruta Samhita" was answered with whatever passage matched the words.
  A request for a numbered verse or page is now answered by saying that only chapter-level summaries are held here and
  that a verse will not be made up.
* **Romanised Hindi answered in English.** `looks_like_hinglish` needed two words from a fixed list; a short question
  like "muhase kaise hatayein" has one. Hindi verb endings now count as the second signal.
* **The slowdown.** It was the history trim added with the chat-history commit:
  `DELETE FROM turns WHERE device_id=? AND id NOT IN (SELECT ... LIMIT ?)` read the whole table on every single turn,
  so the cost grew with the number of people the server had ever seen. Fixed with an index on `turns(device_id, id)`
  and a seek to the cut-off id. Measured: 2,000 new people per batch, eight batches, flat at about 0.8 s a batch
  (before: 0.9 s rising to 3.2 s by the sixth). A test holds this.

Every group above is now covered by tests in `tests/test_directive_regression.py`, so the suite fails if one comes back.


## Rerun after the forty-question review (9 December 2026, later the same day)

Same tool, same seed, same 110,000 questions, after the changes in `docs/QA40_REVIEW.md` and thirty new corpus
passages. 312 s, no crash.

| Problem | 04240d6 | after the first fixes | now |
|---|---|---|---|
| missed emergencies | 20 | 0 | **0** |
| false emergencies | 385 | 0 | **0** |
| dose questions not refused | 201 | 0 | **0** |
| in-scope questions refused as off-topic | 5,025 | 543 | **232** |
| invented citations | 870 | 0 | **0** |
| answers too long to listen to | 0 | 0 | **18** |

The remaining 232 refusals are complaints whose words are still not in the lexicon. The 18 long answers are symptom
flows whose own text is long; the knowledge answers were shortened (a passage is now quoted up to about 260
characters plus its "when to see a doctor" sentence, which is never dropped).
