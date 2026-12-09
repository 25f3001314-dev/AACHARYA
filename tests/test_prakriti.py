"""The prakriti questionnaire: how it is asked and how it is scored."""
import pytest

from brain.prakriti import DOSHAS, PrakritiTest, label_from_pct
from conftest import NOW, answer_ptest, make_brain, onboard


@pytest.fixture(scope="module")
def pt(shared_brain):
    return shared_brain.ptest


def _answers_for(pt, dosha):
    """Answers that say 'this is how I am' for every item of `dosha` and the opposite for the other doshas."""
    out = {}
    for gid, g in pt.groups.items():
        it = pt.items[g.item_ids[0]]
        opposite = "no" if it["keyed"] == "yes" else "yes"
        out[gid] = it["keyed"] if it["dosha"] == dosha else opposite
    return out


def test_59_questions_come_from_62_items_and_personal_ones_come_last(pt):
    assert pt.n_questions == 59
    assert sum(len(g.item_ids) for g in pt.groups.values()) == 62
    flags = [pt.groups[g].sensitive for g in pt.order]
    assert not flags[0] and flags[-1]
    assert flags == sorted(flags), "personal questions must all come after the others"


@pytest.mark.parametrize("dosha", DOSHAS)
def test_a_person_who_matches_one_dosha_gets_that_label(pt, dosha):
    res = pt.score(_answers_for(pt, dosha))
    assert res["complete"] and res["label"] == dosha, res


def test_too_few_answers_give_no_label(pt):
    gids = list(pt.groups)[:20]
    res = pt.score({g: "yes" for g in gids})
    assert not res["complete"] and res["label"] == ""


def test_skipped_questions_are_taken_out_of_the_denominator(pt):
    some = _answers_for(pt, "vata")
    for d in DOSHAS:                                   # skip two questions of every dosha: still enough answers
        mine = [gid for gid, g in pt.groups.items() if pt.items[g.item_ids[0]]["dosha"] == d][:2]
        for gid in mine:
            some[gid] = "skip"
    res = pt.score(some)
    assert res["complete"] and res["label"] == "vata"
    assert all(0 <= v <= 100 for v in res["pct"].values())


def test_skipping_a_quarter_of_one_dosha_makes_the_result_incomplete(pt):
    some = _answers_for(pt, "vata")
    kapha = [gid for gid, g in pt.groups.items() if pt.items[g.item_ids[0]]["dosha"] == "kapha"]
    for gid in kapha[: len(kapha) // 2]:
        some[gid] = "skip"
    res = pt.score(some)
    assert not res["complete"] and res["label"] == ""


@pytest.mark.parametrize("pct,label", [
    ({"vata": 60, "pitta": 30, "kapha": 20}, "vata"),
    ({"vata": 50, "pitta": 45, "kapha": 20}, "vata-pitta"),
    ({"vata": 40, "pitta": 38, "kapha": 36}, "tridosha"),
    ({"vata": 20, "pitta": 10, "kapha": 10}, ""),
    ({"vata": 30, "pitta": 55, "kapha": 52}, "pitta-kapha"),
])
def test_label_from_percentages(pct, label):
    assert label_from_pct(pct) == label


def test_whole_test_through_the_conversation_saves_the_result(talk):
    b = make_brain()
    onboard(b, talk, "pt1")
    answers = _answers_for(b.ptest, "pitta")
    r = answer_ptest(b, "pt1", lambda gid, q, i: answers[gid])
    assert r.kind == "ptest_result" and "पित्त" in r.text
    prof = b.get_profile("pt1")
    assert prof["prakriti"] == "pitta" and set(prof["prakriti_pct"]) == set(DOSHAS)
    assert b.store.get_session("pt1")["mode"] == "idle"
    # the result is remembered and can be asked for
    assert "पित्त" in talk(b, "pt1", "मेरी प्रकृति क्या है").text


def test_skipping_everything_ends_without_a_wrong_label(talk):
    b = make_brain()
    onboard(b, talk, "pt2")
    r = answer_ptest(b, "pt2", "पता नहीं")
    assert r.kind == "ptest_result"
    assert not b.get_profile("pt2").get("prakriti")
