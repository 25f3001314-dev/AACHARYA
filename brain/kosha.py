"""
The second source: Siddhanta Kosha, 162 classical Ayurvedic principles with their Sanskrit verses.

It is somebody else's dataset (Sparsh Varshney, CC BY 4.0; see data/kosha/SOURCE.md) and it is kept apart from
Aacharya's own corpus on purpose:

  * Aacharya's corpus answers first. It is written for a person at home, in Hindi, and it carries the safety wording
    this product needs.
  * The Kosha is asked only when the corpus has no direct answer, and whenever somebody asks for the verse behind a
    principle. It is scholarly rather than practical ("Dosha-Dushya Sammurchana", "Khale Kapota Nyaya"), which is
    exactly what the corpus lacks.
  * Every answer taken from it says where it came from. That is both the licence's condition and the honest thing to
    do, because these verses have not been checked against the printed texts by anyone here.

The Hindi of a principle is Aacharya's own: a short line written here for the concepts people actually ask about, and
for the rest the Sanskrit verse with its reference, which needs no translation, plus the English explanation.
"""
import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .retrieval import BM25Index, Passage
from .textutil import words

ATTRIBUTION = "Siddhanta Kosha (Sparsh Varshney, CC BY 4.0)"
NOT_A_VERSE = ("concept described", "analogy-based", "history", "a list of", "the collection method",
               "concept synthesized", "concept explained", "concept described contextually")
_NAME = re.compile(r"^(?P<en>[^(]+?)\s*\((?P<hi>[^)]+)\)\s*$")
_DEV = re.compile(r"[ऀ-ॿ]")


@dataclass
class Principle:
    name: str                      # "Ama"
    name_hi: str                   # "आम"
    category: str
    shloka: str
    reference: str                 # "(Ashtanga Hrudayam, Sutrasthana 13/25)"
    explanation: str
    clinical: str
    hindi: str = ""                # Aacharya's own one-line Hindi, where it has been written
    tags: List[str] = field(default_factory=list)

    @property
    def has_verse(self) -> bool:
        low = self.shloka.lower()
        return bool(_DEV.search(self.shloka)) and not any(p in low for p in NOT_A_VERSE)

    @property
    def id(self) -> str:
        return "kosha-" + re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")

    def citation(self) -> dict:
        return {"id": self.id, "work": ATTRIBUTION, "locator": self.reference.strip("() "),
                "kind": "kosha", "license": "CC BY 4.0", "verified": False,
                "url": "https://github.com/sciencewithsaucee-sudo/Siddhanta-Kosha"}

    def passage(self) -> Passage:
        """A Passage so that the ordinary search machinery can look through the Kosha too."""
        return Passage(id=self.id, text=f"{self.name}. {self.explanation} {self.clinical}",
                       text_hi=self.hindi or "", work=ATTRIBUTION, locator=self.reference.strip("() "),
                       kind="kosha", tags=[self.category.lower().replace(" ", "_")] + self.tags,
                       keywords=[self.name, self.name_hi] + self.tags,
                       license="CC BY 4.0", verified=False,
                       url="https://github.com/sciencewithsaucee-sudo/Siddhanta-Kosha")


_WORD_EDGE = r"(?:^|[^\w\u0900-\u097F])"


def _whole_word(name: str, text: str) -> bool:
    pat = _WORD_EDGE + re.escape(name) + r"(?:$|[^\w\u0900-\u097F])"
    return bool(re.search(pat, text, re.IGNORECASE))


def _split_name(raw: str):
    m = _NAME.match(raw or "")
    if not m:
        return (raw or "").strip(), ""
    en, hi = m.group("en").strip(), m.group("hi").strip()
    return (en, hi) if _DEV.search(hi) else (raw.strip(), "")


def load_kosha(path: str, hindi: Optional[Dict[str, str]] = None) -> List[Principle]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    hindi = hindi or {}
    out = []
    for item in raw:
        name, name_hi = _split_name(item.get("name", ""))
        if not name:
            continue
        p = Principle(name=name, name_hi=name_hi, category=item.get("category", ""),
                      shloka=(item.get("shloka") or "").strip(), reference=(item.get("shloka_ref") or "").strip(),
                      explanation=(item.get("explanation") or "").strip(),
                      clinical=(item.get("clinical_importance") or "").strip())
        p.tags = sorted({w for w in words(f"{name} {name_hi}") if len(w) > 2})
        p.hindi = hindi.get(p.id, "")
        out.append(p)
    return out


class Kosha:
    """Search over the second source. Separate index, separate citations, asked separately."""

    def __init__(self, principles: List[Principle]):
        self.principles = principles
        self.by_id = {p.id: p for p in principles}
        self.passages = [p.passage() for p in principles]
        self.index = BM25Index(self.passages) if self.passages else None

    def __len__(self):
        return len(self.principles)

    def search(self, query: str, k: int = 2, min_coverage: float = 0.34):
        """(principle, coverage) pairs, best first. Anchoring matters more here than elsewhere: these entries are
        short and share a lot of vocabulary, so a passing word must not drag one in."""
        if not self.index:
            return []
        out = []
        for hit in self.index.search(query, k=k + 3):
            if not hit.anchored or hit.coverage < min_coverage:
                continue
            p = self.by_id.get(hit.passage.id)
            if p:
                out.append((p, hit.coverage))
        named = self._named_in(query)
        if named:
            # "what is ojas" must bring Ojas, not the entry on Prana that happens to mention it.
            out = [(p, c) for p, c in out if p.id == named.id] + [(p, c) for p, c in out if p.id != named.id]
            if not out or out[0][0].id != named.id:
                out = [(named, 1.0)] + out
        return out[:k]

    def _named_in(self, query: str) -> Optional[Principle]:
        """A principle the question names outright, in English or Devanagari."""
        text = re.sub(r"\s+", " ", (query or "")).strip()
        best = None
        for p in self.principles:
            for name in (p.name, p.name_hi):
                # whole word only: "गर्भवती हूँ" is not a question about "गर्भ", and "Rasayana" is not "Rasa"
                if not name or len(name) < 3 or not _whole_word(name, text):
                    continue
                if best is None or len(name) > len(best[1]):
                    best = (p, name)
        return best[0] if best else None

    def find(self, name: str) -> Optional[Principle]:
        key = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
        return self.by_id.get("kosha-" + key)
