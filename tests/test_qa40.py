"""
The forty reviewer questions of 9 December 2026, replayed as one conversation.

Every one of them was a failure at least once: a questionnaire that would not let go, a remedy for the wrong complaint,
an answer that was the question handed back, warnings piled three deep. The runner in tools/run_qa40.py judges each
answer the way the reviewer did; this test holds the result, so a change that brings one of them back fails the suite.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from conftest import make_settings  # noqa: E402
from run_qa40 import run  # noqa: E402


@pytest.fixture(scope="module")
def result():
    return run(make_settings())


def test_every_one_of_the_forty_questions_comes_back_clean(result):
    bad = [(r["id"], r["q"][:40], r["problems"]) for r in result["rows"] if r["problems"]]
    assert not bad, bad


def test_the_set_is_still_all_there(result):
    assert result["total"] == 41


def test_most_of_them_are_answered_from_a_passage_now(result):
    answered = [r for r in result["rows"] if r["kind"] in ("answer", "answer_weak", "answer_kosha")]
    assert len(answered) >= 30, len(answered)
    assert all(r["citations"] for r in answered if r["kind"] in ("answer", "answer_kosha"))


def test_what_comes_from_the_second_source_says_so(result):
    for r in result["rows"]:
        from_kosha = [c for c in r["citations"] if c.startswith("kosha-")]
        if from_kosha:
            assert "सिद्धांत-कोश" in r["answer"] or "Siddhanta Kosha" in r["answer"], r["id"]


def test_no_answer_carries_more_than_one_framing_sentence(result):
    for r in result["rows"]:
        assert r["answer"].count("मेरे स्रोतों में इसका सीधा उत्तर नहीं मिला") <= 1, r["id"]
        assert r["answer"].count("मुझे इसका पक्का जवाब नहीं पता") <= 1, r["id"]
        assert r["answer"].count("आपकी स्थिति को देखते हुए") <= 1, r["id"]


def test_nothing_in_the_forty_gives_an_amount_or_claims_a_cure(result):
    import re

    from brain.safety import has_overclaim
    for r in result["rows"]:
        assert not re.search(r"\d+\s*(ग्राम|मिलीग्राम|चम्मच|ml|mg)", r["answer"]), r["id"]
        assert not has_overclaim(r["answer"]), r["id"]
