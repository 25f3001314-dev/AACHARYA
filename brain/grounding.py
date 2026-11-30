"""
Grounding check: is each sentence of the answer supported by the retrieved passages?

This is a simple, explainable lexical check (share of the sentence's content words, after mapping known
Ayurvedic terms to one canonical form, that also appear in the passages). It is deliberately conservative:
when an answer cannot be tied back to a source we show the source text itself instead.
It is a safety net, not a proof of clinical correctness.
"""
from typing import List

from .lexicon import canon_for
from .retrieval import content_tokens
from .textutil import sentences


def _concepts(text: str) -> set:
    return set(canon_for(t) or t for t in content_tokens(text))


def grounding_report(answer: str, passages_text: List[str], threshold: float = 0.45) -> dict:
    """Returns {score, supported, per_sentence: [(sentence, support)]}. score = mean support of the sentences."""
    source = set()
    for t in passages_text:
        source |= _concepts(t)
    per = []
    for s in sentences(answer):
        c = _concepts(s)
        if not c:
            continue
        per.append((s, len(c & source) / len(c)))
    if not per:
        return {"score": 0.0, "supported": False, "per_sentence": []}
    score = sum(v for _, v in per) / len(per)
    return {"score": round(score, 3), "supported": score >= threshold, "per_sentence": per}
