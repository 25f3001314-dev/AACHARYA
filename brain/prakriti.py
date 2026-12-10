"""
Prakriti self-assessment: question groups, scoring and the result label.

The questionnaire has 62 items (Kapha 23, Pitta 16, Vata 23). Three questions appear in two sections with the same
wording (complexion, irritability, sexual desire). They are asked once and the answer counts for both items, so a
person answers 59 questions, not 62.

Scoring follows the questionnaire: an item earns its points when the answer equals the keyed answer. Percentage of a
dosha = points / (printed maximum of that dosha) x 100. When a question is skipped, the points it could have earned are
taken out of that dosha's maximum, so skipping a question does not lower anyone's percentage. If less than three
quarters of any dosha's maximum was answered, the result is called incomplete.

Result: the highest percentage is the predominant dosha. Doshas within `tolerance` points of the top one are
reported together (dual or three-way) instead of forcing a single type, as the questionnaire itself instructs.
"""
import re
from dataclasses import dataclass
from typing import Dict, List

DOSHAS = ("vata", "pitta", "kapha")
_ORDER = {d: i for i, d in enumerate(DOSHAS)}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


@dataclass
class Group:
    gid: str               # id of the first item, e.g. "K4"
    item_ids: List[str]    # every item that this one question answers
    hi: str
    en: str
    sensitive: bool


class PrakritiTest:
    def __init__(self, data: dict):
        self.max: Dict[str, int] = {k: int(v) for k, v in data["max"].items()}
        self.items: Dict[str, dict] = {i["id"]: i for i in data["items"]}
        self.sensitive_note = data.get("sensitive_note_hi", "")
        self.groups: Dict[str, Group] = {}
        by_text: Dict[str, str] = {}
        for it in data["items"]:
            key = _norm(it["en"])
            if key in by_text:
                g = self.groups[by_text[key]]
                g.item_ids.append(it["id"])
                g.sensitive = g.sensitive or bool(it.get("sensitive"))
            else:
                by_text[key] = it["id"]
                self.groups[it["id"]] = Group(it["id"], [it["id"]], it["hi"], it["en"], bool(it.get("sensitive")))
        # ask personal questions last, so a person who skips them has already reached the end
        plain = [g.gid for g in self.groups.values() if not g.sensitive]
        private = [g.gid for g in self.groups.values() if g.sensitive]
        self.order: List[str] = plain + private
        # A vaidya testing this said plainly that there are too many questions, and sixty-two read aloud by a
        # keychain is a long sitting by anyone's measure. The short test is five questions per dosha, chosen as the
        # heaviest and least overlapping of each. Scoring already lowers the denominator for anything unanswered,
        # so a short test gives honest percentages over what was actually asked — it is simply less finely grained,
        # which is why the full test stays available for anybody who wants it.
        short_ids = {i["id"] for i in data["items"] if i.get("short")}
        self.short_order: List[str] = [g.gid for g in self.groups.values()
                                       if any(iid in short_ids for iid in g.item_ids)]

    @property
    def n_questions(self) -> int:
        return len(self.order)

    @property
    def n_short(self) -> int:
        return len(self.short_order)

    def order_for(self, short: bool) -> List[str]:
        return list(self.short_order) if short and self.short_order else list(self.order)

    def question(self, gid: str, lang: str = "hi") -> str:
        g = self.groups[gid]
        return g.hi if lang == "hi" else g.en

    # ------------------------------------------------------------------ scoring
    def score(self, answers: Dict[str, str], tolerance: float = 10.0, min_answered: float = 0.75,
              short: bool = False) -> dict:
        """`answers` maps a group id to 'yes', 'no' or 'skip'; a missing group counts as skipped."""
        got = {d: 0 for d in DOSHAS}
        skipped = {d: 0 for d in DOSHAS}
        for g in self.groups.values():
            a = answers.get(g.gid)
            for iid in g.item_ids:
                it = self.items[iid]
                if a not in ("yes", "no"):
                    skipped[it["dosha"]] += it["points"]
                elif a == it["keyed"]:
                    got[it["dosha"]] += it["points"]
        pct, answered = {}, {}
        for d in DOSHAS:
            denom = self.max[d] - skipped[d]
            answered[d] = round(denom / self.max[d], 3) if self.max[d] else 0.0
            pct[d] = round(100.0 * got[d] / denom, 1) if denom > 0 else 0.0
        if short:
            # Judge completeness against what the short test itself covers, not against the full questionnaire:
            # otherwise every short run would report itself unfinished.
            reach = {d: 0 for d in DOSHAS}
            for gid in self.short_order:
                for iid in self.groups[gid].item_ids:
                    it = self.items[iid]
                    reach[it["dosha"]] += it["points"]
            complete = all(self.max[d] - skipped[d] >= min_answered * reach[d] for d in DOSHAS if reach[d])
        else:
            complete = all(answered[d] >= min_answered for d in DOSHAS)
        label = label_from_pct(pct, tolerance) if complete else ""
        return {"points": got, "skipped_points": skipped, "pct": pct, "answered": answered,
                "complete": complete, "label": label,
                "inconclusive": complete and not label}


def label_from_pct(pct: Dict[str, float], tolerance: float = 10.0, floor: float = 25.0) -> str:
    """'vata', 'vata-pitta', 'tridosha' ... or '' when even the highest percentage is below `floor`."""
    ranked = sorted(DOSHAS, key=lambda d: (-pct[d], _ORDER[d]))
    top = pct[ranked[0]]
    if top < floor:
        return ""
    close = [d for d in ranked if top - pct[d] <= tolerance]
    if len(close) == 1:
        return close[0]
    if len(close) == 2:
        return "-".join(sorted(close, key=_ORDER.get))
    return "tridosha"
