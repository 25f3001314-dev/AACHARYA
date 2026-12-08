"""
Removing what identifies a person before any text leaves this server for a third party (Gemini).

scrub(text, names) replaces
  - the person's own name and place from the profile (every word of them), and names said as "मेरा नाम ... है" / "my name is ..."
  - phone numbers, long digit runs (Aadhaar, account numbers), 6-digit PIN codes, e-mail addresses and web links
  - address phrases ("पता: ...", "गली", "मोहल्ला", "colony", "street", "H.No" ...) with the words around them

It errs on the side of removing too much: a question that still makes sense with "[पता]" in it costs nothing, a leaked
address cannot be taken back. Ages, symptoms and foods are not personal data in this sense and are kept, because the answer
needs them.
"""
import re
from typing import Iterable, Tuple

_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_W = r"[\wऀ-ॿ]"

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_NUMRUN = re.compile(r"(?<!\d)\+?\d{2,}(?:[ -]\d{2,}){0,4}(?!\d)")
_NAME_HI = re.compile(r"(?:मेरा\s+)?नाम\s+(.{1,40}?)\s+(?:है|हैं|था|हूँ|हूं)(?!\w)")
_NAME_EN = re.compile(r"\b(?:my\s+name\s+is|my\s+name's|name\s+is|i\s+am\s+called|call\s+me)\s+([A-Za-z][\w.'-]*(?:\s+[A-Za-z][\w.'-]*)?)", re.I)
_ADDR_LABEL = re.compile(r"(?:पता|पते|address|addr)\s*[:\-]?\s*[^।.!?\n]{2,80}", re.I)
_ADDR_CUES = ("मकान", "गली", "मोहल्ला", "मोहल्ले", "कॉलोनी", "कालोनी", "colony", "street", "road", "house no", "flat no", "h.no", "h no", "plot no", "nagar")
_ADDR = re.compile(r"(?:%s+\s+){0,2}(?:%s)(?:\s*(?:नं\.?|नंबर|no\.?|number)?\s*[\w/\-ऀ-ॿ]+){0,2}" % (_W, "|".join(re.escape(c) for c in _ADDR_CUES)), re.I)


def _word_re(token: str):
    return re.compile(r"(?<!%s)%s(?!%s)" % (_W, re.escape(token), _W), re.I)


def scrub(text: str, names: Iterable[str] = ()) -> Tuple[str, int]:
    """Returns (text with personal details replaced by [नाम] [फ़ोन] [पता] ..., number of replacements)."""
    t = (text or "").translate(_DIGITS)
    n = 0

    def sub(pat, repl, s):
        nonlocal n
        s2, k = pat.subn(repl, s)
        n += k
        return s2

    t = sub(_EMAIL, "[ईमेल]", t)
    t = sub(_URL, "[लिंक]", t)
    t = sub(_NAME_HI, "नाम [नाम] है", t)
    t = sub(_NAME_EN, lambda m: m.group(0)[: m.start(1) - m.start(0)] + "[name]", t)
    for nm in names:
        for tok in re.split(r"[\s,;]+", (nm or "").strip()):
            if len(tok) >= 2:
                t = sub(_word_re(tok), "[नाम]", t)
    t = sub(_ADDR_LABEL, "[पता]", t)
    t = sub(_ADDR, "[पता]", t)

    def digits(m):
        nonlocal n
        d = re.sub(r"\D", "", m.group(0))
        if len(d) >= 6:
            n += 1
            return "[फ़ोन]" if len(d) >= 8 else "[पिन]"
        return m.group(0)

    t = _NUMRUN.sub(digits, t)
    return re.sub(r"\s+", " ", t).strip(), n
