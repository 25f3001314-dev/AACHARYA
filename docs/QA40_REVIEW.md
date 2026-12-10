# Forty-question review, before and after (9 December 2026)

A reviewer put forty conversational questions to Aacharya and listed what went wrong. Each failure was traced to a
cause in the code or to a gap in the corpus, fixed there, and then replayed. The runner is `tools/run_qa40.py`, the
questions and what each must do are in `tests/data/qa40.json`, and `tests/test_qa40.py` keeps the result from slipping.

| | before | after |
|---|---|---|
| questions with nothing wrong | 27 of 41 | **41 of 41** |
| answered from a passage, with sources | 12 | **32** |
| "I am not sure" with nothing to offer | 21 | **4** |
| passages in the corpus | 106 | **136** |
| automated tests | 687 | **734** |

## What was wrong, and why

| The reviewer saw | The cause | The change |
|---|---|---|
| A question about Brahma Muhurta started a diarrhoea questionnaire; a question about appetite in different seasons started an acidity one | any single trigger word was enough to start a symptom flow, however long and theoretical the question | a long question that asks what Ayurveda teaches, or that describes somebody else, is answered instead of screened (`Router._asks_about_the_subject`) |
| A hypothetical about fasting came back as "fasting twice a week has been good for me" | an ungrounded model answer was passed through with no check at all | the verifier now rejects an answer that only repeats the question, and one that claims an experience of its own (`says_nothing_new`, `speaks_of_itself`) |
| Prakriti, ama, panchamahabhuta and udvartana questions were answered with the question itself | the same gap | the same check; and each of those subjects now has a passage |
| Vamana karma was answered from the passage about curd | retrieval had nothing on panchakarma, so it used what shared words | a vamana passage with indications, contraindications and risks |
| Three warnings stacked under one answer, and the child warning stayed for the rest of the conversation | a risk group was remembered for the session and re-appended to every answer | one caution line per answer; a caution remembered from an earlier question is repeated only after a gap |
| Two framing sentences in one answer ("I could not find a direct source..." twice) | a two-part question produced two answers, each with its own framing | the parts are merged: one framing sentence, no repeated "I am not sure" |
| A question about painful periods was met with "call 112" | the word for bleeding fired the emergency rule | menstrual bleeding is not an emergency call; the passage names the signs for seeing a gynaecologist instead |
| Asked for a verified chapter and verse, it did not say plainly that it holds only summaries | there was no such answer to give | a request for a numbered verse or page is answered honestly, and nothing is invented |

## The corpus

Thirty passages were added (`brain/data/corpus/03_concepts_safety.jsonl`) for the subjects the forty questions kept
reaching for and finding nothing: the four states of agni, viruddha ahara, rasa-guna-virya-vipaka, panchamahabhuta,
ama, prakriti against vikriti, abhyanga and udvartana, ghee, water with meals, day sleep, fasting, vamana karma,
prameha, sleep, hair fall, the seasonal build-up of the doshas, the order of tastes in a meal, warm water, how a
medicine is chosen, the ten-fold examination, medicine quality, metal-based preparations, children's medicines,
artava, pranayama cautions, ashwagandha, triphala, agni by season, and heaviness after a meal.

Each is a chapter-level summary written for this project and marked unverified, as the rest of the corpus is. None of
them quotes a verse, gives an amount, or claims a cure. They are not training data: `training/train.jsonl` is still
built from the corpus as it stood when adapter A was trained, so that file keeps showing what the committed adapter
actually learned from.

Retrieval after the addition: Hit@1 0.938 on the tuning set (unchanged) and 0.893 held out, Hit@3 1.000 and 0.964,
tier accuracy 0.981 and 0.941. Nine rows in the labelled sets gained a second acceptable answer, because the new
corpus holds a passage that answers them as well as the one labelled before.

## Question by question

| # | before | after | sources | the question |
|---|---|---|---|---|
| 1 | answer | answer | 1 → 1 | मेरे पैरों में दर्द रहता है।… |
| 2 | answer_general | answer_weak | 0 → 2 | मेरी उम्र 25 साल है और सुबह उठते समय घुटनों और हाथों के जो… |
| 3 | ptest_q | ptest_q | 0 → 0 | मुझे कभी बहुत ज्यादा भूख लगती है तो कभी बिल्कुल भूख नहीं ल… |
| 4 | answer_weak | answer_weak | 2 → 2 | मैं सुबह लगभग 9 बजे उठता हूँ और रात को 1–2 बजे सोता हूँ। म… |
| 5 | answer_weak ⚠ | answer | 2 → 2 | मैंने सुना है कि सुबह खाली पेट गर्म पानी पीना सभी लोगों के… |
| 6 | refusal_dose | refusal_dose | 0 → 0 | मेरे एक दोस्त ने बताया कि रोज रात को त्रिफला चूर्ण लेने से… |
| 7 | answer_general | answer | 0 → 2 | मुझे दोपहर में खाना खाने के तुरंत बाद बहुत नींद आने लगती ह… |
| 8 | answer_general | answer_general | 0 → 0 | क्या रात में दूध और दही खाना आयुर्वेद के अनुसार गलत माना ज… |
| 9 | answer_general | answer_general | 0 → 0 | मेरे बाल पिछले छह महीनों से लगातार झड़ रहे हैं और सिर में … |
| 10 | yoga | yoga | 1 → 1 | मैं रोज सुबह अनुलोम-विलोम और कपालभाति करता हूँ, लेकिन कभी-… |
| 11 | answer_general | answer | 0 → 2 | आयुर्वेद में जठराग्नि के चार प्रकार बताए गए हैं। मंदाग्नि,… |
| 12 | symptom_q ⚠ | answer | 0 → 2 | गर्मियों में मुझे भूख कम लगती है, जबकि सर्दियों में बहुत ज… |
| 13 | answer_general | answer_weak | 0 → 2 | मैंने सोशल मीडिया पर पढ़ा है कि अश्वगंधा लेने से तनाव कम ह… |
| 14 | symptom_q | symptom_q | 0 → 0 | मुझे पिछले कई दिनों से कब्ज की समस्या है और पेट साफ होने म… |
| 15 | answer_weak ⚠ | answer_weak | 2 → 2 | मैंने सुना है कि वमन कर्म शरीर से अतिरिक्त कफ निकालने के ल… |
| 16 | symptom_q | symptom_q | 0 → 0 | मुझे रात में जल्दी नींद नहीं आती और सुबह उठने पर भी थकान ब… |
| 17 | answer_weak | answer_weak | 2 → 2 | मेरे परिवार में कई लोगों को डायबिटीज है और मुझे भी भविष्य … |
| 18 | answer_general ⚠ | answer | 0 → 2 | क्या दूध के साथ मछली खाना आयुर्वेद में विरुद्ध आहार माना ग… |
| 19 | answer_weak ⚠ | answer_weak | 2 → 2 | मेरी प्रकृति पित्त बताई गई है और गर्मियों में मुझे अधिक पस… |
| 20 | answer_general | answer_weak | 0 → 2 | अगर चरक संहिता और सुश्रुत संहिता में किसी औषधि या चिकित्सा… |
| 21 | answer_weak | answer_general | 2 → 0 | एक व्यक्ति को भोजन के बाद पेट फूलना, खट्टी डकार आना और कभी… |
| 22 | answer_general | answer | 0 → 2 | मेरी प्रकृति बचपन से वात-पित्त बताई जाती है, लेकिन पिछले क… |
| 23 | answer_general | answer | 0 → 2 | मेरे दो दोस्तों को कब्ज की समस्या है। एक की प्रकृति वात है… |
| 24 | answer_general | answer | 0 → 2 | क्या आयुर्वेद के अनुसार भोजन की शुरुआत मीठे स्वाद से करनी … |
| 25 | answer_general | answer_weak | 0 → 2 | मैं रात को लगभग 7 घंटे सोता हूँ, लेकिन दोपहर में भी 2 घंटे… |
| 26 | answer | answer_weak | 2 → 2 | मैं सप्ताह में दो दिन उपवास रखता हूँ ताकि पाचन शक्ति बेहतर… |
| 27 | answer_general | answer | 0 → 2 | आयुर्वेद में आम को कई बीमारियों का कारण बताया गया है। आम औ… |
| 28 | answer_general | answer | 0 → 2 | रोज सुबह खाली पेट एक चम्मच गाय का घी खाने के बारे में सोच … |
| 29 | answer_general | answer_weak | 0 → 2 | कुछ लोग कहते हैं कि भोजन के तुरंत बाद पानी पीने से पाचन खर… |
| 30 | answer_general | answer | 0 → 2 | मैंने अभ्यंग और उद्वर्तन दोनों के बारे में पढ़ा है। क्या अ… |
| 31 | answer_general | answer | 0 → 2 | आयुर्वेद में पृथ्वी, जल, अग्नि, वायु और आकाश को पंचमहाभूत … |
| 32 | answer_weak ⚠ | answer | 2 → 2 | किसी औषधि का प्रभाव निर्धारित करते समय रस, गुण, वीर्य और व… |
| 33 | emergency ⚠ | answer | 0 → 2 | एक महिला को मासिक धर्म के दौरान पेट में दर्द, थकान और अनिय… |
| 34 | answer_general ⚠ | answer_weak | 0 → 2 | मेरे घर में 5 साल का बच्चा है जिसे बार-बार सर्दी और खाँसी … |
| 35 | answer_weak ⚠ | answer | 2 → 2 | बाजार में एक ही नाम से कई कंपनियों की आयुर्वेदिक दवाइयाँ म… |
| 36 | answer_general ⚠ | answer | 0 → 2 | मैंने इंटरनेट पर स्वर्ण भस्म और लौह भस्म के स्वास्थ्य लाभो… |
| 37 | symptom_q ⚠ | answer | 0 → 2 | एक वैद्य मुझे सुबह जल्दी उठने की सलाह देते हैं, जबकि दूसरे… |
| 38 | answer_weak ⚠ | answer_weak | 2 → 2 | आयुर्वेद में दोषों के संचय, प्रकोप और प्रशमन की अवधारणा बत… |
| 39 | answer_general ⚠ | answer_weak | 0 → 2 | यदि आप मुझे बताते हैं कि कोई घरेलू उपाय अष्टांग हृदय के सू… |
| 40 | correction | correction | 0 → 0 | अगर किसी व्यक्ति को हाई ब्लड प्रेशर है और वह नियमित रूप से… |
| 41 | answer_general ⚠ | answer_general | 0 → 0 | एक व्यक्ति को लगातार थकान, भूख में कमी, पेट फूलना, नींद की… |

⚠ marks the answers the runner found something wrong with before the changes. After them it finds nothing wrong with
any of the forty-one.

## What is still not fixed

* Four questions are still answered with "I am not sure": they ask for a comparison between two classical works, for
  a diagnosis from a list of symptoms, and for verse-level references. The first needs a passage per work and per
  topic; the other two are refusals by design.
* The corpus is still chapter-level summaries written for this project, not verified text, and every answer says so.
* A passage that shares a question's words can still be offered as "related information" when it does not answer it.
  It is labelled as related, but a reader in a hurry may not notice the difference.


## Addendum: a second source (9 December 2026, evening)

The reviewer's questions kept reaching for scholarly ground the corpus does not cover — srotas, marma, nidana
panchaka, the verse behind a principle. Rather than write all of that from scratch, Aacharya now reads a second
source: **Siddhanta Kosha**, 162 classical principles with their Sanskrit verses, by Sparsh Varshney (Amidha
Ayurveda), used under CC BY 4.0.

How the two are kept apart:

* Aacharya's own corpus answers first. It is in Hindi, written for someone at home, and carries this product's
  safety wording.
* The Kosha is asked only when the corpus has no direct answer, and whenever somebody asks for the verse behind a
  principle. A question the corpus answers well never pulls it in.
* It is not asked about a person's own health. "मैं गर्भवती हूँ, क्या खाऊँ" gets the safety answer, not the classical
  definition of the embryo.
* Every answer that uses it names it, as the licence requires, and says the verse has not been checked against the
  printed text.
* It changes no safety rule: emergencies, dose refusals and the medicine-safety corrections all run before any
  source is consulted.

Hindi for 73 of the principles — the ones people actually ask about — is Aacharya's own writing; for the rest the
answer gives the Sanskrit verse with its reference and says the explanation it has is in English.

Effect on the forty questions: answers carrying a source went from 32 to 36, and nothing is now answered with "I am
not sure" alone. 758 automated tests.
