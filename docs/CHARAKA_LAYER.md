# The disease layer — what the Charaka Samhita dataset was worth, and what was done with it

## The question that was asked

`github.com/gita/Datasets` holds a scraped Charaka Samhita. Was it worth keeping, given that reading the whole
repository would take days, and would making Aacharya disease-specific actually help a patient understand?

## What is in the dataset

142 JSON files, one per chapter, across all eight sthanas. **8,215 verses**, 3.0 MB. Every file is a flat list of
`{"verse_id", "text"}` in English.

| Section | Chapters | Verses |
|---|---|---|
| Sutrasthana | 43 | 1,972 |
| Nidanasthana | 8 | 295 |
| Vimanasthana | 8 | 597 |
| Sharirasthana | 8 | 504 |
| Indriyasthana | 12 | 343 |
| **Cikitsasthana** | **36** | **3,629** |
| Kalpasthana | 15 | 302 |
| Siddhisthana | 12 | 573 |

Cikitsasthana is the interesting part, because its chapters are named for diseases: jvara (284 verses), raktapitta,
gulma, prameha, kushtha, rajayakshma, unmada, apasmara, shvayathu, udara, arsha, grahani, pandu, hikka-shvasa, kasa,
atisara, chardi, visarpa, trishna, visha, madatyaya, vrana, trimarma, urustambha, vatavyadhi, vatashonita,
yonivyapad. That is exactly the shape a disease-specific assistant needs, and nothing in Aacharya had it.

## The two reasons it could not simply be indexed

**1. The licence.** The repository carries no LICENSE file anywhere. Its README states the text was scraped from
wisdomlib.org, where the translation is the Shree Gulabkunverba Ayurvedic Society edition (Jamnagar, 1949). That
edition is old enough to be widely treated as out of copyright in India, and an archive.org scan of it is marked
"Copyright Permitted" — but the dataset grants nothing in writing. This is the opposite of the Siddhanta Kosha, which
arrived as clean CC BY 4.0.

**2. A third of it is prescriptions.** 1,165 of the 3,629 therapeutics verses (32%) name a preparation, a classical
measure or an amount — pala, tola, decoctions cooked down to a quarter, "should be administered". Aacharya refuses
doses by design, so a third of the most relevant section is unusable on purpose.

## What was done instead

The dataset is used as **a source to read, not a text to ship**. Five diseases were chosen, read chapter by chapter,
and written up here in Hindi, in Charaka's own order, with each field recording the verses it was written from.

Five, and these five, because the keychain can only genuinely help with an illness someone lives with for years:

| Disease | Chapter | Why a device helps |
|---|---|---|
| प्रमेह (sugar) | Cikitsasthana 6, Nidanasthana 4 | walking time, meal time, no daytime sleep |
| तमक श्वास (asthma) | Cikitsasthana 17 | Charaka ties attacks to cloud, damp, cold and an easterly wind — a device can warn by the day's weather |
| वातव्याधि / सन्धिगत वात (joints) | Cikitsasthana 28 | oil-massage and heat reminders, getting up from one posture |
| ग्रहणी दोष (digestion) | Cikitsasthana 15 | a fixed meal hour and the gap between meals |
| अनिद्रा (sleep) | Sutrasthana 21 | the last item on Charaka's own list for restoring sleep is "the approach of the usual hour" |

Each disease carries seven fields — निदान, पूर्वरूप, रूप, चिकित्सा सूत्र, पथ्य, अपथ्य, कब डॉक्टर — plus one `why`
line. Only the six cited chapters (618 verses) are kept in the repository, in
`brain/data/roga/source/`, with provenance in `SOURCE.md`: the 1949 translation, the scrape, the missing licence, and
the fact that nobody here has checked a verse against print. Aacharya says all of that whenever it answers from here.

## The wow factor, concretely

It is not the chapter count. It is that the patient is told **why**:

> *"चरक ने प्रमेह का पहला कारण ही बैठे रहना और दिन में सोना बताया है, दवा का अभाव नहीं। इसीलिए सलाह चलने, जागते रहने और
> आहार की दी जाती है — वह कारण पर हाथ रखती है।"*

> *"चरक ने तमक श्वास के दौरे को मौसम से जोड़ा है — बादल, नमी, ठंड और पूर्वी हवा। इसीलिए सलाह केवल दवा की नहीं, मौसम
> देखकर बचाव की भी दी जाती है।"*

A person who has had asthma for fifteen years has been told to avoid cold air many times. Being told that a text from
two thousand years ago named cloud, damp and an easterly wind as what brings the attack is a different experience —
and it is checkable, because the chapter is named.

## How it sits with the other two sources

Three sources, asked in this order:

1. **Aacharya's own corpus** (136 passages) — written for a person describing a complaint. Answers first.
2. **The disease layer** (this document) — takes over only when somebody calls an illness by its name *and* the
   illness is the subject of a short question. This is the one place where another source outranks the corpus,
   because for "ग्रहणी दोष क्या है" the corpus returns a definition while Charaka has a chapter.
3. **Siddhanta Kosha** (162 principles, CC BY 4.0) — the scholarly concepts, asked when neither of the above has it.

Underneath a strong corpus answer, the disease layer adds only its one `why` sentence.

## What it never does

* No dose, no formulation, no quantity, no cure claim. A dose question that names one of the five illnesses is still
  refused — the layer outranks the corpus, never a refusal.
* It never fires inside a running symptom check or prakriti test, and never ahead of an emergency decision.
* A vegetarian is never read a verse naming meat juices; the verse is dropped whole rather than cut.
* A long, multi-part question that merely mentions sleep or digestion is left to the corpus. This came straight out
  of the 40-question review, where such a question was briefly answered with a chapter on sleep.

## Numbers after the change

* 827 tests pass (759 before, 70 new in `tests/test_roga.py`).
* Retrieval eval unchanged: Hit@1 0.938, Hit@3 1.000, tier accuracy 0.981 over 54 rows.
* The 40-question review harness: 41 of 41 clean.
* One pre-existing gap closed on the way: "<name> की कितनी मात्रा लूँ" was not recognised as a dose question. It is
  now, and food-amount questions ("कितना पानी पिएँ", "रोज़ कितनी नींद लें") are still answered normally.

## Verdict, plainly

The dataset was worth reading and is not worth shipping whole. The 142 chapters do not need to be read; the six that
Aacharya cites do, and they have been. Whether the 1949 translation may be redistributed is genuinely uncertain, so
it is confined to one labelled folder and never spoken to a person. Before the finale a vaidya should check the five
disease files — the chapter and verse references are written against each field precisely so that checking is quick.

## Growing it

A sixth disease is a data file and nothing else: read the chapter, write the seven fields in Hindi with their verse
references, add the chapter to `brain/data/roga/source/`, and name it in the file's `chapters`. `tests/test_roga.py`
checks every disease it finds, so a new file is covered the moment it is added. Jvara (Cikitsasthana 3, 284 verses),
arsha (14), kasa (18) and atisara (19) are the obvious next ones.
