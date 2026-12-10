"""
Retrieval over the corpus (the "R" in RAG).

  BM25 over words (with a bilingual lexicon so a Hindi question finds an English passage and the other way round)
  + character n-gram similarity (survives spelling variants and romanised Hindi)
  + optional dense embeddings if sentence-transformers is installed
  + small boosts for passages tagged with the person's prakriti or the current season.

Corpus file format (JSON Lines, one passage per line):
{
  "id": "unique-id",
  "text": "English text", "text_hi": "Hindi text (Devanagari)",
  "work": "e.g. Ashtanga Hridaya", "locator": "e.g. Sutrasthana 3 (Ritucharya)",
  "kind": "summary" | "quote" | "yoga" | "remedy",
  "tags": ["vata", "hemanta", "dinacharya"],
  "keywords": ["extra", "search", "terms"],
  "license": "e.g. Original summary, MIT", "verified": false, "url": ""
}
"""
import json
import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import List, Optional

from .lexicon import canon_for, expand_query_tokens, multiword_canons
from .textutil import words

_STOP = set("""
a an the is are was were be been am i me my we you your he she it they them this that these those of in on at to for
from by with and or but not no do does did can could should would will shall may might what which who how when where
why about as if so than then there here also very more most some any into out up down over under again once only just
please tell me us give suggest ध्यान रखें रखना रखिए
क्या का की के को में से पर है हैं था थे थी और या कि जो यह वह ये वे मैं मुझे मेरा मेरी हम आप आपको तुम कृपया बताइए बताओ
चाहिए चाहिये कैसे कब कहाँ क्यों कुछ बहुत भी तो ही नहीं नही एक कर करना करें करता करती सकता सकती सकते लिए साथ वालों वाले वाली
kya ka ki ke ko mein me se par hai hain tha aur ya ki jo yeh woh main mujhe mera meri hum aap kripya batao bataiye
chahiye kaise kab kahan kyun kuch bahut bhi to hi nahi ek kar karna karein kare sakta sakti
""".split())
# Question filler that says nothing about the topic. Left in, every unknown filler word would count against a passage
# that answers the question perfectly.
_STOP |= set("""
good bad best better right ok okay want need like way ways much many take get let know make use today now current
currently tell show
कितना कितनी कितने कैसा कैसी कौन कौनसा कौनसी कौनसे होनी होना होता होती होते होगा होगी हो हों हूँ हूं रहा रही रहे
जाना जाएँ जाएं जाए जाऊँ जाऊं जा जाते जाती पास सही ठीक अच्छा अच्छी अच्छे कोई सब सभी अगर फिर अभी आज कल अब तब जब
लेना लें लेते लेती लेनी देना दें देते दे दो लगता लगती लगे चलता चलती तरीका तरीके बारे वाला ऐसा ऐसी जैसे जैसा सावधानी सावधान precaution precautions
चाहता चाहती चाहते चाहूँ चाहूं बताएं बताएँ बताइये बताना सकूँ सकूं पड़ता पड़ती पड़े मिलता मिलती मिलते होने करने
करके करो करूँ करूं ले लो रहता रहती रहते
kitna kitni kitne kaisa kaisi kaun konsa kaunsa hona hota hoti hote hoga hogi ho hun jana jaye jaaye jau ja pas sahi
theek thik accha acha achha acchi koi sab sabhi agar phir abhi aaj kal ab tab jab lena len lete leni dena den dete
lagta lagti chalta tarika tareeka baare liye karo karun karu kijiye rahta rahti rehta rehti raho rahe
""".split())
_UNSEEN_CAP = 1.5      # a word found in no passage at all weighs at most this much against a passage (unknown, not rare)


def content_tokens(text: str) -> List[str]:
    """Lower-cased words, minus stop words, plus the canonical term for every word that has one."""
    every = words(text)
    toks = [t for t in every if t not in _STOP and len(t) > 1]
    out = []
    for t in toks:
        out.append(t)
        c = canon_for(t)
        if c and c != t:
            out.append(c)
    out.extend(multiword_canons(every))
    return out


@dataclass
class Passage:
    id: str
    text: str
    text_hi: str = ""
    lang: str = "en"
    work: str = ""
    locator: str = ""
    kind: str = "summary"
    tags: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    license: str = ""
    verified: bool = False
    url: str = ""
    # Words the question must contain for this passage to be offered at all. A passage written about one kind of
    # person — a student, a child — shares all the ordinary food and routine words with the rest of the corpus, so
    # on body text alone it drifts into questions that never mentioned that person. "ghee kitna khana chahiye" was
    # answered from the student passage because it names ghee in passing. Empty for nearly every passage.
    requires: List[str] = field(default_factory=list)

    def wanted(self, query: str) -> bool:
        if not self.requires:
            return True
        q = (query or "").lower()
        return any(w.lower() in q for w in self.requires)

    def text_for(self, lang: str) -> str:
        return (self.text_hi or self.text) if lang == "hi" else (self.text or self.text_hi)

    def citation(self) -> dict:
        return {"id": self.id, "work": self.work, "locator": self.locator, "kind": self.kind,
                "license": self.license, "verified": self.verified, "url": self.url}

    def index_text(self) -> str:
        return " ".join([self.text, self.text_hi, self.work, self.locator, " ".join(self.keywords), " ".join(self.tags)])


@dataclass
class Hit:
    passage: Passage
    score: float
    coverage: float
    anchored: bool = False      # a question word is one of the passage's own keywords or tags (not just a stray word in its text)
    n_concepts: int = 0         # how many different things the question asks about (a long, specific question has more)
    off_topic: bool = False     # the passage is about something else (a remedy for another complaint), whatever words it shares
    unknown_subject: str = ""   # a content word of the question that no passage in the corpus has ever used


def tier_for(best: Optional[Hit], strong: float, minimum: float) -> str:
    """strong: the passage answers the question; weak: related; none: nothing usable.

    Three ways a passage fails to be a real answer, each seen in the field:
      not anchored  it only matches by accident: no question word is one of its own keywords or tags
      off topic     it is advice for a different complaint ("चक्कर" remedy found by a diabetes question)
      thin          it shares only a little of what was asked: related information, never a confident answer

    A fourth was tried and taken out: refusing to answer whenever the question used a word no passage had ever used.
    It sounds right — coverage is counted over the concepts the system knows, so a question about tea on an empty
    stomach can score as fully covered on खाली, पेट and पीना alone. But with a corpus this size the words that turn
    up missing are ordinary ones like "फायदे", and the rule silenced correct answers about ghee, warm water and
    abhyanga. The honest fix for a subject we do not hold is to write the passage, not to widen a guess about which
    questions we are failing. `Hit.unknown_subject` is still filled in, because it is useful in the logs for finding
    the next gap to fill.
    """
    if best is None or not best.anchored or best.off_topic:
        return "none"
    if best.coverage >= strong:
        return "strong"
    return "weak" if best.coverage >= minimum else "none"


def load_corpus(path: str) -> List[Passage]:
    """Load every .jsonl file under `path` (a file or a folder)."""
    files = []
    if os.path.isdir(path):
        for name in sorted(os.listdir(path)):
            if name.endswith(".jsonl"):
                files.append(os.path.join(path, name))
    elif os.path.isfile(path):
        files.append(path)
    passages, seen = [], set()
    for fp in files:
        with open(fp, encoding="utf-8") as fh:
            for n, line in enumerate(fh, 1):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError as e:
                    raise ValueError(f"{fp}:{n}: bad JSON ({e})")
                if not d.get("id") or not (d.get("text") or d.get("text_hi")):
                    raise ValueError(f"{fp}:{n}: every passage needs 'id' and 'text' or 'text_hi'")
                if d["id"] in seen:
                    raise ValueError(f"{fp}:{n}: duplicate id {d['id']}")
                seen.add(d["id"])
                known = {k: d[k] for k in Passage.__dataclass_fields__ if k in d}
                known.setdefault("text", "")
                passages.append(Passage(**known))
    return passages


class BM25Index:
    def __init__(self, passages: List[Passage], k1: float = 1.5, b: float = 0.75):
        self.passages = passages
        self.k1, self.b = k1, b
        self.docs = [content_tokens(p.index_text()) for p in passages]
        self.doc_len = [len(d) for d in self.docs]
        self.avg_len = (sum(self.doc_len) / len(self.docs)) if self.docs else 0.0
        self.tf = [Counter(d) for d in self.docs]
        self.df = Counter()
        for c in self.tf:
            self.df.update(c.keys())
        self.handles = [self._handles_of(p) for p in passages]

    @staticmethod
    def _handles_of(p: Passage) -> set:
        """The words the passage's author chose to find it by (keywords and tags), as canonical concepts."""
        h = {t.lower() for t in p.tags}
        for kw in p.keywords:
            every = words(kw)
            toks = [t for t in every if t not in _STOP and len(t) > 1]
            h.update(canon_for(t) or t for t in expand_query_tokens(toks, every))
        return h

    def unknown_subject(self, query: str) -> str:
        """A content word of the question that appears in no passage at all, or "" when every word is known.

        This is the corpus admitting the limits of what it holds. A word the index has never seen cannot be covered
        by anything, so it never lowers a coverage score — it simply disappears from the arithmetic, and the question
        looks answered by whatever matched the words around it. Returning it lets the tier be set honestly.

        Only the longest such word is returned, and only words of real length: a stray particle or a mis-typed short
        word should not silence an answer that is otherwise right."""
        toks = [t for t in content_tokens(query) if len(t) >= 3]
        unseen = [t for t in toks if not self.df.get(t) and not self.df.get(canon_for(t) or t)]
        if not unseen or len(unseen) == len(toks):
            # Every word unknown means the question is in words we simply do not index (another script, a typo
            # storm); that is the retriever having nothing to say, which the coverage score already reports.
            return ""
        return max(unseen, key=len)

    def _weight(self, concept: str) -> float:
        w = self._idf(concept)
        return w if self.df.get(concept, 0) else min(w, _UNSEEN_CAP)

    def _idf(self, term: str) -> float:
        n = len(self.docs)
        df = self.df.get(term, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def query_terms(self, query: str) -> List[str]:
        every = words(query)
        toks = [t for t in every if t not in _STOP and len(t) > 1]
        toks = expand_query_tokens(toks, every)
        out = []
        for t in toks:
            out.append(t)
            c = canon_for(t)
            if c and c != t:
                out.append(c)
        seen, uniq = set(), []
        for t in out:
            if t not in seen:
                seen.add(t)
                uniq.append(t)
        return uniq

    def search(self, query: str, k: int = 5) -> List[Hit]:
        terms = self.query_terms(query)
        if not terms or not self.docs:
            return []
        concepts = set(canon_for(t) or t for t in terms)   # canonical term where one exists, else the word itself
        # coverage is weighted by rarity: a rare word that is found counts for more than a common one, and a word that
        # no passage contains at all (an unknown or off-topic word) counts against the passage
        weight = {c: self._weight(c) for c in concepts}
        total_w = sum(weight.values()) or 1.0
        hits = []
        for i in range(len(self.docs)):
            score, tf = 0.0, self.tf[i]
            for t in terms:
                f = tf.get(t, 0)
                if not f:
                    continue
                denom = f + self.k1 * (1 - self.b + self.b * self.doc_len[i] / (self.avg_len or 1))
                score += self._idf(t) * f * (self.k1 + 1) / denom
            if score > 0:
                present = set(canon_for(t) or t for t in tf)
                hits.append(Hit(self.passages[i], score, sum(weight[c] for c in concepts & present) / total_w,
                                anchored=bool(concepts & self.handles[i]), n_concepts=len(concepts)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]


def _ngrams(text: str, n: int = 3) -> List[str]:
    t = " " + re.sub(r"\s+", " ", (text or "").lower()) + " "
    return [t[i:i + n] for i in range(len(t) - n + 1)]


class NgramIndex:
    """TF-IDF cosine over character trigrams. Cheap, dependency-free, and forgiving of spelling."""

    def __init__(self, passages: List[Passage]):
        self.passages = passages
        self.docs = [Counter(_ngrams(p.index_text())) for p in passages]
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = max(1, len(self.docs))
        self.idf = {g: math.log(1 + n / c) for g, c in df.items()}
        self.norms = [math.sqrt(sum((tf * self.idf[g]) ** 2 for g, tf in d.items())) or 1.0 for d in self.docs]

    def search(self, query: str, k: int = 5) -> List[Hit]:
        q = Counter(_ngrams(query))
        qn = math.sqrt(sum((tf * self.idf.get(g, 0.0)) ** 2 for g, tf in q.items())) or 1.0
        out = []
        for i, d in enumerate(self.docs):
            dot = sum(tf * self.idf.get(g, 0.0) * d.get(g, 0) * self.idf.get(g, 0.0) for g, tf in q.items() if g in d)
            if dot > 0:
                out.append(Hit(self.passages[i], dot / (qn * self.norms[i]), 0.0))
        out.sort(key=lambda h: h.score, reverse=True)
        return out[:k]


class DenseIndex:
    """Optional multilingual embedding search. Used only if sentence-transformers is installed."""

    def __init__(self, passages: List[Passage], model_name: str):
        from sentence_transformers import SentenceTransformer  # optional dependency
        import numpy as np

        self.np, self.passages = np, passages
        self.model = SentenceTransformer(model_name)
        self.emb = self.model.encode([p.index_text() for p in passages], normalize_embeddings=True)

    def search(self, query: str, k: int = 5) -> List[Hit]:
        q = self.model.encode([query], normalize_embeddings=True)[0]
        sims = self.emb @ q
        return [Hit(self.passages[int(i)], float(sims[int(i)]), 0.0) for i in self.np.argsort(-sims)[:k]]


# words in a question that point at passages carrying a particular tag. "सर्दियों में क्या खाएँ" is about Hemanta and
# Shishira even though many other passages happen to mention winter.
_SEASON_TAGS = {"hemanta", "shishira", "vasanta", "grishma", "varsha", "sharad"}
_TAG_ALIASES = {"winter": ("hemanta", "shishira")}
_DOSHAS = {"vata", "pitta", "kapha"}


class HybridRetriever:
    def __init__(self, passages: List[Passage], dense_model: Optional[str] = None):
        self.passages = passages
        self.bm25 = BM25Index(passages)
        self.ngram = NgramIndex(passages)
        self.tag_vocab = {t.lower() for p in passages for t in p.tags}
        self.dense = None
        if dense_model:
            try:
                self.dense = DenseIndex(passages, dense_model)
            except Exception as e:  # missing package or model: carry on without it
                print(f"[retrieval] dense index disabled: {e}")

    @property
    def mode(self) -> str:
        return "bm25+ngram+dense" if self.dense else "bm25+ngram"

    def search(self, query: str, k: int = 3, boost_tags=(), asked_flows=None) -> List[Hit]:
        """Top-k passages. `boost_tags` (prakriti, season, topic) nudge matching passages up, never in from nowhere.

        `asked_flows`: the complaints this question is about, as the router reads it. Home-remedy passages belong to one
        complaint each, so when the set is given, remedies for every other complaint are dropped: a question about
        diabetes must not be answered with the remedy for dizziness that happens to mention sugar.
        """
        pool = max(k * 4, 12)
        bm = self.bm25.search(query, k=pool)
        ng = self.ngram.search(query, k=pool)
        if not bm and not ng:
            return []
        top_bm = bm[0].score if bm else 1.0
        scores, cov, anchor, nc = {}, {}, {}, {}
        for h in bm:
            scores[h.passage.id] = 0.7 * (h.score / top_bm)
            cov[h.passage.id] = h.coverage
            anchor[h.passage.id] = h.anchored
            nc[h.passage.id] = h.n_concepts
        for h in ng:
            scores[h.passage.id] = scores.get(h.passage.id, 0.0) + 0.3 * h.score
            cov.setdefault(h.passage.id, 0.0)
        if self.dense:
            for r, h in enumerate(self.dense.search(query, k=pool)):
                scores[h.passage.id] = scores.get(h.passage.id, 0.0) + 0.3 / (1 + r)
        unknown = self.bm25.unknown_subject(query)
        by_id = {p.id: p for p in self.passages}
        boost = {t.lower() for t in boost_tags if t}
        asked = self._asked_tags(query)
        asked_doshas = asked & _DOSHAS
        for pid in list(scores):
            if scores[pid] <= 0.15:
                continue
            tags = {t.lower() for t in by_id[pid].tags}
            if boost:                                   # the person's own prakriti and the current season: a nudge
                scores[pid] += min(0.2, 0.08 * len(tags & boost))
            if "prakriti" in tags and not (asked_doshas or asked & {"prakriti", "dosha", "tridosha"}):
                scores[pid] -= 0.25                     # a body-type profile does not answer a question that never asks about body types
            if asked:                                   # what the question itself names: a clear signal
                scores[pid] += min(0.45, 0.35 * len(tags & asked & _SEASON_TAGS) + 0.12 * len(tags & asked - _SEASON_TAGS))
                if asked_doshas and "prakriti" in tags and tags & _DOSHAS:
                    # "pitta prakriti": the pure pitta passage, not the vata-pitta or pitta-kapha one
                    scores[pid] -= 0.06 * len((tags & _DOSHAS) ^ asked_doshas)
        # A passage that covers the whole question outranks one that covers part of it. "ठंड लग रही है" was being
        # answered with the Hemanta season passage — pushed up by the seasonal nudge above, though it covered 41%
        # of the question, while the passage written for feeling cold covered all of it. The nudge is right for a
        # question about the season; it should not beat a passage that actually answers what was asked.
        for pid in list(scores):
            scores[pid] += 0.15 * cov.get(pid, 0.0)
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:k]
        hits = [Hit(by_id[i], s, cov.get(i, 0.0), anchored=anchor.get(i, False), n_concepts=nc.get(i, 0),
                    off_topic=self._off_topic(by_id[i], asked_flows), unknown_subject=unknown) for i, s in ranked]
        return [h for h in hits if not h.off_topic and h.passage.wanted(query)]

    @staticmethod
    def _off_topic(p: Passage, asked_flows) -> bool:
        """A home-remedy passage is written for one complaint, named by its first tag ('dizziness', 'cold_cough')."""
        if asked_flows is None or p.kind != "remedy" or not p.tags:
            return False
        return p.tags[0].lower() not in asked_flows

    def _asked_tags(self, query: str) -> set:
        concepts = {canon_for(t) or t for t in self.bm25.query_terms(query)}
        asked = {c for c in concepts if c in self.tag_vocab}
        for c in concepts:
            asked.update(_TAG_ALIASES.get(c, ()))
        return asked
