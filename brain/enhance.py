"""
What Gemini may do, and the checks that keep it from changing the medicine.

The ANSWER always comes from AyurParam (retrieved sources -> model -> verifier). Gemini has three limited jobs:

  understand  turn a short follow-up ("और सुबह?") into a full question, and say whether a message is about Ayurveda, food,
              routine or yoga at all. It never answers.
  fallback    when the AyurParam model cannot be reached, word an answer from the SAME retrieved sources. It goes through the
              same verifier as the model's answer, so it cannot say more than the sources do.
  polish      reword an answer the model already gave, in simpler spoken language. The new text is accepted only if
              `rewrite_is_safe` says it keeps every number, every "do not / avoid", every doctor/112 warning and every
              food or herb of the original, adds no dose, drug or diagnosis, and stays in the same language and length.
              Otherwise the original is spoken.

Before any text is sent, names, phone numbers and addresses are removed (brain/privacy.py). Safety (emergencies, dose
requests) has already run before any of this and is never delegated.
"""
import json
import re
import time
from typing import List, Optional, Tuple

from .grounding import grounding_report, unknown_share
from .privacy import scrub
from .safety import output_problems
from .textutil import sentences

_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUMBER_WORDS = {"दो", "तीन", "चार", "पाँच", "पांच", "छह", "छः", "सात", "आठ", "नौ", "दस", "बारह", "पंद्रह", "बीस", "तीस", "आधा", "आधे",
                 "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twelve", "twenty", "half"}
_NEGATIONS = {"नहीं", "न", "ना", "मत", "बिना", "परहेज़", "परहेज", "बचें", "बचिए", "बचना", "वर्जित", "avoid", "not", "no", "never", "without",
              "don't", "dont", "skip"}
_KEEP = ("डॉक्टर", "वैद्य", "doctor", "physician", "112", "108")
_FENCE = re.compile(r"^```(?:json)?|```$", re.M)


def _tokens(text: str) -> List[str]:
    """Whitespace tokens without the punctuation stuck to them ('बचें।' -> 'बचें')."""
    return [w for w in (t.strip("।॥.,;:!?\"'()“”‘’-").lower() for t in (text or "").split()) if w]


def _numbers(text: str) -> set:
    t = (text or "").translate(_DEV_DIGITS)
    return set(re.findall(r"\d+(?:\.\d+)?", t)) | {w for w in _tokens(t) if w in _NUMBER_WORDS}


def _neg_count(text: str) -> int:
    return sum(1 for w in _tokens(text) if w in _NEGATIONS)


def _letters(text: str) -> Tuple[int, int]:
    dev = sum(1 for ch in text if "ऀ" <= ch <= "ॿ")
    lat = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    return dev, lat


def _same_language(text: str, wl: str) -> bool:
    dev, lat = _letters(text)
    if dev + lat < 6:
        return True
    return (dev >= lat) if wl == "hi" else (lat >= dev)


def rewrite_is_safe(original: str, new: str, sources: List[str], wl: str, vocab=None, max_unknown: float = 0.25) -> Tuple[bool, str]:
    """(ok, reason). `original` is the verified answer, `new` is Gemini's wording of it."""
    new = (new or "").strip()
    if len(new) < 8:
        return False, "empty"
    if re.search(r"[*#`_]|^\s*[-•]", new, re.M) or "\n" in new:
        return False, "formatting"
    if not _same_language(new, wl):
        return False, "wrong_language"
    if len(new) > len(original) * 1.35 + 20 or len(new) < len(original) * 0.4:
        return False, "length"
    if len(sentences(new)) > max(4, len(sentences(original))):
        return False, "too_many_sentences"
    problems = output_problems(new)
    if problems:
        return False, "unsafe:" + ",".join(problems)
    a, b = _numbers(original), _numbers(new)
    if a != b:
        return False, "numbers_changed"
    if _neg_count(original) != _neg_count(new):
        return False, "negation_changed"
    low_o, low_n = original.lower(), new.lower()
    for k in _KEEP:
        if k in low_o and k not in low_n:
            return False, "warning_dropped"
    g = grounding_report(new, [original] + list(sources), threshold=0.6)
    if g["score"] < 0.6:
        return False, "not_grounded"
    if vocab is not None and unknown_share(new, [original] + list(sources), vocab) > max_unknown:
        return False, "garbled"
    return True, "ok"


_UNDERSTAND = (
    "You help a Hindi and English Ayurveda assistant. You get the person's latest message and, if there is one, their previous "
    "question. Decide whether the latest message is about Ayurveda, daily routine, seasonal routine, food and diet, yoga, "
    "sleep or everyday wellbeing. If it is a short follow-up, rewrite it as one complete standalone question using the previous "
    "question; otherwise keep the question as it is, only fixing spelling. Write the question in {lang}. Never answer it, never add "
    "facts, doses or medicines. Also give the kind of message: \"health\" (about Ayurveda, food, routine, yoga or a health problem), "
    "\"greeting\", \"help\" (asking what the assistant can do or tell), \"thanks\" or \"other\". "
    "Reply with JSON only: {{\"on_topic\": true or false, \"kind\": \"...\", \"question\": \"...\"}}"
)
_ANSWER_KIND = (
    "A voice assistant asked a question and the person answered, maybe in Hindi, English or romanised Hindi, maybe with speech "
    "recognition mistakes. Decide what the answer means: \"yes\" (agrees), \"no\" (refuses or disagrees), \"skip\" (does not know "
    "or wants to skip this one question), \"stop\" (wants to stop, cancel or leave the whole thing: 'leave it', 'enough', 'forget it'), "
    "\"repeat\" (asks to hear the question again), or \"other\" (says something else, such as a new question). "
    "Reply with JSON only: {\"answer\": \"yes|no|skip|stop|repeat|other\"}"
)
_FALLBACK = (
    "You are Aacharya, an Ayurveda assistant. Answer ONLY from the numbered sources given; do not add anything that is not in "
    "them. At most 3 short sentences, in {lang}, plain text with no lists or markdown. Never give a medicine dose, never name a "
    "pharmaceutical drug, never state a diagnosis. If the sources do not answer the question, say you do not know. For serious "
    "symptoms advise seeing a doctor or calling 112."
)
# The reworded answer is read aloud by a text-to-speech voice on a keychain, so it is written for the ear, not the
# page: short sentences, ordinary words, nothing a voice cannot say. The passages the answer was built from are given
# alongside it so that the rewording stays inside them instead of drifting into whatever the model happens to know.
_POLISH = (
    "Reword the answer below so a text-to-speech voice can read it aloud to an ordinary person. Write it in simple, "
    "warm, spoken {lang}, the way a kind person explains something to a neighbour.\n"
    "Rules you must not break: keep exactly the same facts, foods, herbs, numbers, times and warnings; keep every "
    "'do not', 'avoid' and 'never'; keep any mention of a doctor, vaidya, hospital, 112 or 108; keep the names of "
    "any classical text, chapter or verse exactly as written. Do not add any advice, dose, medicine, quantity or "
    "diagnosis that is not already in the answer. Do not remove a warning. Do not add a disclaimer of your own.\n"
    "Style: short sentences a voice can say in one breath. Plain spoken words, no bookish or English words where a "
    "common {lang} word exists. No markdown, no bullet points, no headings, no numbered lists, no emoji. Do not "
    "start by greeting or by repeating the question. Never longer than the original.\n"
    "Reply with the reworded answer only."
)
_POLISH_CONTEXT = "\n\nThe passages this answer was built from, for your reference only — do not quote or add from them:\n{src}"
_LANG = {"hi": "Hindi in Devanagari script", "en": "English"}


class Enhancer:
    def __init__(self, gemini, settings, vocab_fn=None):
        self.g, self.s, self.vocab_fn = gemini, settings, vocab_fn

    def active(self, role: str) -> bool:
        return bool(self.g and self.g.available and role in self.s.gemini_roles and getattr(self.g, "is_up", True))

    @staticmethod
    def _names(turn) -> List[str]:
        p = turn.profile or {}
        return [p.get("name", ""), p.get("place", "")]

    def _clean(self, turn, text: str) -> Tuple[str, int]:
        return scrub(text, self._names(turn))

    # ------------------------------------------------------------------ understand
    def understand(self, turn, question: str, previous: str = "") -> Optional[dict]:
        """{"on_topic": bool, "question": str} or None. The returned question is only ever used for retrieval, and it is
        re-checked by the safety rules before that."""
        q, n1 = self._clean(turn, question)
        prev, n2 = self._clean(turn, previous)
        t0 = time.perf_counter()
        user = (f"Previous question: {prev}\n" if prev else "") + f"Latest message: {q}"
        raw = self.g.generate(_UNDERSTAND.format(lang=_LANG.get(turn.wlang, "Hindi in Devanagari script")), user,
                              max_tokens=300, temperature=0.0, json_mode=True)
        out = self._parse(raw)
        turn.log("gemini", "understand", ok=bool(out), scrubbed=n1 + n2, ms=int((time.perf_counter() - t0) * 1000),
                 on_topic=(out or {}).get("on_topic"))
        return out

    @staticmethod
    def _parse(raw: str) -> Optional[dict]:
        try:
            j = json.loads(_FENCE.sub("", raw or "").strip())
        except Exception:  # noqa: BLE001
            return None
        if not isinstance(j, dict) or not isinstance(j.get("on_topic"), bool):
            return None
        q = j.get("question")
        if not isinstance(q, str):
            return None
        q = re.sub(r"\s+", " ", q).strip()
        if not q or len(q) > 240 or "[" in q:
            return None
        kind = j.get("kind") if j.get("kind") in ("health", "greeting", "help", "thanks", "other") else None
        return {"on_topic": j["on_topic"], "question": q, "kind": kind}

    # ------------------------------------------------------------------ a yes/no answer the rules could not read
    def answer_kind(self, turn, asked: str) -> Optional[str]:
        """'yes' | 'no' | 'skip' | 'repeat' | None, for a reply to a question we asked ('हाँ जी बिल्कुल', 'ना बाबा', 'फिर से बोलो').
        'None' means the person said something else (a new question): the caller then treats it as a new request."""
        reply, n1 = self._clean(turn, turn.text)
        if not reply or len((reply or "").split()) > 14:
            return None
        asked, n2 = self._clean(turn, asked)
        t0 = time.perf_counter()
        raw = self.g.generate(_ANSWER_KIND, f"The assistant asked: {asked[:300]}\nThe person replied: {reply}", max_tokens=60, temperature=0.0, json_mode=True)
        try:
            a = json.loads(_FENCE.sub("", raw or "").strip()).get("answer")
        except Exception:  # noqa: BLE001
            a = None
        a = a if a in ("yes", "no", "skip", "stop", "repeat") else None
        turn.log("gemini", "answer_kind", answer=a or "other", scrubbed=n1 + n2, ms=int((time.perf_counter() - t0) * 1000))
        return a

    # ------------------------------------------------------------------ fallback
    def fallback_answer(self, turn, sources: List[str], profile_line: str) -> str:
        """An answer worded from the retrieved sources while AyurParam is unreachable ('' if Gemini cannot help)."""
        if not sources:
            return ""
        q, n = self._clean(turn, turn.wtext or turn.text)
        t0 = time.perf_counter()
        user = (f"Person: {profile_line}\n" if profile_line else "") + "Sources: " + " ".join(f"({i}) {s}" for i, s in enumerate(sources, 1)) + f"\nQuestion: {q}"
        text = self.g.generate(_FALLBACK.format(lang=_LANG.get(turn.wlang, "Hindi in Devanagari script")), user, max_tokens=400, temperature=0.1)
        text = re.sub(r"[*#`_]", "", text).replace("\n", " ").strip()
        turn.log("gemini", "fallback", ok=bool(text), scrubbed=n, ms=int((time.perf_counter() - t0) * 1000))
        return text

    # ------------------------------------------------------------------ polish
    def polish(self, turn, answer: str, sources: List[str]) -> Tuple[str, dict]:
        """(text to speak, report). The original answer comes back whenever Gemini is off, slow, or changes anything that matters."""
        rep = {"accepted": False}
        if time.perf_counter() - turn._t0 > 20:           # the person has waited long enough already
            rep["reason"] = "late"
            return answer, rep
        clean, n = self._clean(turn, answer)
        if n:
            rep["reason"] = "personal_data_in_answer"
            return answer, rep
        t0 = time.perf_counter()
        prompt = _POLISH.format(lang=_LANG.get(turn.wlang, "Hindi in Devanagari script"))
        if sources:
            # Scrubbed the same way the answer was: the passages are ours, but the belt-and-braces costs nothing.
            src = " ".join(s_ for s_ in list(sources)[:4] if s_)[:2000]
            if src:
                prompt += _POLISH_CONTEXT.format(src=src)
        budget = max(400, min(1200, int(len(clean) / 2) + 200))
        new = self.g.generate(prompt, clean, max_tokens=budget, temperature=0.3)
        new = re.sub(r"\s+", " ", new or "").strip().strip('"“”')
        rep["ms"] = int((time.perf_counter() - t0) * 1000)
        if not new:
            rep["reason"] = "no_reply"
            return answer, rep
        vocab = self.vocab_fn() if self.vocab_fn else None
        ok, why = rewrite_is_safe(answer, new, sources, turn.wlang, vocab, self.s.max_unknown)
        rep["accepted"], rep["reason"] = ok, why
        return (new if ok else answer), rep
