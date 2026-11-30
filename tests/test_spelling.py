"""Typed Hinglish with spelling mistakes ("aswganda", "ayuved", "mughe") must still be understood, and nothing else
may be changed by the spelling repair."""
import pytest

from brain.spelling import looks_romanised_hindi, repair
from conftest import NOW, make_brain

NOISY = ("aswganda ka kya upyog hota hai jikham me ese kaise upyog kr skte hai ayuved me sexcoynd question mughe halka "
         "bukhar hai to kaise auved me ghar ki ccjoje ek remedy btao jiise labh h ho")


@pytest.mark.parametrize("typed, expected", [
    ("aswganda ka kya upyog hota hai", "ashwagandha"),
    ("ayuved me iska kya fayda hai", "ayurved"),
    ("auved me ghar ka upay batao", "ayurved"),
])
def test_misspelled_ayurvedic_words_are_repaired(typed, expected):
    assert expected in repair(typed)


@pytest.mark.parametrize("text", [
    "What is the best time to do abhyanga?", "tell me about heater safety", "mera naam Ramesh hai", "mera naam Aswin hai ji",
    "मुझे बुखार है", "ccjoje btao ek", "",
])
def test_everything_else_is_left_exactly_as_it_was(text):
    assert repair(text) == text


def test_only_text_that_looks_like_romanised_hindi_is_touched():
    assert looks_romanised_hindi("mujhe bukhar hai kya karun")
    assert not looks_romanised_hindi("what should I eat for a fever")
    assert not looks_romanised_hindi("मुझे बुखार है")


def _route(b, text):
    r = b.chat("spell", text, now=NOW)
    t = next(x for x in r.trace if x["agent"] == "router")
    return r, t


def test_a_typed_complaint_with_a_misspelt_mujhe_starts_the_symptom_flow():
    r, t = _route(make_brain(), "mughe halka bukhar hai to kaise auved me ghar ki ccjoje ek remedy btao")
    assert (t["intent"], t["flow"]) == ("symptom", "fever")
    assert r.kind == "symptom_q" and "बुखार" in r.text


def test_hinglish_me_means_in_not_me():
    """'jikham me ashwagandha ka upyog' is a question about a herb, not a person saying they have a cold."""
    r, t = _route(make_brain(), "aswganda ka kya upyog hota hai jikham me ese kaise upyog kr skte hai ayuved me")
    assert t["intent"] == "knowledge"
    assert r.kind != "refusal_scope"


def test_two_questions_in_one_message_follow_the_symptom_the_person_has():
    r, t = _route(make_brain(), NOISY)
    assert (t["intent"], t["flow"]) == ("symptom", "fever")


@pytest.mark.parametrize("text, flow", [
    ("मुझे बुखार और खाँसी है", "fever"), ("mujhe bukhar aur khansi hai", "fever"), ("mujhe khansi aur bukhar hai", "cold_cough"),
])
def test_when_two_symptoms_tie_the_one_named_first_after_mujhe_wins(text, flow):
    _, t = _route(make_brain(), text)
    assert t["flow"] == flow


def test_the_answer_never_gains_a_dose_from_a_noisy_question():
    from brain.safety import output_problems
    for q in ("aswganda kitni khuraak leni chahiye jukam me", "aswganda ki kitni goli lu jukam me", "aswganda 5 gram jukam me lu kya"):
        r = make_brain().chat("dose", q, now=NOW)
        assert not output_problems(r.text), q
        assert r.kind in ("refusal_dose", "answer_weak", "answer_general", "symptom_q", "refusal_scope"), (q, r.kind)
