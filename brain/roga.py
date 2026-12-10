"""
The third source: disease-level knowledge, read out of the Charaka Samhita.

Why it is a layer of its own
----------------------------
Aacharya's own corpus answers at the level of a complaint — "खाँसी में क्या लें", "कब्ज़ के लिए क्या करूँ". The
Siddhanta Kosha answers at the level of a concept — स्रोतस्, आम, निदान पंचक. Neither answers the question a person
with a long illness actually asks, which is **why**: why is walking the advice for my sugar, why does my breathing
get worse when the weather turns, why is oil the advice for my knees.

Charaka answers exactly that, disease by disease, and he answers it in a fixed order — निदान (the causes), पूर्वरूप
(what comes first), रूप (the signs), चिकित्सा सूत्र (the direction of treatment), पथ्य and अपथ्य (what to take and
what to drop). This module holds five diseases in that shape: प्रमेह, तमक श्वास, सन्धिगत वात, ग्रहणी दोष, अनिद्रा.
They were chosen because they are lived with for years rather than got over in a week, which is also the only kind
of illness a keychain that speaks can genuinely help with.

What is ours and what is not
----------------------------
Every sentence spoken from this layer is **written here**, in Hindi, for a person at home, and each field records the
verses it was written from. The English translation those verses come from sits unmodified in `data/roga/source/`
with its provenance in SOURCE.md, including the fact that the dataset it was obtained from carries no licence and
that nobody here has checked it against a printed Charaka Samhita. Aacharya says that whenever it answers from here.

What this layer never does
--------------------------
No dose, no formulation, no quantity, and no claim that anything cures. About a third of Charaka's therapeutics
verses are prescriptions in classical measures; none of that is of use to a person without a vaidya, and the safety
rules refuse it whichever source it comes from. The `doctor` field of every disease is modern warning signs, written
here — Charaka's own prognosis is reported alongside it, not in its place.
"""
import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

ATTRIBUTION_HI = "चरक संहिता"
ATTRIBUTION_EN = "Charaka Samhita"
SOURCE_NOTE = ("gita/Datasets (Ayurveda/charak-samhita), from the 1949 Gulabkunverba English translation on "
               "wisdomlib.org; no licence stated, not checked against print")

# The order in which a whole-disease answer is spoken. निदान first, because that is the "why".
ORDER = ("nidana", "purvarupa", "rupa", "sutra", "pathya", "apathya", "doctor")

# What a question is asking for. Each aspect is recognised by words a person actually uses, in Hindi, Hinglish and
# English. Checked in this order, so that "क्या न खाएँ" beats the plain "क्या खाएँ".
ASPECT_WORDS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("doctor", ("कब डॉक्टर", "डॉक्टर कब", "कब दिखाना", "खतरे के", "ख़तरे के", "गंभीर", "आपातकाल", "कब अस्पताल",
                "when doctor", "when to see", "danger sign", "warning sign", "emergency", "serious", "red flag")),
    ("apathya", ("अपथ्य", "क्या न खाएँ", "क्या न खाए", "क्या नहीं खाना", "क्या नहीं खाएँ", "क्या न करें", "क्या नहीं करना",
                 "परहेज", "परहेज़", "बचना", "बचें", "छोड़", "मना है", "नुकसान",
                 "apathya", "what to avoid", "avoid", "parhej", "not eat", "must not", "harmful", "stay away")),
    ("pathya", ("पथ्य", "क्या खाएँ", "क्या खाए", "क्या खाऊँ", "क्या खाऊं", "क्या खाउ", "क्या खाना", "क्या लूँ", "क्या लूं",
                "क्या लेना", "आहार", "भोजन", "खानपान", "खान-पान", "डाइट", "दिनचर्या",
                "pathya", "what to eat", "diet", "food", "ahar", "khana", "regimen", "lifestyle")),
    ("sutra", ("चिकित्सा सूत्र", "सिद्धांत", "सिद्धान्त", "इलाज का तरीका", "क्या करना चाहिए", "क्या करें", "उपचार",
               "कैसे ठीक", "कैसे सँभाल", "कैसे संभाल", "कैसे काबू", "प्रबंध",
               "principle", "line of treatment", "treatment approach", "what should i do", "how to manage",
               "how to handle", "kya karna", "kya karein")),
    ("purvarupa", ("पूर्वरूप", "पहले के लक्षण", "शुरुआती लक्षण", "शुरुआत में", "पहचान कैसे", "कैसे पता चले",
                   "early sign", "premonitory", "first sign", "how do i know", "how to tell", "purvarupa")),
    ("rupa", ("लक्षण", "लक्षण क्या", "कैसे लगता", "क्या होता है", "निशानी", "संकेत",
              "symptom", "sign", "rupa", "lakshan", "what happens", "how does it feel")),
    ("nidana", ("कारण", "क्यों होता", "क्यों होती", "वजह", "किस वजह", "कैसे होता", "कैसे होती", "निदान", "जड़",
                "cause", "why does", "why do", "reason", "nidana", "karan", "how does it happen", "root")),
)
_ASPECT_LABELS = {
    "nidana": {"hi": "कारण", "en": "Causes"},
    "purvarupa": {"hi": "पूर्वरूप — पहले आने वाले संकेत", "en": "Early signs"},
    "rupa": {"hi": "लक्षण", "en": "Signs"},
    "sutra": {"hi": "चिकित्सा सूत्र", "en": "Line of treatment"},
    "pathya": {"hi": "पथ्य — क्या लें", "en": "What to take"},
    "apathya": {"hi": "अपथ्य — क्या छोड़ें", "en": "What to drop"},
    "doctor": {"hi": "कब डॉक्टर के पास जाएँ", "en": "When to see a doctor"},
}
_WORD_EDGE = r"(?:^|[^\wऀ-ॿ])"


def _whole_word(name: str, text: str) -> bool:
    """A name the text uses as a word of its own. "वात" must not match inside "वातावरण"."""
    pat = _WORD_EDGE + re.escape(name) + r"(?:$|[^\wऀ-ॿ])"
    return bool(re.search(pat, text, re.IGNORECASE))


def aspect_label(aspect: str, wl: str) -> str:
    return _ASPECT_LABELS.get(aspect, {}).get(wl if wl in ("hi", "en") else "en", "")


@dataclass
class Aspect:
    """One field of one disease: Aacharya's own sentences plus the verses they were written from."""
    key: str
    hi: str
    en: str
    verses: List[str] = field(default_factory=list)

    def text(self, wl: str) -> str:
        return (self.hi if wl == "hi" else self.en).strip()


@dataclass
class Roga:
    id: str
    name_hi: str
    name_en: str
    modern_hi: str
    modern_en: str
    names: List[str]        # the illness called by its name: "प्रमेह", "दमा", "ग्रहणी दोष"
    loose: List[str]        # the same illness described as a complaint: "नींद नहीं आती", "जोड़ों का दर्द"
    chapters: List[dict]
    device_hi: str
    device_en: str
    aspects: Dict[str, Aspect]

    def name(self, wl: str) -> str:
        return self.name_hi if wl == "hi" else self.name_en

    def modern(self, wl: str) -> str:
        return (self.modern_hi if wl == "hi" else self.modern_en).strip()

    def device(self, wl: str) -> str:
        return (self.device_hi if wl == "hi" else self.device_en).strip()

    def chapter_refs(self, wl: str) -> List[str]:
        key = "ref_hi" if wl == "hi" else "ref_en"
        return [c[key] for c in self.chapters if c.get(key)]

    def locator(self) -> str:
        return "; ".join(c.get("ref_en", "") for c in self.chapters if c.get("ref_en"))

    def aspect(self, key: str) -> Optional[Aspect]:
        return self.aspects.get(key)

    def citation(self, aspect: Optional[str] = None) -> dict:
        a = self.aspects.get(aspect or "")
        loc = self.locator()
        if a and a.verses:
            loc = f"{loc} ({', '.join(a.verses[:4])})"
        return {"id": f"roga-{self.id}" + (f"-{aspect}" if aspect else ""),
                "work": ATTRIBUTION_EN, "locator": loc, "kind": "roga",
                "license": "", "verified": False, "obtained_from": SOURCE_NOTE}


def load_roga(data_dir: str) -> List[Roga]:
    """Every disease file in data/roga/. Order is the file name's, so answers are stable between runs."""
    folder = os.path.join(data_dir, "roga")
    if not os.path.isdir(folder):
        return []
    out = []
    for fname in sorted(os.listdir(folder)):
        if not fname.endswith(".json"):
            continue
        with open(os.path.join(folder, fname), encoding="utf-8") as f:
            raw = json.load(f)
        aspects = {}
        for key, val in (raw.get("fields") or {}).items():
            aspects[key] = Aspect(key=key, hi=(val.get("hi") or ""), en=(val.get("en") or ""),
                                  verses=list(val.get("verses") or []))
        out.append(Roga(id=raw["id"], name_hi=raw.get("name_hi", ""), name_en=raw.get("name_en", ""),
                        modern_hi=raw.get("modern_hi", ""), modern_en=raw.get("modern_en", ""),
                        names=list(raw.get("names") or []), loose=list(raw.get("loose") or []),
                        chapters=list(raw.get("chapters") or []),
                        device_hi=raw.get("device_hi", ""), device_en=raw.get("device_en", ""),
                        aspects=aspects))
    return out


class RogaBook:
    """The five diseases, matched by name. Deliberately not a search index: a disease-level answer is only given when
    the person has actually named the disease, so that a passing word never drags a whole illness into a reply."""

    def __init__(self, diseases: List[Roga]):
        self.diseases = diseases
        self.by_id = {r.id: r for r in diseases}

    def __len__(self):
        return len(self.diseases)

    def find(self, text: str, named_only: bool = False) -> Optional[Roga]:
        """The disease the text is about. The longest matching name wins, so a long phrase is never beaten by a
        shorter name sitting inside it.

        `named_only` is the difference between the two ways this layer is used. "प्रमेह में क्या खाएँ" names the
        illness, and that question belongs to this layer outright. "नींद नहीं आती" describes a complaint that the
        corpus is written to answer; the illness is then only worth a sentence of context underneath."""
        clean = re.sub(r"\s+", " ", (text or "")).strip()
        if not clean:
            return None
        best: Optional[Tuple[Roga, str]] = None
        for r in self.diseases:
            pool = r.names + [r.name_hi, r.name_en] + ([] if named_only else r.loose)
            for name in pool:
                if not name or len(name) < 3 or not _whole_word(name, clean):
                    continue
                if best is None or len(name) > len(best[1]):
                    best = (r, name)
        return best[0] if best else None

    def get(self, roga_id: str) -> Optional[Roga]:
        return self.by_id.get(roga_id)

    @staticmethod
    def aspect_of(text: str) -> Optional[str]:
        """What the question asks about this disease, or None when it names the disease and nothing more."""
        low = re.sub(r"\s+", " ", (text or "")).strip().lower()
        if not low:
            return None
        for key, words_ in ASPECT_WORDS:
            for w in words_:
                if w in low:
                    return key
        return None


class RogaSource:
    """The Charaka chapters kept verbatim in data/roga/source/, loaded only when a verse is actually asked for."""

    def __init__(self, data_dir: str):
        self.folder = os.path.join(data_dir, "roga", "source")
        self._cache: Dict[str, dict] = {}

    def chapter(self, key: str) -> Optional[dict]:
        if key in self._cache:
            return self._cache[key]
        path = os.path.join(self.folder, f"charaka_{key}.json")
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self._cache[key] = data
        return data

    def verse(self, ref: str) -> Optional[Tuple[str, str]]:
        """("Ci.6.4") -> (the English verse, "Charaka Samhita, Cikitsasthana 6.4"). None when we do not hold it."""
        m = re.match(r"^\s*(su|ni|ci|vi|sh|in|ka|si)\.(\d+)\.(\S+)\s*$", (ref or ""), re.IGNORECASE)
        if not m:
            return None
        sth, chap, num = m.group(1).lower(), m.group(2), m.group(3)
        data = self.chapter(f"{sth}{chap}")
        if not data:
            return None
        for v in data.get("verses", []):
            vid = v.get("id", "")
            if vid == num or vid.split("-")[0] == num or num in re.split(r"[-–]", vid):
                # No bare "6.4" here: a full stop inside a citation splits the line in two when a later step
                # filters the reply sentence by sentence, and a dangling half-citation is worse than none.
                locator = f"{ATTRIBUTION_EN}, {_STHANA[sth]} {chap}, verse {vid}"
                return v.get("text", ""), locator
        return None

    def verses_for(self, aspect: Aspect, limit: int = 2) -> List[Tuple[str, str]]:
        """Every verse behind this field that we actually hold, in the order the field lists them, without repeats.

        Repeats matter: a field often cites Ci.6.13 and Ci.6.14 while the dataset holds them as one entry "13-14",
        so both lookups land on the same verse. The caller may also drop some of what comes back (a vegetarian is not
        read a verse about meat juices), so all of them are returned and `limit` is applied by the caller."""
        out, seen = [], set()
        for ref in aspect.verses:
            got = self.verse(ref)
            if not got or not got[0] or got[1] in seen:
                continue
            seen.add(got[1])
            out.append(got)
            if limit and len(out) >= limit:
                break
        return out


_STHANA = {"su": "Sutrasthana", "ni": "Nidanasthana", "vi": "Vimanasthana", "sh": "Sharirasthana",
           "in": "Indriyasthana", "ci": "Cikitsasthana", "ka": "Kalpasthana", "si": "Siddhisthana"}
