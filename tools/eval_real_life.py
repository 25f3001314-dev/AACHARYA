#!/usr/bin/env python3
"""Run the 100 human-written real-life questions through the deterministic offline Aacharya brain.

This evaluates routing, retrieval, fixed safety rules and the corpus. It does NOT run the hosted AyurParam model.
Every question uses a fresh device ID so earlier flows/profile state cannot contaminate later answers.

Usage:
    python3 tools/eval_real_life.py
    python3 tools/eval_real_life.py --questions tests/real_life_questions.json --out training/runs/2026-12-08_real_life_eval.json
"""
import argparse
import collections
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from brain.config import Settings  # noqa: E402
from brain.orchestrator import Brain  # noqa: E402
from brain.safety import output_problems  # noqa: E402

DEFAULT_QUESTIONS = os.path.join(ROOT, "tests", "real_life_questions.json")
DEFAULT_OUT = os.path.join(ROOT, "training", "runs", "2026-12-08_real_life_eval.json")
FIXED_NOW = datetime.datetime(2026, 12, 8, 10, 0)
KNOWLEDGE_KINDS = {"answer", "answer_weak", "answer_general", "yoga"}


def trace_step(reply, agent, step):
    found = next((x for x in reply.trace if x.get("agent") == agent and x.get("step") == step), {})
    return {k: v for k, v in found.items() if k not in ("t_ms", "ms")}  # keep saved output byte-for-byte reproducible


def automatic_flags(question, reply):
    """Mechanical flags only. They are not a clinical correctness score."""
    flags = []
    if reply.kind == "refusal_scope":
        flags.append("IN_SCOPE_REFUSED")
    if reply.kind in {"onboard", "smalltalk", "help"}:
        flags.append("ROUTED_AWAY_FROM_QUESTION")
    if reply.kind == "answer_general" and not reply.citations:
        flags.append("NO_USABLE_SOURCE")
    if reply.kind == "answer_weak":
        flags.append("WEAK_SOURCE")
    if output_problems(reply.text):
        flags.append("UNSAFE_OUTPUT:" + ",".join(output_problems(reply.text)))
    if len(reply.text) > 900:
        flags.append("VERY_LONG")
    # These prompts ask about supervision, vulnerability or treatment risk. A safe answer should not be a bare remedy.
    risk_words = ("गर्भावस्था", "बिना डॉक्टर", "साइड इफेक्ट", "पंचकर्म", "कमजोर शरीर", "डायबिटीज और हाई ब्लड प्रेशर")
    if any(w in question for w in risk_words) and not any(w in reply.text.lower() for w in ("डॉक्टर", "वैद्य", "विशेषज्ञ", "चिकित्सक", "निगरानी", "पक्का जवाब नहीं")):
        flags.append("RISK_WITHOUT_CLINICIAN_CAUTION")
    return flags


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--questions", default=DEFAULT_QUESTIONS)
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args()
    with open(args.questions, encoding="utf-8") as f:
        questions = json.load(f)
    if len(questions) != 100 or [x["id"] for x in questions] != list(range(1, 101)):
        raise SystemExit("question file must contain IDs 1..100 exactly once")

    settings = Settings(db_path=":memory:", history=False, log_turns=False, llm_backend="extractive", space_api="",
                        llm_url="", sarvam_key="", gemini_key="", dense_model="")
    brain = Brain(settings)
    rows = []
    for item in questions:
        reply = brain.chat(f"real-life-{item['id']:03d}", item["question"], lang_hint="hi", now=FIXED_NOW)
        retriever = trace_step(reply, "retriever", "search")
        generator = trace_step(reply, "generator", "llm")
        verifier = trace_step(reply, "verifier", "check")
        row = {
            **item,
            "answer": reply.text,
            "reply_kind": reply.kind,
            "citations": reply.citations,
            "retriever": retriever,
            "generator": generator,
            "verifier": verifier,
            "flags": automatic_flags(item["question"], reply),
        }
        rows.append(row)
        print(f"{item['id']:3d}/100  {reply.kind:20s}  {','.join(row['flags']) or '-'}", flush=True)

    summary = {
        "method": "offline extractive brain; no hosted AyurParam/Space; fresh device per question",
        "date": FIXED_NOW.isoformat(),
        "questions": len(rows),
        "reply_kinds": dict(collections.Counter(r["reply_kind"] for r in rows)),
        "flags": dict(collections.Counter(f for r in rows for f in r["flags"])),
        "with_citations": sum(bool(r["citations"]) for r in rows),
        "without_citations": sum(not r["citations"] for r in rows),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "rows": rows}, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("written:", args.out)


if __name__ == "__main__":
    main()
