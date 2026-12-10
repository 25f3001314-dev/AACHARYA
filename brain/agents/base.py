"""Shared types for the agents: the services they use, the state of one conversation turn, and the reply."""
import datetime as _dt
import time
import re

from dataclasses import dataclass, field
from typing import Any, List, Optional

# Conversation modes in which the next utterance is an answer to a question we asked
FLOW_MODES = ("onboard", "ptest", "symptom", "yoga")
_EPOCH = _dt.datetime(1970, 1, 1)


@dataclass
class Services:
    settings: Any
    content: Any            # brain.content.Content
    store: Any              # brain.store.Store
    retriever: Any          # brain.retrieval.HybridRetriever
    llm: Any                # object with generate(GenRequest) -> str
    sarvam: Any             # brain.sarvam.Sarvam
    ptest: Any              # brain.prakriti.PrakritiTest
    router: Any = None      # filled in by Brain, so that agents can ask "what does this text mean"
    kosha: Any = None       # brain.kosha.Kosha: the second source, consulted when our own corpus has no answer
    kosha_agent: Any = None
    roga: Any = None        # brain.roga.RogaBook: the third source, disease-level Charaka, asked when a disease is named
    roga_source: Any = None  # brain.roga.RogaSource: the Charaka chapters themselves, for "दिखाओ श्लोक"
    roga_agent: Any = None
    symptom: Any = None     # filled in by Brain, so a paused symptom check can be picked up again
    yoga: Any = None
    llm_guard: Any = None   # brain.agents.knowledge.LLMGuard
    enhancer: Any = None    # brain.enhance.Enhancer (Gemini: understand / fallback / polish), optional


@dataclass
class Turn:
    device_id: str
    raw: str
    lang_hint: Optional[str]
    now: _dt.datetime                      # local time (see Settings.tz_offset_min)
    profile: dict
    session: dict
    # understanding
    text: str = ""                         # cleaned text in the person's own language
    lang: str = "hi"                       # the person's language: hi / en / ta / te
    wlang: str = "hi"                      # working language of the agents: hi or en
    wtext: str = ""                        # the person's text in the working language
    # result
    reply: str = ""                        # in the working language, unless `native`
    native: bool = False                   # reply is already written in `lang` (safety messages)
    out_lang: str = "hi"                   # language of the final reply (what the speaker must use)
    kind: str = ""
    next: str = "idle"                     # "listen": the device should listen again straight away
    address: bool = False                  # start the reply with the person's name
    done: bool = False                     # a final reply exists; later steps are skipped
    citations: List[dict] = field(default_factory=list)
    trace: List[dict] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    _t0: float = field(default_factory=time.perf_counter)
    interp: Any = None                     # callable(turn) -> 'yes'|'no'|'skip'|'repeat'|None, set by Brain (Gemini reads a reply the rules could not)

    @property
    def ts(self) -> float:
        """Seconds since the epoch in local time. Only differences are used, so the zone does not matter."""
        return (self.now - _EPOCH).total_seconds()

    def log(self, agent: str, step: str, **detail):
        self.trace.append({"agent": agent, "step": step, "t_ms": int((time.perf_counter() - self._t0) * 1000), **detail})

    def say(self, text: str, kind: str = "", next: str = "idle", address: bool = False, native: bool = False):
        self.reply, self.kind, self.next, self.address, self.native = _no_echo(text), kind, next, address, native
        self.done = True

    def yesno(self) -> Optional[str]:
        from ..nlu import parse_yesno
        r = parse_yesno(self.text) or (parse_yesno(self.wtext) if self.wtext != self.text else None)
        if r is None and self.interp is not None:
            if "yn_gemini" not in self.meta:
                self.meta["yn_gemini"] = self.interp(self)        # asked at most once per turn
            r = self.meta["yn_gemini"]
        return r


def _no_echo(text: str) -> str:
    """The same sentence is never said twice in one answer.

    A reviewer was read the identical paragraph twice in a row in the rasa-and-vipaka answer. An answer is
    assembled from several places — a passage, a prefix, a reason line, a source line, sometimes a reworded copy
    from Gemini — and any two of them can carry the same sentence. Short sentences are left alone, because
    "डॉक्टर से मिलिए।" repeating is not the fault anyone noticed; a whole repeated sentence is.
    """
    if not text:
        return text
    kept, seen = [], set()
    for part in re.split(r"(?<=[।?!.])\s+", text):
        key = re.sub(r"[\s।?!.,;:—–\-]+", "", part)
        if len(key) > 25:
            if key in seen:
                continue
            seen.add(key)
        kept.append(part)
    return " ".join(kept).strip()


@dataclass
class Reply:
    text: str
    lang: str
    next: str = "idle"
    kind: str = ""
    mode: str = "idle"
    name: str = ""
    citations: List[dict] = field(default_factory=list)
    trace: List[dict] = field(default_factory=list)
    user_lang: str = "hi"
    user_text: str = ""

    def to_dict(self) -> dict:
        return {"text": self.text, "lang": self.lang, "next": self.next, "kind": self.kind, "mode": self.mode,
                "name": self.name, "citations": self.citations, "trace": self.trace, "user_lang": self.user_lang,
                "user_text": self.user_text}


class Agent:
    name = "agent"

    def __init__(self, svc: Services):
        self.svc = svc
        self.settings = svc.settings
        self.content = svc.content
