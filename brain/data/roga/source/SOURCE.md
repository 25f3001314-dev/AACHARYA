# Where the Charaka chapters in this folder came from

Six chapters of the **Charaka Samhita**, in English, kept here verbatim so that every disease-level
claim Aacharya makes can be traced back to the verse it rests on.

| File | Section | Chapter | Subject | Verses |
|---|---|---|---|---|
| `charaka_su21.json` | Sutrasthana | 21 | Ashtauninditiya — sleep, day sleep, obesity, emaciation | 47 |
| `charaka_ni4.json` | Nidanasthana | 4 | Prameha nidana — pathology of urinary disorders | 64 |
| `charaka_ci6.json` | Cikitsasthana | 6 | Prameha cikitsa | 51 |
| `charaka_ci15.json` | Cikitsasthana | 15 | Grahanidosha cikitsa — digestion and assimilation | 161 |
| `charaka_ci17.json` | Cikitsasthana | 17 | Hikka-Shvasa cikitsa — hiccup and dyspnea (includes tamaka shvasa) | 101 |
| `charaka_ci28.json` | Cikitsasthana | 28 | Vatavyadhi cikitsa — vata disorders, including joints | 194 |

618 verses in all. The full work runs to 8,215 verses across 142 chapters; only the six chapters
Aacharya actually cites are kept, so that nothing sits in this repository unused.

## Chain of custody, stated plainly

* **Translation:** the English is the Shree Gulabkunverba Ayurvedic Society edition
  (Jamnagar, 1949), the one hosted on wisdomlib.org.
* **How it reached us:** by way of the GitHub dataset `gita/Datasets`
  (`Ayurveda/charak-samhita`), whose README states the text was scraped from wisdomlib with
  BeautifulSoup.
* **Licence:** **that repository carries no licence file.** The 1949 Jamnagar edition is old enough
  that it is widely treated as out of copyright in India, and a scan of it on archive.org is marked
  "Copyright Permitted" — but nobody here is a lawyer, and the dataset itself grants no permission in
  writing. The text is therefore kept in this one folder, clearly labelled, and never presented as
  Aacharya's own.
* **Not checked against print:** no one here has compared these verses with a printed Charaka
  Samhita. Every answer drawn from them says so.

## What Aacharya actually speaks

Aacharya does **not** read this translation out to a person. The five disease files one level up
(`brain/data/roga/*.json`) are written here, in Hindi, for somebody at home, and each field names
the verses it was written from — so the person hears Aacharya's own words and can still be told
which chapter and verse they rest on.

Nothing from these chapters is used for a dose, a formulation, or a quantity. Roughly a third of the
therapeutics verses are prescriptions in classical measures (pala, tola, decoctions cooked to a
quarter); those are of no use to a person at home without a vaidya, and Aacharya's safety rules
refuse them regardless of which source they come from.
