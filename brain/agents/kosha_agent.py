"""
The second-opinion agent.

Aacharya's own corpus answers first, because it is written for a person at home and carries this product's safety
wording. When that corpus has no direct answer — the scholarly questions, "स्रोतस् क्या है", "निदान पंचक क्या है",
"रस और विपाक में क्या अंतर है" — this agent asks the second source (brain/kosha.py) and reports what it says, always
naming it.

What it does NOT do: it never gives a dose, never overrides a safety decision (those are made before any agent runs),
and never replaces an answer the corpus could give. It adds a second voice; the conclusion step below decides what the
person actually hears.
"""
from typing import List, Optional, Tuple

from ..kosha import Principle
from ..phrases import ph
from .base import Agent, Turn


class KoshaAgent(Agent):
    name = "kosha"

    @property
    def kosha(self):
        return self.svc.kosha

    def available(self) -> bool:
        return bool(self.kosha and len(self.kosha))

    def look_up(self, turn: Turn, k: int = 2) -> List[Tuple[Principle, float]]:
        if not self.available():
            return []
        query = turn.wtext or turn.text
        found = self.kosha.search(query, k=k)
        turn.log(self.name, "search", found=[p.name for p, _ in found],
                 coverage=[round(c, 2) for _, c in found])
        return found

    def say_it(self, turn: Turn, found: List[Tuple[Principle, float]], prefix: str = "") -> str:
        """What the person hears, in their language, with the source named."""
        wl = turn.wlang
        parts = []
        for p, _ in found[:2]:
            parts.append(self.describe(p, wl))
            turn.citations.append(p.citation())
        if not parts:
            return ""
        body = " ".join(parts)
        return f"{prefix} {body}".strip() if prefix else body

    @staticmethod
    def describe(p: Principle, wl: str, with_verse: bool = False) -> str:
        """One principle in words. Hindi where we have written it; otherwise the name and the English explanation,
        which is said to be English rather than passed off as a translation."""
        bits = []
        if wl == "hi":
            title = f"{p.name_hi} ({p.name})" if p.name_hi else p.name
            if p.hindi:
                bits.append(f"{title}: {p.hindi}")
            else:
                bits.append(f"{title}: इस सिद्धांत का विवरण मेरे पास अंग्रेज़ी में है — {_short(p.explanation)}")
        else:
            bits.append(f"{p.name}: {_short(p.explanation)}")
        if with_verse and p.has_verse:
            bits.append(f"श्लोक: {p.shloka} {p.reference}" if wl == "hi" else f"Verse: {p.shloka} {p.reference}")
        return " ".join(bits)

    # ------------------------------------------------------------------ the verse behind a principle
    def verse_for(self, turn: Turn) -> Optional[Principle]:
        """The principle whose verse was asked for, if the second source holds one."""
        for p, _ in self.look_up(turn, k=3):
            if p.has_verse:
                return p
        return None

    def give_verse(self, turn: Turn, p: Principle):
        wl = turn.wlang
        turn.citations.append(p.citation())
        turn.say(" ".join([self.describe(p, wl, with_verse=True), ph("kosha_unverified", wl)]), kind="answer_kosha")
        turn.log(self.name, "verse", principle=p.name, reference=p.reference)


def _short(text: str, limit: int = 300) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    stop = max(cut.rfind(". "), cut.rfind("। "))
    return (cut[:stop + 1] if stop > 80 else cut).strip()
