"""Retrieval quality is measured, not assumed: two labelled question sets (see tools/eval_retrieval.py)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from eval_retrieval import evaluate  # noqa: E402

from brain.retrieval import Hit, Passage, tier_for  # noqa: E402
from conftest import make_settings  # noqa: E402


@pytest.fixture(scope="module")
def tuning():
    return evaluate(make_settings())


@pytest.fixture(scope="module")
def heldout():
    return evaluate(make_settings(), path="retrieval_heldout.json")


def test_quality_on_the_set_the_retriever_was_tuned_on(tuning):
    assert tuning["hit@3"] >= 0.97, tuning
    assert tuning["hit@1"] >= 0.88, tuning
    assert tuning["mrr"] >= 0.93, tuning
    assert tuning["tier_accuracy"] >= 0.95, tuning


def test_quality_on_questions_it_was_not_tuned_on(heldout):
    """The held-out set was written before the stop words, lexicon and anchoring were tuned."""
    assert heldout["hit@3"] >= 0.95, heldout
    assert heldout["hit@1"] >= 0.88, heldout
    # the two held-out misses are weather / politics questions that the router turns away before retrieval (see test_router)
    assert heldout["tier_accuracy"] >= 0.90, heldout


def test_a_winter_question_finds_the_winter_seasons_not_the_spring_passage_that_mentions_winter(shared_brain):
    for q in ["सर्दियों में क्या खाना चाहिए", "जाड़े में क्या खाना सही रहता है", "sardiyon mein kya khana chahiye", "what to eat in winter"]:
        ids = [h.passage.id for h in shared_brain.retriever.search(q, k=2)]
        assert set(ids) == {"ritu-hemanta", "ritu-shishira"}, (q, ids)


def test_a_question_about_a_body_type_returns_that_exact_body_type(shared_brain):
    """The pure pitta passage, not the vata-pitta or pitta-kapha one."""
    assert shared_brain.retriever.search("pitta prakriti kya hai", k=1)[0].passage.id == "prakriti-pitta"
    assert shared_brain.retriever.search("वात प्रकृति किसे कहते हैं", k=1)[0].passage.id == "prakriti-vata"


def test_asking_what_a_body_type_should_eat_returns_food_not_the_body_type(shared_brain):
    """Asked what a Vata person should eat, the retriever used to hand back a description of what a Vata person is
    like — true, and not the question. A reviewer caught it on 10 Dec."""
    assert shared_brain.retriever.search("pitta prakriti diet", k=1)[0].passage.id == "ahara-pitta-prakriti"
    assert shared_brain.retriever.search("वात प्रकृति के लिए क्या खाना चाहिए", k=1)[0].passage.id == "ahara-vata-prakriti"


@pytest.mark.parametrize("q", ["पैंतीस साल", "क्रिकेट का स्कोर क्या है", "what is the capital of France", "tell me a joke", "कोई अच्छी फिल्म बताओ"])
def test_nonsense_and_off_topic_questions_get_no_source(shared_brain, q):
    s = shared_brain.settings
    hits = shared_brain.retriever.search(q, k=2)
    assert tier_for(hits[0] if hits else None, s.strong_coverage, s.min_coverage) == "none"


def test_tier_needs_an_anchor():
    p = Passage(id="x", text="t")
    assert tier_for(Hit(p, 1.0, 1.0, anchored=False), 0.34, 0.2) == "none"
    assert tier_for(Hit(p, 1.0, 1.0, anchored=True), 0.34, 0.2) == "strong"
    assert tier_for(Hit(p, 1.0, 0.25, anchored=True), 0.34, 0.2) == "weak"
    assert tier_for(Hit(p, 1.0, 0.10, anchored=True), 0.34, 0.2) == "none"
    assert tier_for(None, 0.34, 0.2) == "none"


def test_the_current_season_nudges_but_does_not_decide(shared_brain):
    r = shared_brain.retriever
    top = r.search("कौन सी चीज़ें खानी चाहिए", k=3, boost_tags=["grishma"])
    assert top, "an unspecific question still finds something"
    assert r.search("सर्दियों में क्या खाना चाहिए", k=1, boost_tags=["grishma"])[0].passage.id in ("ritu-hemanta", "ritu-shishira")
