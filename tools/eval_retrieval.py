"""
Measure retrieval on tests/retrieval_eval.json:  Hit@1, Hit@3, MRR for the questions that have an expected passage,
and how often the confidence tier (strong / weak / none) is what it should be.

    python3 tools/eval_retrieval.py            # prints a table and the numbers
    python3 tools/eval_retrieval.py --json     # machine-readable
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from brain.config import Settings  # noqa: E402
from brain.content import Content, load_passages  # noqa: E402
from brain.retrieval import HybridRetriever, tier_for  # noqa: E402


def _flow_matcher(settings, content):
    """The same reading of "which complaint is this about" that the brain uses, so the measurement matches the product."""
    from brain.agents.base import Services
    from brain.agents.router import Router
    router = Router(Services(settings=settings, content=content, store=None, retriever=None, llm=None, sarvam=None, ptest=None))
    return lambda q: {f[0] for f in router.flow_hits(q)}


def matches(pid: str, expect) -> bool:
    return any(pid == e or (e.endswith("-") and pid.startswith(e)) for e in expect)


def evaluate(settings=None, k=3, veg=False, path="retrieval_eval.json"):
    settings = settings or Settings()
    content = Content(settings.data_dir)
    passages = load_passages(settings, content)
    retriever = HybridRetriever(passages, settings.dense_model or None)
    flows_of = _flow_matcher(settings, content)
    items = json.load(open(os.path.join(HERE, "..", "tests", path), encoding="utf-8"))["items"]
    rows, rr, h1, h3, n_pos, tier_ok = [], 0.0, 0, 0, 0, 0
    for it in items:
        hits = retriever.search(it["q"], k=k, asked_flows=flows_of(it["q"]))
        ids = [h.passage.id for h in hits]
        tier = tier_for(hits[0] if hits else None, settings.strong_coverage, settings.min_coverage)
        rank = next((i + 1 for i, pid in enumerate(ids) if matches(pid, it["expect"])), None) if it["expect"] else None
        if it["expect"]:
            n_pos += 1
            rr += 1.0 / rank if rank else 0.0
            h1 += rank == 1
            h3 += bool(rank and rank <= 3)
        tier_ok += tier == it["tier"]
        rows.append({"q": it["q"], "expect": it["expect"], "got": ids, "rank": rank, "tier": tier, "want_tier": it["tier"],
                     "coverage": round(hits[0].coverage, 2) if hits else 0.0})
    return {"n": len(items), "n_with_answer": n_pos, "hit@1": round(h1 / n_pos, 3), "hit@3": round(h3 / n_pos, 3),
            "mrr": round(rr / n_pos, 3), "tier_accuracy": round(tier_ok / len(items), 3), "mode": retriever.mode,
            "passages": len(passages), "rows": rows}


if __name__ == "__main__":
    which = "retrieval_heldout.json" if "--heldout" in sys.argv else "retrieval_eval.json"
    res = evaluate(path=which)
    if "--json" in sys.argv:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        sys.exit(0)
    for r in res["rows"]:
        flag = "ok " if (r["rank"] or not r["expect"]) and r["tier"] == r["want_tier"] else "-- "
        print(f"{flag}rank={r['rank']} tier={r['tier']}/{r['want_tier']} cov={r['coverage']}  {r['q']}  -> {r['got'][:3]}")
    print({k: v for k, v in res.items() if k != "rows"})
