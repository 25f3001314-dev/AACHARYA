"""Small text helpers: language/script detection, tokenising, sentence splitting, input cleaning."""
import re
import unicodedata

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_TAMIL = re.compile(r"[஀-௿]")
_TELUGU = re.compile(r"[ఀ-౿]")
_LATIN = re.compile(r"[A-Za-z]")
# \w alone drops Devanagari/Tamil/Telugu vowel signs, so the native ranges are listed explicitly
_WORD = re.compile(r"[\wऀ-ॿ஀-௿ఀ-౿]+", re.UNICODE)
_SENT = re.compile(r"[^।.!?]+[।.!?]?")
_TAGS = re.compile(r"</?\s*(user|assistant|context|actual_response|system)\s*>", re.IGNORECASE)

MAX_QUESTION_CHARS = 500

LANGS = ("hi", "en", "ta", "te")
CODES = {"hi": "hi-IN", "en": "en-IN", "ta": "ta-IN", "te": "te-IN"}
LANG_NAMES = {"hi": "हिन्दी", "en": "English", "ta": "தமிழ்", "te": "తెలుగు"}

# Romanised Hindi (Hinglish) function words. Two or more of these means the person is writing Hindi in Latin letters.
_HINGLISH = {
    "hai", "hain", "kya", "nahi", "nahin", "mujhe", "mera", "meri", "mere", "aap", "aapko", "main", "mein",
    "ko", "ka", "ki", "ke", "se", "kaise", "kyun", "kyu", "hoon", "raha", "rahi", "rahe", "karo", "karna",
    "batao", "bataiye", "chahiye", "kuch", "bahut", "thoda", "dard", "bukhar", "neend", "khansi", "haan",
    "pet", "sar", "kitna", "kitni", "lena", "khana", "paani", "subah", "raat",
    # more spellings of the same words, and words people use when they talk to a person
    "mughe", "muje", "mujko", "mujhko", "mjhe", "nhi", "nai", "aati", "aata", "aate", "lagta", "lagti", "lagte", "rehti", "rehta",
    "rahti", "karte", "karti", "karein", "kare", "kre", "krna", "sakte", "skte", "sakta", "sakti", "hota", "hoti", "hote", "kaun", "kon",
    "tum", "tumhe", "tumko", "tumhara", "aapka", "apka", "bujurg", "bujurgo", "btao", "bta", "upay", "ghutno", "ghutne", "akdan",
    "pachne", "pachta", "thakan", "bhookh", "kabz", "khrab", "kharab", "dahi", "doodh", "haldi", "wala", "wali", "liye", "malish",
    "pachan", "kaisa", "kaisi", "kab", "kahan", "kaunsa", "achha", "accha", "theek", "thik", "chhoti", "salah", "bimari", "dawai",
    "aur", "lekin", "magar", "jaldi", "abhi", "agar", "dard",
}


# Endings that are Hindi verb forms and almost never whole English words: "hatayein", "banaye", "karun", "khayein".
_HINGLISH_ENDS = ("ayein", "aiye", "ayenge", "ayega", "oge", "unga", "ungi", "enge", "karun", "karoon", "iyega", "wala", "wali",
                  "ayen", "aaye", "aayi", "aye", "jaiye", "lijiye", "dijiye", "hatao", "bachao", "hun", "hoon", "yein", "aun")


def looks_like_hinglish(text: str) -> bool:
    toks = [t for t in re.findall(r"[a-z]+", (text or "").lower())]
    marks = {t for t in toks if t in _HINGLISH}
    # A short romanised question may carry only one word from the list ("muhase kaise hatayein"): the verb ending is
    # the second signal. Without this the answer came back in English to someone writing Hindi.
    marks |= {t for t in toks if len(t) >= 5 and t.endswith(_HINGLISH_ENDS)}
    return len(marks) >= 2


def detect_lang(text: str, default: str = "hi") -> str:
    """hi / en / ta / te from the script. Latin letters count as Hindi when they look like Hinglish."""
    t = text or ""
    counts = {"hi": len(_DEVANAGARI.findall(t)), "ta": len(_TAMIL.findall(t)), "te": len(_TELUGU.findall(t))}
    lat = len(_LATIN.findall(t))
    best = max(counts, key=counts.get)
    if counts[best] > 0 and counts[best] * 2 >= lat:
        return best
    if lat:
        return "hi" if looks_like_hinglish(t) else "en"
    return default


def is_hindi(text: str) -> bool:
    return detect_lang(text, "en") == "hi"


def lang_from_code(code: str, default: str = "hi") -> str:
    c = (code or "").lower().split("-")[0]
    return c if c in LANGS else default


def clean_user_text(text: str) -> str:
    """Normalise a question: remove control characters and prompt-format tags, cap the length."""
    text = unicodedata.normalize("NFC", text or "")
    text = "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch)[0] != "C")
    text = _TAGS.sub(" ", text)
    # Speech-to-text ends sentences with the danda ("नहीं।"). The word pattern treats it as a letter, so "नहीं।" was not
    # "नहीं" and every last word of a spoken question went unrecognised; a full stop is punctuation for every later step.
    text = text.replace("।", ".").replace("॥", ".")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_QUESTION_CHARS]


def words(text: str):
    return _WORD.findall((text or "").lower())


def sentences(text: str):
    return [s.strip() for s in _SENT.findall(text or "") if s.strip()]


# A sentence that tells the person when to have this looked at. It is the one sentence of a passage that must survive
# shortening, so the list covers the specialists a passage may name, not only the word "doctor".
_DOCTOR_SENT = re.compile(r"डॉक्टर|वैद्य|अस्पताल|112|विशेषज्ञ|जाँच करा|जांच करा|जाँच करानी|दिखाएँ|दिखाइए|doctor|vaidya|hospital|"
                          r"gynae|specialist|physician|get (?:it |this )?(?:checked|examined)|see a ", re.IGNORECASE)


def extract_answer(text: str, limit: int = 340, max_sentences: int = 3) -> str:
    """The first sentences of a passage that fit `limit` characters. A sentence that sends the person to a doctor is
    never dropped: if the passage has one and it does not fit, it takes the place of the last sentence that does."""
    sents = sentences(text)
    out, used = [], 0
    for s in sents:
        if out and used + len(s) > limit:
            break
        out.append(s)
        used += len(s)
        if len(out) >= max_sentences:
            break
    doctor = next((s for s in reversed(sents) if _DOCTOR_SENT.search(s)), None)
    if doctor and doctor not in out:
        # When to have this looked at is the one sentence worth going over the limit for.
        if len(out) > 1 and (len(out) >= max_sentences or used + len(doctor) > limit):
            out = out[:-1] + [doctor]
        else:
            out = out + [doctor]
    return " ".join(out)
