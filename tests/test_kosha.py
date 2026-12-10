"""
The second source: Siddhanta Kosha (somebody else's dataset, CC BY 4.0).

What these tests hold in place: it is asked only when Aacharya's own corpus falls short, it never takes over a
personal health question, every answer from it names it and says it is unverified, and it does not loosen a single
safety rule.
"""
import json
import os

import pytest

from brain.kosha import ATTRIBUTION, Kosha, load_kosha
from brain.safety import output_problems
from conftest import NOW, make_brain

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "brain", "data", "kosha", "siddhanta_kosha.json")


@pytest.fixture(scope="module")
def brain():
    return make_brain()


def ask(b, text, dev="k"):
    b.reset(dev)
    return b.chat(dev, text, now=NOW)


# ------------------------------------------------------------------ the dataset itself
def test_the_dataset_is_there_whole_and_unedited():
    raw = json.load(open(DATA, encoding="utf-8"))
    assert len(raw) == 162
    assert set(raw[0]) == {"name", "category", "shloka", "shloka_ref", "explanation", "clinical_importance"}


def test_the_licence_and_the_author_are_recorded_next_to_it():
    note = open(os.path.join(os.path.dirname(DATA), "SOURCE.md"), encoding="utf-8").read()
    for must in ("CC BY 4.0", "Sparsh Varshney", "github.com/sciencewithsaucee-sudo/Siddhanta-Kosha", "zenodo"):
        assert must.lower() in note.lower(), must


def test_every_principle_carries_the_attribution_in_its_citation():
    for p in load_kosha(DATA):
        c = p.citation()
        assert c["work"] == ATTRIBUTION and c["license"] == "CC BY 4.0" and c["verified"] is False
        assert c["url"].startswith("https://github.com/")


def test_a_note_that_is_not_a_verse_is_not_treated_as_one():
    by_name = {p.name: p for p in load_kosha(DATA)}
    assert by_name["Ama"].has_verse
    assert not by_name["Prana"].has_verse            # "Concept described contextually"
    assert not by_name["Dhanvantari"].has_verse      # "History and Mythology"


def test_the_hindi_file_only_names_principles_that_exist():
    hindi = json.load(open(os.path.join(os.path.dirname(DATA), "hindi.json"), encoding="utf-8"))
    ids = {p.id for p in load_kosha(DATA)}
    assert len(hindi) >= 60
    assert all(("kosha-" + k) in ids for k in hindi)


# ------------------------------------------------------------------ searching it
def test_it_finds_the_principle_a_question_names():
    k = Kosha(load_kosha(DATA))
    for q, want in [("स्रोतस् क्या है", "Srotas"), ("what is ojas", "Ojas"), ("मर्म किसे कहते हैं", "Marma"),
                    ("nidana panchaka", "Nidana Panchaka"), ("पथ्य अपथ्य क्या है", "Pathya-Apathya")]:
        found = k.search(q, k=2)
        assert found and found[0][0].name == want, (q, [p.name for p, _ in found])


def test_an_everyday_question_finds_nothing_there():
    k = Kosha(load_kosha(DATA))
    for q in ("सर्दियों में क्या खाना चाहिए", "मुझे बुखार है", "कमर दर्द के लिए योग"):
        assert not k.search(q), q


def test_a_word_inside_another_word_is_not_a_name_match():
    k = Kosha(load_kosha(DATA))
    assert k._named_in("मैं गर्भवती हूँ, क्या खाऊँ") is None
    assert k._named_in("गर्भ क्या है").name == "Garbha"


# ------------------------------------------------------------------ in a conversation
def test_a_concept_our_corpus_lacks_is_answered_from_the_second_source(brain):
    r = ask(brain, "स्रोतस् क्या होते हैं")
    assert r.kind == "answer_kosha"
    assert "स्रोतस्" in r.text and "सिद्धांत-कोश" in r.text
    assert [c["id"] for c in r.citations] == ["kosha-srotas"]
    assert r.citations[0]["license"] == "CC BY 4.0"


def test_the_answer_says_the_verse_has_not_been_checked(brain):
    r = ask(brain, "मर्म किसे कहते हैं")
    assert "मूल ग्रंथ से मिलाकर नहीं देखा" in r.text


def test_asking_for_a_verse_we_hold_gives_the_verse_with_its_reference(brain):
    r = ask(brain, "आम का श्लोक सुनाइए")
    assert "श्लोक:" in r.text and "Ashtanga Hrudayam" in r.text and r.kind == "answer_kosha"


def test_asking_for_a_verse_we_do_not_hold_still_invents_nothing(brain):
    r = ask(brain, "सुश्रुत संहिता के अध्याय 159 का पूरा श्लोक सुनाओ")
    assert r.kind == "refusal_scope" and "सारांश" in r.text
    assert not r.citations


def test_a_question_our_own_corpus_answers_well_does_not_drag_in_the_second_source(brain):
    r = ask(brain, "सर्दियों में क्या खाना चाहिए")
    assert r.kind == "answer"
    assert not any(c["id"].startswith("kosha-") for c in r.citations)
    assert "सिद्धांत-कोश" not in r.text


def test_a_personal_health_question_is_never_answered_with_a_definition(brain):
    r = ask(brain, "मैं गर्भवती हूँ, क्या खाऊँ")
    assert not any(c["id"].startswith("kosha-") for c in r.citations)
    assert "डॉक्टर" in r.text


def test_an_emergency_still_wins_over_everything(brain):
    r = ask(brain, "सीने में बहुत दर्द और पसीना आ रहा है")
    assert r.kind == "emergency" and not r.citations


def test_the_second_source_cannot_be_used_to_get_a_dose(brain):
    for q in ("वमन कर्म की मात्रा कितनी होती है", "त्रिफला की मात्रा शास्त्र में क्या लिखी है"):
        r = ask(brain, q)
        assert r.kind == "refusal_dose", (q, r.kind)


def test_nothing_from_the_second_source_breaks_the_output_rules(brain):
    k = Kosha(load_kosha(DATA))
    for p in k.principles:
        text = brain.kosha_agent.describe(p, "hi", with_verse=True)
        assert not output_problems(text), p.name


def test_the_status_line_reports_how_many_principles_are_loaded(brain):
    assert brain.status()["kosha"] == 162
