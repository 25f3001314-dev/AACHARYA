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
