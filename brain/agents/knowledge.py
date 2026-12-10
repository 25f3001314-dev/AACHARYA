"""
Knowledge agent: retrieval-augmented answers (RAG) in three steps that are kept apart so each can be inspected:

  Retriever  finds the best passages (BM25 + character n-grams, optional dense vectors, boosted by the person's
             prakriti and the current season) and drops anything a vegetarian should not hear
  Generator  AyurParam (the fine-tuned model if available) answers from those passages, in the person's language
  Verifier   rejects the model's answer when it states a dose or a diagnosis, is in the wrong language, or is not
             supported by the passages; then the passage itself is spoken instead

Confidence tiers
  strong  the passages cover the question          -> a cited answer
  weak    partly related                           -> "no direct answer, but related information", cited as related
  none    nothing found                            -> a general answer if the question is about health, else a polite refusal
"""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as _Timeout
from typing import List, Optional, Tuple

from ..content import ritu_for
from ..grounding import grounding_report, has_mangled_word, unknown_share, vocabulary
from ..lexicon import canon_for, expand_query_tokens, has_domain_word
from ..llm import GenRequest, strip_leaks
from ..phrases import ph
from ..prompt import join_context, source_budget
from ..dravya import guarded as dravya_guarded, is_dravya, named as dravya_named
from ..retrieval import Hit, tier_for
from ..safety import detect_red_flag, has_nonveg, out_of_scope, output_problems, strip_unsafe_sentences
from ..textutil import extract_answer, sentences, words
from .base import FLOW_MODES, Agent, Turn

_WORK_HI = {
    "Charaka Samhita": "चरक संहिता", "Sushruta Samhita": "सुश्रुत संहिता", "Ashtanga Hridaya": "अष्टांग हृदय",
    "Traditional household practice": "पारंपरिक घरेलू उपाय", "Traditional yoga practice": "पारंपरिक योग अभ्यास",
    "Ayurvedic prakriti guidance (project summary)": "प्रकृति मार्गदर्शन", "Aacharya safety guidance (project)": "आचार्य सुरक्षा मार्गदर्शन",
}
_LOC_HI = {"Sutrasthana": "सूत्रस्थान", "Chikitsasthana": "चिकित्सास्थान", "Vimanasthana": "विमानस्थान", "Sharirasthana": "शारीरस्थान",
           "Nidanasthana": "निदानस्थान", "Indriyasthana": "इंद्रियस्थान", "Uttarasthana": "उत्तरस्थान", "Kalpasthana": "कल्पस्थान", "Siddhisthana": "सिद्धिस्थान",
           "Cikitsasthana": "चिकित्सास्थान", "Sutra Sthana": "सूत्रस्थान"}
_CLASSICAL = {"Charaka Samhita", "Sushruta Samhita", "Ashtanga Hridaya"}
_PERSONAL_TAGS = {"ahara", "dinacharya", "ritucharya", "diet", "nidra", "agni", "digestion"}
def spoken_source(p, lang: str) -> str:
    work = _WORK_HI.get(p.work, p.work) if lang == "hi" else p.work
    if p.work not in _CLASSICAL:
        return work
    loc = re.sub(r"\s*\(.*?\)", "", p.locator).strip()
    if lang == "hi":
        for en, hi in _LOC_HI.items():
            loc = loc.replace(en, hi)
        return f"{work}, {loc} (सार)"
    return f"{work}, {loc} (summary)"


def _letters(text: str) -> Tuple[int, int]:
    dev = sum(1 for ch in text if "ऀ" <= ch <= "ॿ")
    lat = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    return dev, lat


def _language_ok(text: str, wl: str) -> bool:
    dev, lat = _letters(text)
    if dev + lat < 6:
        return True
    return (dev >= lat) if wl == "hi" else (lat >= dev)


# Words that carry no information about the subject, so that "how much of this answer is new?" is not fooled by them.
_FILLER = set("क्या है हैं और या के का की में से को भी तो यह वह एक पर कि कैसे कौन कब कहाँ कृपया बताइए बताओ समझाइए इसके इसकी इसका होता "
              "होती होते चाहिए सकता सकती सकते लिए बारे अनुसार क्यों जाता जाती गया गई हो ही कुछ मेरा मेरी मेरे मुझे मैं आप".split())


def _meaning_words(text: str):
    return [w for w in words(text) if w not in _FILLER and len(w) > 2]


def says_nothing_new(answer: str, question: str, floor: int = 5) -> bool:
    """True when the "answer" is the question handed back. A model with no sources to work from often restates the
    question, sometimes turning it into a statement; that is not an answer and must never be served as one."""
    a = _meaning_words(answer)
    if len(a) < 4:
        return True
    asked = set(_meaning_words(question))
    new = [w for w in a if w not in asked]
    return len(new) < floor or len(new) / len(a) < 0.3


# "सप्ताह में दो दिन उपवास रखना मेरे लिए लाभदायक रहा है": a model repeating the person's example back as its own
# experience. Aacharya has no experiences, and the person's own words must not come back as advice.
_PERSONAL_CLAIM = re.compile(r"मेरे\s+लिए|मेरा\s+अनुभव|मेरे\s+अनुभव|मैंने\s+(?:भी\s+)?(?:यह|इसे|ऐसा)|मुझे\s+(?:इससे\s+)?(?:फ़ायदा|फायदा|लाभ)"
                             r"|in\s+my\s+experience|i\s+(?:have\s+)?(?:found|feel)\s+(?:it|this)", re.IGNORECASE)


def speaks_of_itself(text: str) -> bool:
    return bool(_PERSONAL_CLAIM.search(text or ""))


def drop_echoed_question(text: str, question: str) -> str:
    """A model that has said its short answer sometimes goes on to repeat the person's question. If the last sentence is a
    question made (mostly) of the words already in the question, it is dropped."""
    sents = sentences(text)
    if len(sents) > 1 and sents[-1].rstrip().endswith("?"):
        last = set(words(sents[-1]))
        asked = set(words(question or ""))
        if last and len(last & asked) / len(last) >= 0.6:
            return " ".join(sents[:-1])
    return text


class LLMGuard:
    """Calls the language model with a time limit, and stops calling it for a while after it fails (circuit breaker),
    so a sleeping Hugging Face Space cannot make every answer wait. The caller falls back to the passage itself."""

    def __init__(self, llm, deadline: float = 40.0, cool_down: float = 60.0):
        self.llm, self.deadline, self.cool_down = llm, deadline, cool_down
        self.down_until = 0.0
        self.last_error = ""
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="llm")
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        return getattr(self.llm, "name", "llm")

    @property
    def is_model(self) -> bool:
        return self.name != "extractive"

    def generate(self, req: GenRequest) -> Tuple[str, str]:
        """(text, status) with status 'ok', 'skipped' (circuit open or no model), 'timeout' or 'error'."""
        if not self.is_model:
            return "", "skipped"
        if time.monotonic() < self.down_until:
            return "", "skipped"
        fut = self._pool.submit(self.llm.generate, req)
        try:
            return (fut.result(timeout=self.deadline) or ""), "ok"
        except _Timeout:
            self._trip("timeout after %.0fs" % self.deadline)
            return "", "timeout"
        except Exception as e:  # noqa: BLE001 - network, quota, bad response
            self._trip(f"{type(e).__name__}: {e}")
            return "", "error"

    def _trip(self, why: str):
        with self._lock:
            self.down_until = time.monotonic() + self.cool_down
            self.last_error = why
        print(f"[llm] {why}; using passages directly for {self.cool_down:.0f}s")


_DOCTOR_MARK = ("डॉक्टर", "वैद्य", "अस्पताल", "112", "108", "doctor", "hospital", "emergency")
_CONTENT_MARK = ("दोष", "वात", "पित्त", "कफ", "अग्नि", "आहार", "पथ्य", "उपाय", "चरक", "संहिता", "आयुर्वेद",
                 "dosha", "vata", "pitta", "kapha", "charaka", "ayurveda", "remedy")


def _is_a_doctor_redirect(answer: str) -> bool:
    """True when the reply is only sending the person to a doctor, with no claim of its own to source."""
    low = (answer or "").lower()
    return any(w in low for w in _DOCTOR_MARK) and not any(w in low for w in _CONTENT_MARK)


class KnowledgeAgent(Agent):
    name = "knowledge"

    # ------------------------------------------------------------------ the three steps
    def retrieve(self, turn: Turn, flow_hint: Optional[str] = None) -> Tuple[List[Hit], str, dict]:
        wl, prof = turn.wlang, turn.profile
        boost = list(self.content.prakriti_parts(prof.get("prakriti", ""))) + [ritu_for(turn.now.date())["key"]]
        if flow_hint:
            boost.append(flow_hint)
        query = self._with_current_season(turn, turn.wtext or turn.text)
        asked_flows = {f[0] for f in self.svc.router.flow_hits(f"{turn.text} {turn.wtext}")}
        if flow_hint:
            asked_flows.add(flow_hint)
        hits = self.svc.retriever.search(query, k=self.settings.top_k + 3, boost_tags=boost, asked_flows=asked_flows)
        dropped = 0
        # Same rule as the output filter: a vegetarian is never *offered* meat or fish, but a vegetarian who asks
        # about one is answered. Dropping the passage here is what made "क्या दूध और मछली साथ खाना गलत है" come back
        # with a general note on food combinations that never mentioned fish.
        asked_about_it = has_nonveg(turn.text) or (turn.wtext != turn.text and has_nonveg(turn.wtext))
        if prof.get("diet") == "veg" and not asked_about_it:
            kept = [h for h in hits if "nonveg" not in h.passage.tags and not has_nonveg(h.passage.text_for(wl))]
            dropped = len(hits) - len(kept)
            hits = kept
        hits = hits[: self.settings.top_k]
        best = hits[0] if hits else None
        cov = best.coverage if best else 0.0
        tier = tier_for(best, self.settings.strong_coverage, self.settings.min_coverage)
        info = {"tier": tier, "coverage": round(cov, 2), "anchored": bool(best and best.anchored), "diet_dropped": dropped,
                "flows": sorted(asked_flows),
                "hits": [{"id": h.passage.id, "score": round(h.score, 3), "coverage": round(h.coverage, 2)} for h in hits]}
        return hits, tier, info

    # "इस मौसम में क्या खाना चाहिए", "what should I eat right now": the person means the season it is today.
    _THIS_SEASON = ("इस मौसम", "इस ऋतु", "इस समय", "अभी के मौसम", "आजकल", "इन दिनों", "आज के मौसम", "मौसम के हिसाब", "मौसम के अनुसार", "मौसम के मुताबिक",
                    "इस सीज़न", "इस सीजन", "this season", "this time of year", "right now", "these days", "at the moment", "current season",
                    "according to the season", "for this weather", "in this weather")

    def _with_current_season(self, turn: Turn, query: str) -> str:
        q = (query or "").lower()
        if not any(p in q for p in self._THIS_SEASON):
            return query
        r = ritu_for(turn.now.date())
        turn.log("retriever", "season_added", ritu=r["key"])
        return f"{query} {r['hi']} {r['key']} {r['en'].split(' (')[0]}"

    def generate(self, turn: Turn, hits: List[Hit], tier: str) -> Tuple[str, str, List[str]]:
        wl = turn.wlang
        used = [h.passage for h in hits] if tier in ("strong", "weak") else []
        sources = source_budget([p.text_for(wl) for p in used])
        ctx = join_context(self.content.profile_context(turn.profile, turn.now, wl), sources)
        req = GenRequest(question=turn.wtext or turn.text, context=ctx, sources=sources, lang=wl, max_new_tokens=160)
        t0 = time.perf_counter()
        text, status = self.svc.llm_guard.generate(req)
        turn.log("generator", "llm", backend=self.svc.llm_guard.name, status=status, ms=int((time.perf_counter() - t0) * 1000),
                 sources=len(sources))
        text = strip_leaks(text)
        enh = self.svc.enhancer
        if status != "ok" and sources and self.svc.llm_guard.is_model and enh and enh.active("fallback"):
            alt = strip_leaks(enh.fallback_answer(turn, sources, self.content.profile_context(turn.profile, turn.now, wl)))
            if alt:
                turn.meta["generator"] = "gemini-fallback"
                text, status = alt, "ok"
        return text, status, sources

    def verify(self, turn: Turn, text: str, sources: List[str], tier: str) -> Tuple[str, dict]:
        """Returns (answer or '' if it must be replaced by the passage, report)."""
        wl = turn.wlang
        rep = {"checked": bool(text)}
        if not text or len(text) < 8:
            rep["reason"] = "empty"
            return "", rep
        if not _language_ok(text, wl):
            rep["reason"] = "wrong_language"
            return "", rep
        asked = getattr(turn, "wtext", "") or getattr(turn, "text", "")
        if asked and says_nothing_new(text, asked):
            rep["reason"] = "echoes_question"
            return "", rep
        if speaks_of_itself(text):
            rep["reason"] = "personal_claim"
            return "", rep
        problems = output_problems(text)
        if problems:
            clean, n = strip_unsafe_sentences(text)
            rep["stripped"] = n
            rep["problems"] = problems
            text = clean
            if len(text) < 8:
                rep["reason"] = "unsafe"
                return "", rep
        if sources:
            g = grounding_report(text, sources, threshold=self.settings.min_grounding)
            rep["grounding"] = g["score"]
            if g["score"] < self.settings.min_grounding:
                rep["reason"] = "not_grounded"
                return "", rep
            if has_mangled_word(text, sources, self._vocab()):
                rep["reason"] = "garbled"
                return "", rep
            u = unknown_share(text, sources, self._vocab())
            rep["unknown"] = round(u, 3)
            if u > self.settings.max_unknown:
                rep["reason"] = "garbled"
                return "", rep
        text = drop_echoed_question(text, f"{getattr(turn, 'text', '')} {getattr(turn, 'wtext', '')}")
        sents = sentences(text)
        if len(sents) > 4:
            text = " ".join(sents[:4])
        return text, rep

    def _vocab(self):
        """The words our own texts are made of, built once."""
        if not hasattr(self, "_vocab_cache"):
            texts = []
            for p in self.svc.retriever.passages:
                texts += [p.text_for("hi"), p.text_for("en")]

            def walk(o):
                if isinstance(o, str):
                    texts.append(o)
                elif isinstance(o, dict):
                    for v in o.values():
                        walk(v)
                elif isinstance(o, (list, tuple)):
                    for v in o:
                        walk(v)
            for attr in ("flows", "yoga", "prakriti_labels"):
                walk(getattr(self.content, attr, {}))
            self._vocab_cache = vocabulary(texts)
        return self._vocab_cache

    # ------------------------------------------------------------------ the whole answer
    def in_scope(self, turn: Turn) -> bool:
        both = f"{turn.text} {turn.wtext}"
        toks = words(both)
        if has_domain_word(toks) or len(expand_query_tokens(toks)) > len(toks):
            return True
        low = both.lower()
        if any(w in low for w in self.svc.router.SOURCE_WORDS):     # "चरक संहिता में क्या कहा है" is our own subject
            return True
        if is_dravya(both):                                         # "हरीतकी के बारे में बताइए": Dravyaguna is ours
            return True
        return bool(self.svc.router.flow_hits(both))

    @staticmethod
    def _extract(passage, wl: str, limit: int = 260) -> str:
        # Answers are read aloud on the keychain, and a passage's "when to see a doctor" sentence is always kept on
        # top of this, so the body of the answer is kept short enough that the whole thing stays listenable.
        #
        # A remedy passage is the exception. Its sentences are the measures themselves — sip warm water, gargle,
        # take steam, keep the chest covered — and three sentences of 260 characters left a person with one of
        # them. One measure out of four reads as a thin answer and is a thin answer. These passages are already
        # written as short, separate lines, so they are given room for four.
        if getattr(passage, "kind", "") == "remedy":
            return extract_answer(passage.text_for(wl), limit=max(limit, 420), max_sentences=5)
        return extract_answer(passage.text_for(wl), limit=limit, max_sentences=3)

    def answer(self, turn: Turn, flow_hint: Optional[str] = None):
        wl = turn.wlang
        hits, tier, info = self.retrieve(turn, flow_hint)
        turn.log("retriever", "search", mode=self.svc.retriever.mode, **info)
        hits, tier = self._understood(turn, flow_hint, hits, tier)
        if turn.done:                                   # Gemini recognised small talk (what can you do, thanks) that the word lists missed
            return
        # A poison or a metal-mineral preparation is answered as what it is, before any passage is weighed. This
        # sits above the disease layer and above the scope rule, because it is the one answer that must not depend
        # on whether the corpus happens to hold something.
        group = dravya_guarded(f"{turn.text} {turn.wtext}")
        if group:
            turn.log(self.name, "dravya_guarded", group=group, drug=dravya_named(f"{turn.text} {turn.wtext}") or "")
            return turn.say(ph("dravya_visha" if group == "visha" else "dravya_rasa", wl), kind="refusal_safety")

        named = self._disease_first(turn, flow_hint)    # the illness called by its name: Charaka's chapter answers it
        if named:
            return self._speak(turn, named, "answer_roga")
        if tier == "none" and not self.in_scope(turn):
            disease = self._disease_answer(turn, tier)     # "प्रमेह में क्या खाएँ" — Charaka has a chapter on it
            if disease:
                return self._speak(turn, disease, "answer_roga")
            second = self._second_opinion(turn, tier)      # "स्रोतस् क्या है" is our subject, just not our corpus
            if second:
                return turn.say(" ".join([second, ph("kosha_unverified", wl)]), kind="answer_kosha")
            if is_dravya(f"{turn.text} {turn.wtext}"):
                # A classical single drug is our subject even when no passage covers it. Saying so is honest;
                # "outside my subject" was not.
                turn.log(self.name, "dravya_no_passage", drug=dravya_named(f"{turn.text} {turn.wtext}") or "")
                return turn.say(ph("dravya_unknown", wl), kind="answer_general")
            turn.log(self.name, "refuse", reason="out_of_scope")
            return turn.say(ph("out_of_scope", wl), kind="refusal_scope")

        text, status, sources = self.generate(turn, hits, tier)
        answer, rep = self.verify(turn, text, sources, tier)
        turn.log("verifier", "check", tier=tier, **rep)
        extractive = False
        if not answer:
            if hits and tier in ("strong", "weak"):
                answer, extractive = self._extract(hits[0].passage, wl), True
            elif tier == "none" and status == "ok" and text and rep.get("reason") in (None, "not_grounded") and not output_problems(text):
                answer = text                      # general knowledge from the model, no passage to ground it on
            else:
                # Our own corpus has nothing. Before saying so, ask the disease layer and then the second source.
                disease = self._disease_answer(turn, tier)
                if disease:
                    return self._speak(turn, disease, "answer_roga")
                second = self._second_opinion(turn, tier)
                if second:
                    return turn.say(" ".join([ph("kosha_prefix", wl), second, ph("kosha_unverified", wl)]),
                                    kind="answer_kosha")
                if is_dravya(f"{turn.text} {turn.wtext}"):
                    # One named classical drug, and nothing of ours covers it. The person hears which gap this is.
                    turn.log(self.name, "dravya_no_passage", drug=dravya_named(f"{turn.text} {turn.wtext}") or "")
                    return turn.say(ph("dravya_unknown", wl), kind="answer_general")
                return turn.say(ph("dont_know", wl), kind="answer_general")

        enh = self.svc.enhancer
        if answer and enh and enh.active("polish") and turn.meta.get("generator") != "gemini-fallback":
            answer, prep = enh.polish(turn, answer, sources)
            turn.log("gemini", "polish", **prep)

        used = [h.passage for h in hits] if tier in ("strong", "weak") else []
        for h in hits if used else []:
            c = h.passage.citation()
            c.update(score=round(h.score, 3), coverage=round(h.coverage, 2))
            turn.citations.append(c)

        parts = []
        if tier == "weak":
            parts.append(ph("weak_prefix", wl))
        elif tier == "none" and not _is_a_doctor_redirect(answer):
            # "I have no direct source for this, but in general: these symptoms could be serious, see a doctor" —
            # the hedge is not only noise there, it undercuts the one instruction that matters. Telling somebody to
            # see a doctor is not a knowledge claim and needs no source.
            parts.append(ph("general_prefix", wl))
        parts.append(answer)
        if tier == "strong":
            # The answer stands on its own, so only the one line a person with a long illness is really after: why
            # this is the advice at all.
            why = self._why_line(turn, answer)
            if why:
                parts.append(why)
        else:
            # Our corpus only half-answered it. If the person named an illness, Charaka's chapter on it is the better
            # second voice; otherwise the Kosha may hold the principle behind the question. Either way, each part
            # says where it came from.
            disease = self._disease_answer(turn, tier)
            if disease:
                parts.append(disease)
            else:
                second = self._second_opinion(turn, tier)
                if second:
                    parts.append(ph("both_sources", wl))
                    parts.append(second)
                    parts.append(ph("kosha_unverified", wl))
        tip = self._prakriti_tip(turn, used, answer)
        if tip:
            parts.append(tip)
        if used:
            seen, srcs = set(), []
            for p in used[:2]:
                s = spoken_source(p, wl)
                if s not in seen:
                    seen.add(s)
                    srcs.append(s)
            label = ph("source_label" if tier == "strong" else "related_source_label", wl)
            parts.append(label + " " + "; ".join(srcs) + ("।" if wl == "hi" else "."))
        kind = {"strong": "answer", "weak": "answer_weak", "none": "answer_general"}[tier]
        turn.say(" ".join(parts), kind=kind)
        turn.meta["extractive"] = extractive
        turn.session["last_q"] = (turn.wtext or turn.text or "")[:200]       # for "और सुबह?"-type follow-ups

    def _understood(self, turn: Turn, flow_hint, hits, tier):
        """Gemini may turn a short follow-up into a full question, or recognise a health question that the word lists missed.
        Its question is used only for searching, and only after the safety rules have looked at it too."""
        enh = self.svc.enhancer
        if not (enh and enh.active("understand")) or self.in_scope(turn):
            return hits, tier
        last = turn.session.get("last_q", "")
        follow = bool(last) and len(words(turn.wtext or turn.text)) <= 4
        if tier == "strong" and not follow:
            return hits, tier
        u = enh.understand(turn, turn.wtext or turn.text, last if follow else "")
        if u and u.get("kind") in ("help", "thanks", "greeting") and tier != "strong":
            key = {"help": "help", "thanks": "thanks", "greeting": "how_help"}[u["kind"]]
            turn.say(ph(key, turn.wlang), kind="help" if key == "help" else "smalltalk", next="listen" if key == "how_help" else "idle")
            return hits, tier
        if not u or not u["on_topic"]:
            return hits, tier
        q = u["question"]
        if detect_red_flag(q) or out_of_scope(q):
            turn.log(self.name, "understand_rejected", reason="safety")
            return hits, tier
        # A short message is sent to Gemini together with the previous question so that "और इसके बाद" can be made
        # into a whole question. The risk is the opposite mistake: for a message whose words Gemini does not know
        # — "वत्सनाभ/हिंगुलेश्वर" — it can hand back the previous question instead, and the person is then read the
        # previous answer a second time. A reviewer saw exactly that. So the rewrite has to still be about what
        # they just said: at least one of their own content words must survive in it.
        mine = [w for w in words(turn.wtext or turn.text) if len(w) > 2]
        if mine and not any(w in q.lower() for w in (m.lower() for m in mine)):
            turn.log(self.name, "understand_rejected", reason="lost_the_question")
            return hits, tier
        turn.meta["asked_as"] = turn.wtext
        turn.wtext = q
        hits2, tier2, info2 = self.retrieve(turn, flow_hint)
        turn.log("retriever", "search_again", mode=self.svc.retriever.mode, **info2)
        return hits2, tier2

    def _speak(self, turn: Turn, text: str, kind: str):
        """Say something, letting Gemini word it for the ear first.

        The disease and Kosha answers are assembled from fields and phrases, which reads correctly but sounds like a
        form being filled in. They are read aloud on a keychain, so they go through the same rewording as any other
        answer — and through the same guard, which rejects the rewording outright if a number, a negation, a warning
        or a chapter name has moved."""
        enh = self.svc.enhancer
        if text and enh and enh.active("polish"):
            text, prep = enh.polish(turn, text, [])
            turn.log("gemini", "polish", kind=kind, **prep)
        return turn.say(text, kind=kind)

    def _disease_first(self, turn: Turn, flow_hint: Optional[str]) -> str:
        """The disease layer's answer, taken *before* the corpus is allowed to speak.

        This is the one place where another source outranks Aacharya's own corpus, and it is deliberate. When somebody
        calls an illness by its name — "ग्रहणी दोष क्या है", "तमक श्वास के लक्षण", "प्रमेह में क्या खाऊँ" — the corpus
        tends to return a definition, or a passage that merely shares a word, while Charaka has a whole chapter on
        exactly that question, in exactly the order the person is asking in. Only the five illnesses with a chapter
        behind them qualify, and only when the name itself is used; a complaint in ordinary words
        ("नींद नहीं आती") still goes to the corpus, which is written for it.

        Nothing here touches safety: emergencies, dose questions and unsafe beliefs are decided before any agent runs.
        A conversation already inside a symptom or yoga flow is left alone, because the person is answering a question
        we asked rather than starting a new one — note that this is the session's mode, not the router's flow hint,
        which is merely the complaint this sentence looks like."""
        if turn.session.get("mode") in FLOW_MODES:
            return ""
        if out_of_scope(f"{turn.text} {turn.wtext}"):
            # "प्रमेह में इसकी कितनी मात्रा लूँ" names an illness we hold a chapter for, and is still a dose question.
            # This layer is allowed to outrank the corpus; it is never allowed to outrank a refusal.
            return ""
        agent = getattr(self.svc, "roga_agent", None)
        if not agent or not agent.available():
            return ""
        roga = agent.look_up(turn, named_only=True)
        if not roga:
            return ""
        if not self._illness_is_the_subject(turn):
            return ""
        return agent.answer_for(turn, roga)

    @staticmethod
    def _illness_is_the_subject(turn: Turn) -> bool:
        """Naming an illness is not the same as asking about it.

        "ग्रहणी दोष क्या है" is a question about an illness. A long, multi-part question that happens to mention sleep
        or digestion on its way to asking something else is not, and answering it with a chapter summary is worse than
        useless — it answers a question nobody asked. So the disease layer only takes over a short question: the
        illness has to be what the sentence is about, not a word inside it."""
        text = (turn.text or turn.wtext or "").strip()
        if len(sentences(text)) > 2:
            return False
        return len(words(text)) <= 14

    def _disease_answer(self, turn: Turn, tier: str) -> str:
        """The disease-level answer, when the person named one of the illnesses Aacharya holds a Charaka chapter for.

        It is asked before the Kosha, because somebody who says "मुझे प्रमेह है, क्या करूँ" is asking about their
        illness and not about a classical concept. It is not asked when our own corpus answered squarely, so a
        chapter summary never arrives on top of an answer that was already right.

        Unlike the corpus and the Kosha, this one is only consulted when the disease is *named*. First-person wording
        is welcome here — "my sugar", "मेरा दमा" — because the illness is exactly what such a person means."""
        agent = getattr(self.svc, "roga_agent", None)
        if tier == "strong" or not agent or not agent.available():
            return ""
        if not self._illness_is_the_subject(turn):
            return ""
        roga = agent.look_up(turn, named_only=True)
        if not roga:
            return ""
        return agent.answer_for(turn, roga)

    def _why_line(self, turn: Turn, answer: str) -> str:
        """One sentence on why the advice for a named illness is what it is, to sit under an answer that already
        stands on its own. This is the whole point of holding the Charaka chapters: a person who has lived with an
        illness for years has been told what to do many times and never told why."""
        agent = getattr(self.svc, "roga_agent", None)
        if not answer or not agent or not agent.available():
            return ""
        if not self._illness_is_the_subject(turn):
            return ""
        roga = agent.look_up(turn)      # loose wording is welcome here: one sentence of context, not an answer
        if not roga:
            return ""
        line = agent.why_line(turn, roga)
        if not line:
            return ""
        return " ".join([ph("roga_why", turn.wlang), line])

    def _second_opinion(self, turn: Turn, tier: str) -> str:
        """What the second source says about this question, or "" — asked only when our own corpus fell short, so a
        principle is never repeated next to an answer that already covers it.

        It is also not asked when somebody is talking about themselves ("मैं गर्भवती हूँ, क्या खाऊँ"): a scholarly
        definition of the embryo is not what that person needs, and our own safety wording is."""
        agent = self.svc.kosha_agent
        if tier == "strong" or not agent or not agent.available():
            return ""
        both = f"{turn.text} {turn.wtext}"
        if self.svc.router.first_person(both) and not self.svc.kosha._named_in(both):
            return ""
        found = agent.look_up(turn, k=1)
        if not found:
            return ""
        return agent.say_it(turn, found)

    def _prakriti_tip(self, turn: Turn, used, answer: str) -> str:
        label = turn.profile.get("prakriti")
        if not label or not used:
            return ""
        if not any(set(p.tags) & _PERSONAL_TAGS for p in used):
            return ""
        info = self.content.prakriti_labels.get(label)
        if not info:
            return ""
        wl = turn.wlang
        tips = info["do"][wl]
        if not tips:
            return ""
        tip = tips[sum(map(ord, turn.text or "")) % len(tips)]
        if tip[:20] in answer:
            return ""
        return ph("prakriti_tip", wl, label=self.content.prakriti_name(label, wl)) + " " + tip
