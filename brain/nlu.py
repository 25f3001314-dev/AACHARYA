"""
Tiny rule-based language understanding for the guided flows: yes/no, numbers, names, commands, places.
Works on Hindi (Devanagari and romanised), English, Tamil and Telugu words. No model involved.
"""
import re
from typing import Optional

from .textutil import words

_YES = {
    "हाँ", "हां", "हा", "जी", "जी हाँ", "जी हां", "बिल्कुल", "बिलकुल", "सही", "ठीक", "ठीक है", "है", "होता", "होती", "होते", "हूँ", "हूं",
    "haan", "han", "ha", "haa", "hn", "haanji", "haaji", "ji", "jee", "jii", "yes", "yeah", "yep", "yup", "ya", "yaa",
    "ok", "okay", "oky", "sure", "correct", "right", "bilkul", "theek", "thik", "thk",
    "ஆம்", "ஆமாம்", "ஆமா", "சரி", "అవును", "అవునండి", "ఔను", "సరే", "ఉంది",
}
_NO = {
    "नहीं", "नही", "ना", "न", "नहिं", "कभी नहीं", "बिल्कुल नहीं",
    # "nhi" is how the word is typed far more often than "nahi"; without it a plain "no" fell through to a
    # scope refusal, which is what a reviewer hit on the live site.
    "nahi", "nahin", "nhi", "nhin", "nahee", "nai", "na", "no", "nope", "not", "never",
    "இல்லை", "இல்ல", "வேண்டாம்", "కాదు", "లేదు", "వద్దు", "లేదండి",
}
_SKIP = {"आगे", "अगला", "पता नहीं", "मालूम नहीं", "skip", "next", "pass", "pata nahi", "don't know", "not sure",
         "தெரியாது", "తెలియదు"}
_REPEAT = {"दोबारा", "फिर से", "फिरसे", "दोहराइए", "दोहराओ", "समझ नहीं आया", "repeat", "dobara", "phir se", "மீண்டும்", "మళ్ళీ"}
_REPEAT_SHORT = {"क्या", "kya", "again", "pardon", "sorry"}      # "क्या?" alone means "say that again"; inside a question it means "what"
# yes-words that are also everyday words ("मौसम कैसा है", "ठीक से सोता हूँ") count only in a very short reply
_YES_FILLER = {"है", "सही", "ठीक", "ok", "okay", "sure", "correct", "right", "theek", "thik"}      # at most 2 words ("ठीक है")
_YES_VERB = {"होता", "होती", "होते", "हूँ", "हूं"}                                                    # at most 4 words ("कभी कभी होता है")
_YES_WEAK = _YES_FILLER | _YES_VERB
_POLITE = {"जी", "ji", "jee", "बिल्कुल", "बिलकुल", "bilkul"}      # "जी नहीं", "बिल्कुल नहीं" are noes
_STOP = {"छोड़ो", "छोड़िए", "छोड़", "छोड़ें", "chhodo", "chodo", "chhod", "छोड़ना", "रहने", "रुकिए", "रुको", "रुक", "बंद", "बंद करो", "बस", "बाद में", "अभी नहीं", "रहने दो", "cancel", "stop", "later", "quit", "exit", "bas", "ruko", "rukiye",
         "baad mein", "baad me", "nahi chahiye", "रहने दीजिए", "நிறுத்து", "ఆపు"}

_NUM_HI = {
    "शून्य": 0, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "छे": 6, "छ": 6, "सात": 7, "आठ": 8, "नौ": 9,
    "दस": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18,
    "उन्नीस": 19, "बीस": 20, "इक्कीस": 21, "बाईस": 22, "बाइस": 22, "तेईस": 23, "चौबीस": 24, "पच्चीस": 25, "छब्बीस": 26, "सत्ताईस": 27,
    "अट्ठाईस": 28, "अठाईस": 28, "उनतीस": 29, "तीस": 30, "इकतीस": 31, "बत्तीस": 32, "तैंतीस": 33, "चौंतीस": 34, "पैंतीस": 35,
    "छत्तीस": 36, "सैंतीस": 37, "अड़तीस": 38, "उनतालीस": 39, "चालीस": 40, "इकतालीस": 41, "बयालीस": 42, "तैंतालीस": 43, "चौवालीस": 44,
    "पैंतालीस": 45, "छियालीस": 46, "सैंतालीस": 47, "अड़तालीस": 48, "उनचास": 49, "पचास": 50, "इक्यावन": 51, "बावन": 52, "तिरपन": 53,
    "चौवन": 54, "पचपन": 55, "छप्पन": 56, "सत्तावन": 57, "अट्ठावन": 58, "उनसठ": 59, "साठ": 60, "इकसठ": 61, "बासठ": 62, "तिरसठ": 63,
    "चौंसठ": 64, "पैंसठ": 65, "छियासठ": 66, "सड़सठ": 67, "अड़सठ": 68, "उनहत्तर": 69, "सत्तर": 70, "इकहत्तर": 71, "बहत्तर": 72,
    "तिहत्तर": 73, "चौहत्तर": 74, "पचहत्तर": 75, "छिहत्तर": 76, "सतहत्तर": 77, "अठहत्तर": 78, "उन्यासी": 79, "अस्सी": 80, "इक्यासी": 81,
    "बयासी": 82, "तिरासी": 83, "चौरासी": 84, "पचासी": 85, "छियासी": 86, "सत्तासी": 87, "अट्ठासी": 88, "नवासी": 89, "नब्बे": 90,
    "इक्यानवे": 91, "बानवे": 92, "तिरानवे": 93, "चौरानवे": 94, "पंचानवे": 95, "छियानवे": 96, "सत्तानवे": 97, "अट्ठानवे": 98,
    "निन्यानवे": 99, "सौ": 100,
}
_ONES = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
         "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_DIGITS = str.maketrans("०१२३४५६७८९௦௧௨௩௪௫௬௭௮௯౦౧౨౩౪౫౬౭౮౯", "01234567890123456789" "0123456789")


def _tokens(text):
    return words((text or "").translate(_DIGITS))


_DOUBLED = re.compile(r"([a-z])\1+")


def _squeeze(tok: str) -> str:
    """"hii" -> "hi", "okk" -> "ok", "heyy" -> "hey".

    People lengthen short words when typing, and no word list will ever hold every spelling of a stretched one. The
    squeezed form is only ever tried *in addition* to the token as typed, so a real word that happens to contain a
    double letter ("sorry") is never mistaken for its squeezed version."""
    return _DOUBLED.sub(r"\1", tok) if tok.isascii() else tok


def _in(words_, bag) -> bool:
    """Any of these tokens in the set, as typed or with its doubled letters squeezed out.

    A short run of tokens joined together counts too: a thumb puts a space in the middle of a word often enough
    ("nm aste", "na maste") that treating the pieces as separate words loses the greeting entirely."""
    ws = list(words_)
    if any(w in bag or _squeeze(w) in bag for w in ws):
        return True
    if 2 <= len(ws) <= 3:
        joined = "".join(ws)
        if joined in bag or _squeeze(joined) in bag:
            return True
    return False


def parse_yesno(text: str) -> Optional[str]:
    """'yes', 'no', 'skip', 'repeat', 'stop' or None when it cannot be told.

    Answers to a yes/no question are short. A longer sentence is a new request ("बदलते मौसम में क्या खाएँ") unless it
    starts with the answer ("हाँ, मुझे तीन दिन से बुखार है"), so the everyday words inside it are not read as an answer.
    """
    toks = _tokens(text)
    if not toks:
        return None
    n_tok = len(toks)
    t = " " + " ".join(toks) + " "
    if n_tok <= 6:
        for phrase, kind in (("बाद में", "stop"), ("अभी नहीं", "stop"), ("baad mein", "stop"), ("baad me", "stop"),
                             ("पता नहीं", "skip"), ("मालूम नहीं", "skip"), ("नहीं पता", "skip"), ("नहीं मालूम", "skip"), ("pata nahi", "skip"),
                             ("nahi pata", "skip"), ("don't know", "skip"),
                             ("समझ नहीं आया", "repeat"), ("फिर से", "repeat"), ("phir se", "repeat"), ("रहने दो", "stop"),
                             ("रहने दीजिए", "stop"), ("रहने दें", "stop"), ("रहने दे", "stop"), ("छोड़ दो", "stop"), ("छोड़ दीजिए", "stop"),
                             ("छोड़ दें", "stop"), ("chhod do", "stop"), ("rehne do", "stop"), ("rahne do", "stop")):
            if f" {phrase} " in t:
                return kind
    first = toks[0]
    if n_tok > 3:
        if first in _NO or _squeeze(first) in _NO:
            return "no"
        if (first in _YES or _squeeze(first) in _YES) and first not in _YES_WEAK:
            return "yes"
        if n_tok > 6:
            return None
    if 2 <= len(toks) <= 3:
        glued = "".join(toks)
        if glued in _NO or _squeeze(glued) in _NO:
            return "no"      # "na hi", "nah i"
        if glued in _YES or _squeeze(glued) in _YES:
            return "yes"     # "ha an"
    y = [w for w in toks if (w in _YES or _squeeze(w) in _YES) and (w not in _YES_FILLER or n_tok <= 2) and (w not in _YES_VERB or n_tok <= 4)]
    n = [w for w in toks if w in _NO or _squeeze(w) in _NO]
    if n and y:
        y = [w for w in y if w not in _POLITE]          # "जी नहीं" is a polite no
        if not y:
            return "no"
        # "नहीं होता" = no (the negation wins), "हाँ नहीं" = unclear
        return "no" if toks.index(n[0]) < toks.index(y[0]) and y[0] in _YES_WEAK else None
    if n:
        return "no"
    if y:
        return "yes"
    for S, kind, limit in ((_STOP, "stop", 4), (_SKIP, "skip", 4), (_REPEAT, "repeat", 5), (_REPEAT_SHORT, "repeat", 2)):
        if n_tok <= limit and set(toks) & S:
            return kind
    return None


def parse_age(text: str) -> Optional[int]:
    t = (text or "").translate(_DIGITS)
    m = re.search(r"\b(\d{1,3})\b", t)
    if m:
        v = int(m.group(1))
        return v if 1 <= v <= 120 else None
    toks = _tokens(t)
    if "सौ" in toks:                                  # "एक सौ पाँच" = 105, not 1
        i = toks.index("सौ")
        mult = _NUM_HI.get(toks[i - 1], 1) if i and 1 <= _NUM_HI.get(toks[i - 1], 0) < 10 else 1
        rest = next((_NUM_HI[w] for w in toks[i + 1:] if w in _NUM_HI and _NUM_HI[w] < 100), 0)
        total = 100 * mult + rest
        return total if 1 <= total <= 120 else None
    best = None
    for w in toks:
        if w in _NUM_HI:
            best = _NUM_HI[w] if best is None else best
    if best is not None and 1 <= best <= 120:
        return best
    total, seen = 0, False
    for w in toks:
        if w in _TENS:
            total += _TENS[w]
            seen = True
        elif w in _ONES and (seen or total == 0):
            total += _ONES[w]
            seen = True
    return total if seen and 1 <= total <= 120 else None


# Two questions in one breath: "सर्दियों में क्या खाना चाहिए और ऋतुचर्या क्या होती है?"
_Q_MARK = ("क्या है", "क्या होता", "क्या होती", "क्या हैं", "कैसे", "क्यों", "कौन", "कब", "कहाँ", "कहां", "क्या खा", "क्या पी", "क्या कर",
           "बताइए", "बताओ", "बताएँ", "बताएं", "समझाइए", "फायदे", "फ़ायदे", "लाभ", "उपाय", "what is", "what are", "how ", "why ",
           "which ", "when ", "tell me", "explain", "benefit")
_SPLIT_JOIN = re.compile(r"\s+(?:और|तथा|एवं|aur|and)\s+")


def split_questions(text: str, limit: int = 2) -> list:
    """One message, the questions inside it. Returns [text] unless it really holds two separate questions, because
    splitting a single sentence in half would answer neither."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[?？])\s+", t) if p.strip()]
    if len(parts) < 2:
        parts = [p.strip() for p in _SPLIT_JOIN.split(t) if p.strip()]
    if len(parts) < 2:
        return [t]
    good = []
    for p in parts:
        low = p.lower()
        # A part that ends in a question mark is a question, whatever words it uses. The word list below only has to
        # carry the parts that carry no "?" — the ones joined by "और" — so it is not asked to recognise every way a
        # question can be phrased, which it never could.
        asks = low.rstrip().endswith(("?", "？")) or any(m in low for m in _Q_MARK)
        if len(words(p)) >= 3 and asks:
            good.append(p)
    if len(good) < 2:
        return [t]
    return good[:limit]


_NAME_PREFIX = re.compile(
    r"^(?:जी\s+)?(?:मेरा\s+नाम|मेरा\s+नाम\s+है|नाम|मैं|मै|मुझे|my\s+name\s+is|name\s+is|i\s+am|i'm|this\s+is|mera\s+naam|mera\s+nam|main)\s+",
    re.IGNORECASE)
_NAME_SUFFIX = re.compile(r"\s+(?:है|हूँ|हूं|हैं|कहते\s+हैं|कहलाता\s+हूँ|hai|hoon|hun|है\s+जी|ji|जी)\.?$", re.IGNORECASE)
_NOT_NAMES = {"हाँ", "हां", "नहीं", "yes", "no", "क्या", "what", "hello", "hi", "नमस्ते", "namaste"}
# Words that show the person answered a different question (an age, a diet, a symptom, a thank-you) instead of giving a name.
_NOT_NAME_WORDS = {
    "साल", "वर्ष", "उम्र", "महीने", "दिन", "year", "years", "old", "age", "month", "months", "day", "days",
    "शाकाहारी", "मांसाहारी", "शाकाहार", "मांसाहार", "vegetarian", "veg", "nonveg", "non-veg", "non", "वेज", "नॉनवेज", "अंडाहारी", "vegan",
    "बुखार", "दर्द", "सिरदर्द", "खाँसी", "खांसी", "जुकाम", "उल्टी", "दस्त", "कब्ज", "कब्ज़", "तनाव", "थकान", "fever", "pain", "cough", "cold", "headache",
    "ठीक", "ok", "okay", "धन्यवाद", "शुक्रिया", "thanks", "thank", "छोड़ो", "skip", "पता", "मालूम", "नही", "हाँजी", "haan", "ha", "nahi", "nahin",
    "कैसे", "कब", "कहाँ", "कौन", "कितना", "कितनी", "kya", "kaise", "kab", "kaun", "how", "when", "where", "who", "why", "क्यों",
    "आज", "कल", "अभी", "रहता", "रहती", "रहते", "रहा", "रही", "लखनऊ", "दिल्ली", "मुंबई", "city", "आप", "तुम", "आपका", "आपकी", "बताइए", "बताओ", "बोलो",
}


def parse_name(text: str) -> Optional[str]:
    """Extract a first name (up to 3 words) from 'मेरा नाम रमेश शर्मा है' / 'my name is Ramesh'."""
    t = re.sub(r"[।.,!?\"']", " ", (text or "")).strip()
    t = re.sub(r"\s+", " ", t)
    for _ in range(2):
        t = _NAME_PREFIX.sub("", t).strip()
        t = _NAME_SUFFIX.sub("", t).strip()
    parts = t.split()[:3]
    if not parts or any(p.lower() in _NOT_NAMES for p in parts) or any(ch.isdigit() for ch in t):
        return None
    if is_greeting(" ".join(parts)):
        # Somebody who answers "what is your name?" with "nmaste" or "hii" is greeting again, not introducing
        # themselves. Taking it as a name leaves Aacharya calling them "Nmaste" for the rest of the conversation.
        return None
    if any(p.lower() in _NOT_NAME_WORDS or p in _NUM_HI or p in _TENS or p in _ONES for p in parts):
        return None
    name = " ".join(parts)
    if len(name) < 2 or len(name) > 40:
        return None
    return name[:1].upper() + name[1:] if name.isascii() else name


def extract_name_statement(text: str) -> Optional[str]:
    """Name from a sentence that clearly states it ('मेरा नाम ... है', 'my name is ...'); None otherwise."""
    m = re.search(r"(मेरा\s+नाम|my\s+name\s+is|mera\s+naam|mera\s+nam)", text or "", re.IGNORECASE)
    if m:
        # "नमस्ते, मेरा नाम गीता है। आप क्या बता सकते हैं?": only the sentence that states the name is looked at
        sentence = re.split(r"[.।!?]", text[m.start():], maxsplit=1)[0]
        return parse_name(sentence)
    return None


# place -> desha (type of land). Ayurveda: jangala (dry), anupa (wet/coastal), sadharana (mixed). A rough guide only.
_DESHA = {
    "jangala": ["राजस्थान", "rajasthan", "जयपुर", "jaipur", "जोधपुर", "jodhpur", "बीकानेर", "गुजरात", "gujarat", "अहमदाबाद", "ahmedabad",
                "कच्छ", "kutch", "हरियाणा", "haryana", "पंजाब", "punjab", "दिल्ली", "delhi"],
    "anupa": ["केरल", "kerala", "गोवा", "goa", "मुंबई", "mumbai", "कोंकण", "konkan", "बंगाल", "bengal", "कोलकाता", "kolkata", "असम", "assam",
              "ओडिशा", "odisha", "उड़ीसा", "चेन्नई", "chennai", "तमिल", "tamil", "आंध्र", "andhra", "त्रिपुरा", "meghalaya", "मेघालय",
              "तमिलनाडु", "கேரளா", "சென்னை", "తెలుగు", "ఆంధ్ర", "విశాఖ", "తమిళనాడు"],
}
DESHA_HI = {"jangala": "जांगल (शुष्क)", "anupa": "अनूप (नम, तटीय)", "sadharana": "साधारण (मिश्रित)"}
DESHA_EN = {"jangala": "Jangala (dry)", "anupa": "Anupa (humid, coastal)", "sadharana": "Sadharana (mixed)"}


def desha_for(place: str) -> str:
    t = (place or "").lower()
    for kind, names in _DESHA.items():
        if any(n.lower() in t for n in names):
            return kind
    return "sadharana"


_PLACE_FILLER = {"मैं", "मै", "हम", "रहता", "रहती", "रहते", "हूँ", "हूं", "हैं", "है", "में", "मे", "से", "का", "की", "यहाँ", "यहां", "रहा", "रही",
                 "i", "live", "in", "am", "from", "i'm", "living", "main", "mein", "me", "rehta", "rehti", "hoon", "hun", "se", "ka", "ki", "hai"}


def clean_place(text: str) -> Optional[str]:
    toks = [w for w in re.sub(r"[।.,!?]", " ", text or "").split() if w.lower() not in _PLACE_FILLER]
    return " ".join(toks)[:60] or None


# ------------------------------------------------------------------ short commands anywhere in the conversation
def is_greeting(text: str) -> bool:
    toks = _tokens(text)
    g = {"नमस्ते", "नमस्कार", "प्रणाम", "hello", "helo", "hlo", "hlw", "hallo", "hi", "hy", "hey", "heya", "hiya", "yo", "hola",
         "namaste", "namastey", "namaskar", "namaskaar", "namste", "nmaste", "nmste", "namskar",
         "pranam", "salaam", "salam", "आचार्य", "aacharya", "acharya", "वणक्कम்", "வணக்கம்",
         "నమస్కారం", "హలో"}
    return bool(toks) and len(toks) <= 4 and _in(toks, g)


def is_thanks_or_bye(text: str) -> Optional[str]:
    toks = _tokens(text)
    if _in(toks, {"धन्यवाद", "शुक्रिया", "thanks", "thank", "thanx", "thx", "tnx", "shukriya", "dhanyavad",
                  "நன்றி", "ధన్యవాదాలు"}) and len(toks) <= 6:
        return "thanks"
    if _in(toks, {"अलविदा", "bye", "byee", "goodbye", "gudbye", "टाटा", "tata", "alvida"}) and len(toks) <= 4:
        return "bye"
    return None


# ------------------------------------------------------------------ "how long": 'तीन दिन से', '2 weeks', 'since yesterday'
_UNITS = [  # (regex of the unit word, days)
    (r"(?:घंटे|घण्टे|ghante|ghanta|hours?|hrs?)", 1 / 24),
    (r"(?:दिन|दिनों|din|dino|days?)", 1),
    (r"(?:हफ़्ते|हफ्ते|हफ़्ता|हफ्ता|हफ्तों|सप्ताह|hafte|hafta|weeks?)", 7),
    (r"(?:महीने|महीना|महीनों|महिने|mahine|mahina|months?)", 30),
    (r"(?:साल|वर्ष|saal|sal|years?)", 365),
]
_RELATIVE = [
    (("परसों से", "parso se", "day before yesterday"), 2),
    (("कल से", "kal se", "since yesterday", "yesterday"), 1),
    (("आज सुबह से", "आज से", "aaj se", "since today", "since morning", "today", "आज"), 0),
    (("कई दिनों", "कई दिन", "kai din", "several days", "few days"), 4),
    (("कई हफ्ते", "कई हफ़्ते", "several weeks"), 21),
    (("कई महीने", "several months"), 90),
    (("कुछ घंटे", "कुछ घंटों", "घंटे भर", "घंटों से", "few hours", "couple of hours"), 0.2),
    (("बहुत दिन", "काफी दिन", "बहुत समय से", "लंबे समय", "लम्बे समय", "बहुत पहले से", "long time", "many days", "for ages", "very long"), 30),
]


def _number_before(text: str, end: int):
    """The number written just before position `end` ('3 days', 'तीन दिन', 'ek hafta'); 1 for 'a week' / 'एक'."""
    left = text[:end].strip()
    toks = _tokens(left)[-2:]
    for w in reversed(toks):
        if w.isdigit():
            return int(w)
        if w in _NUM_HI:
            return _NUM_HI[w]
        if w in _ONES:
            return _ONES[w]
        if w in _TENS:
            return _TENS[w]
        if w in ("a", "an", "ek", "एक"):
            return 1
        if w in ("half", "आधा", "adha"):
            return 0.5
    return None


def parse_duration_days(text: str):
    """Days as a number (may be fractional), or None when no duration is given."""
    t = (text or "").translate(_DIGITS).lower()
    best = None
    for pattern, days in _UNITS:
        for m in re.finditer(pattern, t):
            n = _number_before(t, m.start())
            if n is None:
                n = 1 if days >= 7 else None       # 'हफ्ते भर से' = about a week; a bare 'दिन' says nothing
            if n is not None:
                val = n * days
                best = val if best is None else max(best, val)
    if best is not None:
        return best
    for phrases, days in _RELATIVE:
        if any(p in t for p in phrases):
            return days
    toks = _tokens(t)
    if len(toks) == 1 and (toks[0].isdigit() or toks[0] in _NUM_HI or toks[0] in _ONES):
        n = int(toks[0]) if toks[0].isdigit() else _NUM_HI.get(toks[0], _ONES.get(toks[0]))
        return float(n) if n is not None else None
    return None
