"""
Spelling repair for romanised Hindi ("Hinglish"), the way people actually type it:
"aswganda", "ayuved", "mughe", "jikham".

Only words the system already knows are used as targets (the lexicon, health words, symptom trigger words), so this
cannot invent a meaning: a word that looks like nothing we know is left alone. It runs only on Latin-script text
that looks like Hindi (at least two common Hindi function words), so English questions pass through untouched.
The repaired text is the *working* text used for routing and retrieval; what the person said, and names, stay as typed.
"""
import difflib
import re
from functools import lru_cache
from typing import Iterable, Tuple

from .lexicon import CANONICAL, HEALTH_WORDS

# Hindi function words written in Latin letters. Two or more of them mean "this is romanised Hindi".
HINGLISH_WORDS = {
    "hai", "hain", "ho", "hoti", "hota", "hote", "ka", "ki", "ke", "ko", "se", "me", "mein", "mei", "par", "pe", "kya", "kaise", "kyun", "kyu",
    "kab", "kaun", "kitna", "kitni", "to", "bhi", "nahi", "nahin", "nhi", "aur", "ya", "liye", "lie", "mujhe", "mughe", "muje", "mujko", "mujhko",
    "mera", "meri", "mere", "aap", "apna", "apni", "yeh", "ye", "woh", "wo", "bata", "batao", "btao", "bataiye", "batayein", "karna", "krna", "kare",
    "kar", "karo", "kr", "skte", "sakte", "sakta", "sakti", "chahiye", "chahie", "rha", "raha", "rahi", "rhi", "lagta", "lagti", "hota", "ghar",
    "gharelu", "upay", "nuskha", "nuskhe", "dard", "pet", "rat", "raat", "din", "subah", "shaam", "thoda", "halka", "bahut", "zyada", "jyada",
}

HINGLISH_WORDS |= {
    "tum", "tumhe", "tumko", "tumhara", "aapka", "apka", "aati", "aata", "aate", "lagte", "rehti", "rehta", "rahti", "karte", "karti", "kre",
    "kon", "kaisa", "kaisi", "achha", "accha", "theek", "thik", "wala", "wali", "kahan", "kaunsa", "bujurg", "bujurgo", "chhoti", "salah",
}

# Words typed in Latin letters that we want to recognise even when misspelled, beyond the lexicon.
_EXTRA_TARGETS = {
    "mujhe", "mujhko", "humein", "ayurved", "ayurveda", "ayurvedic", "upyog", "upay", "nuskha", "gharelu", "bukhar", "jukam", "zukam", "khansi",
    "pet", "dard", "sardi", "kabz", "gas", "neend", "thakan", "ghabrahat", "chakkar", "ulti", "dast", "baal", "tvacha", "twacha",
}

_WORD = re.compile(r"[A-Za-z]{5,}")
_MIN_LEN = 5
_CUTOFF = 0.8


def looks_romanised_hindi(text: str) -> bool:
    if not text or re.search(r"[^\x00-\x7f]", text):
        return False
    toks = re.findall(r"[a-z]+", text.lower())
    return sum(1 for t in toks if t in HINGLISH_WORDS) >= 2


@lru_cache(maxsize=8)
def _vocab(extra: Tuple[str, ...]):
    words = {f.lower() for forms in CANONICAL.values() for f in forms if f.isascii() and " " not in f}
    words |= {w for w in HEALTH_WORDS if w.isascii() and " " not in w}
    words |= _EXTRA_TARGETS
    words |= {w.lower() for w in extra if w.isascii() and " " not in w}
    words = {w for w in words if len(w) >= 4}
    by_first = {}
    for w in words:
        by_first.setdefault(w[0], []).append(w)
    return frozenset(words), by_first


def repair(text: str, extra_targets: Iterable[str] = ()) -> str:
    """Return `text` with misspelled Hindi/Ayurveda words replaced by the closest word we know. Unchanged unless the
    text looks like romanised Hindi."""
    if not looks_romanised_hindi(text):
        return text
    known, by_first = _vocab(tuple(sorted(set(extra_targets))))

    def fix(m):
        w = m.group(0)
        lw = w.lower()
        if lw in known or lw in HINGLISH_WORDS:
            return w
        cands = [c for c in by_first.get(lw[0], []) if abs(len(c) - len(lw)) <= 3]
        best = difflib.get_close_matches(lw, cands, n=1, cutoff=_CUTOFF)
        return best[0] if best else w

    return _WORD.sub(fix, text)
