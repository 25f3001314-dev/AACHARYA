"""
Grounding check: is each sentence of the answer supported by the retrieved passages?

This is a simple, explainable lexical check (share of the sentence's content words, after mapping known
Ayurvedic terms to one canonical form, that also appear in the passages). It is deliberately conservative:
when an answer cannot be tied back to a source we show the source text itself instead.
It is a safety net, not a proof of clinical correctness.
"""
from typing import Iterable, List, Set

from .lexicon import canon_for
from .retrieval import content_tokens
from .textutil import sentences, words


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


def vocabulary(texts: Iterable[str]) -> Set[str]:
    """Every word the system itself uses (corpus, flows, yoga, phrases): the words a clean answer is made of."""
    vocab: Set[str] = set()
    for t in texts:
        vocab.update(words(t))
    return vocab


def unknown_share(answer: str, source_texts: List[str], vocab: Set[str]) -> float:
    """Share of the answer's longer words that are neither in the sources nor in our own vocabulary. A fine-tuned model
    that copies "almost right" writes words like "गिलोस", "घरेलयूनी", "andget" or a 40-letter Sanskrit-looking
    compound; they are not in any passage. Clean answers, and the passages themselves, score 0."""
    src = set()
    for t in source_texts:
        src.update(words(t))
    toks = [t for t in words(answer) if len(t) >= 4]
    if not toks:
        return 0.0
    return sum(1 for t in toks if t not in vocab and t not in src) / len(toks)


def has_mangled_word(answer: str, source_texts: List[str], vocab: Set[str], length: int = 12) -> bool:
    """One very long word that is in no passage and in no vocabulary. Hindi and Sanskrit words that long are almost
    always two or three words run together by a model copying "almost right", and one of them is enough to spoil an
    answer however well the rest of it scores."""
    src = set()
    for t in source_texts:
        src.update(words(t))
    return any(len(t) >= length and t not in vocab and t not in src for t in words(answer))
