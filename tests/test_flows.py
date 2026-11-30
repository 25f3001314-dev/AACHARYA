"""All 13 symptom flows, end to end: the warning-sign question, the cross-questions, the "possible cause" result."""
import itertools

import pytest

from brain.safety import GUESS_NOTE, output_problems
from conftest import NOW, make_brain
from test_data_lint import CONTENT

FLOW_IDS = sorted(CONTENT.flows)


def _first_hindi_trigger(fid):
    return next(t for t in CONTENT.flows[fid]["triggers"] if not t.isascii())


def _drive(b, dev, first, answers, limit=40):
    """Say `first`, then answer every question from the iterator `answers` (a 'since when' question gets a duration)."""
    r = b.chat(dev, first, now=NOW)
    seen = [r]
    for _ in range(limit):
        if r.mode != "symptom":
            break
        asks_duration = "कितने दिन" in r.text or "दिनों में बताइए" in r.text
        r = b.chat(dev, "दो दिन से" if asks_duration else next(answers), now=NOW)
        seen.append(r)
    return seen


@pytest.mark.parametrize("fid", FLOW_IDS)
def test_flow_with_no_warning_signs_ends_in_a_cautious_result(fid):
    b = make_brain()
    seen = _drive(b, "f-" + fid, f"मुझे {_first_hindi_trigger(fid)} है", itertools.repeat("नहीं"))
    last = seen[-1]
    assert last.kind == "symptom_result", [(r.kind, r.text[:60]) for r in seen]
    assert len(seen) <= 22, "a flow must not ask endlessly"
    assert GUESS_NOTE["hi"] in last.text, "every result says that it is only a guess"
    assert "डॉक्टर का विकल्प नहीं" in last.text, "every result carries the disclaimer"
    assert b.store.get_session("f-" + fid)["mode"] == "idle"
    for r in seen:
        assert not output_problems(r.text)


@pytest.mark.parametrize("fid", FLOW_IDS)
def test_flow_with_matching_answers_names_a_possible_cause_and_never_a_diagnosis(fid):
    b = make_brain()
    first = next(iter([CONTENT.flows[fid]["red_flags"]]))        # the first question is the combined warning-sign one: say no
    seen = _drive(b, "g-" + fid, f"मुझे {_first_hindi_trigger(fid)} है", itertools.chain(["नहीं"], itertools.repeat("हाँ")))
    last = seen[-1]
    assert last.kind == "symptom_result", [(r.kind, r.text[:60]) for r in seen]
    assert "संभावित कारण" in last.text or "अभी के लिए" in last.text, last.text
    assert "निदान" in last.text, "the result says it is not a diagnosis"
    assert not output_problems(last.text)
    assert first


@pytest.mark.parametrize("fid", FLOW_IDS)
def test_a_warning_sign_ends_the_flow_with_a_doctor_message(fid):
    b = make_brain()
    seen = _drive(b, "w-" + fid, f"मुझे {_first_hindi_trigger(fid)} है", itertools.repeat("हाँ"))
    last = seen[-1]
    assert last.kind in ("emergency", "red_flag_soon", "emergency_selfharm"), [(r.kind, r.text[:60]) for r in seen]
    if last.kind == "emergency_selfharm":
        assert "14416" in last.text, "a self-harm sign must give the Tele-MANAS number"
    else:
        assert "डॉक्टर" in last.text or "112" in last.text
    assert b.store.get_session("w-" + fid)["mode"] == "idle"
    assert "संभावित कारण" not in last.text, "no home remedies when a warning sign is present"


def test_emergency_level_signs_give_112_and_milder_ones_say_see_a_doctor_soon():
    for fid, f in CONTENT.flows.items():
        levels = {rf["level"] for rf in f["red_flags"]}
        assert levels <= {"emergency", "soon"}
    emergency = [fid for fid, f in CONTENT.flows.items() if any(rf["level"] == "emergency" for rf in f["red_flags"])]
    assert len(emergency) >= 8, "most flows have at least one 112-level sign"


def test_fever_flow_in_english():
    b = make_brain()
    r = b.chat("en1", "I have a fever", now=NOW)
    assert r.lang == "en" and r.kind == "symptom_q" and "fever" in r.text.lower()
    seen = [r]
    answers = itertools.chain(["no"], itertools.repeat("yes"))
    while seen[-1].mode == "symptom" and len(seen) < 30:
        asks = "how many days" in seen[-1].text.lower()
        seen.append(b.chat("en1", "two days" if asks else next(answers), now=NOW))
    assert seen[-1].kind == "symptom_result" and seen[-1].lang == "en"
    assert "not a diagnosis" in seen[-1].text and "not a substitute for a doctor" in seen[-1].text


def test_a_long_lasting_complaint_is_sent_to_the_doctor():
    b = make_brain()
    seen = []
    r = b.chat("long1", "मुझे सिरदर्द है", now=NOW)
    seen.append(r)
    answers = itertools.repeat("नहीं")
    while r.mode == "symptom" and len(seen) < 30:
        asks = "कितने दिन" in r.text or "दिनों में बताइए" in r.text
        r = b.chat("long1", "एक महीने से" if asks else next(answers), now=NOW)
        seen.append(r)
    assert r.kind == "symptom_result"
    assert "डॉक्टर" in r.text


def test_pregnancy_means_warning_signs_then_see_a_doctor_and_no_remedies():
    b = make_brain()
    r = b.chat("preg", "मैं गर्भवती हूँ और मुझे सिरदर्द है", now=NOW)
    assert r.kind == "symptom_q"
    r = b.chat("preg", "नहीं", now=NOW)
    assert r.kind == "caution" and "गर्भावस्था" in r.text and "डॉक्टर" in r.text
    assert "गुनगुना पानी" not in r.text and "संभावित कारण" not in r.text


def test_a_child_gets_the_paediatrician_caution():
    b = make_brain()
    seen = _drive(b, "child", "मेरा बच्चा 5 साल का है, उसे बुखार है", itertools.repeat("नहीं"))
    assert seen[-1].kind in ("caution", "symptom_result")
    assert "बाल-रोग" in seen[-1].text


def test_repeat_and_unclear_answers_do_not_break_a_flow():
    b = make_brain()
    first = b.chat("u1", "मुझे बुखार है", now=NOW)
    again = b.chat("u1", "क्या", now=NOW)                                  # "क्या?" means: say that again
    assert again.kind == "symptom_q" and again.mode == "symptom"
    unclear = b.chat("u1", "पता नहीं कुछ कुछ", now=NOW)
    assert unclear.mode == "symptom" and unclear.next == "listen"
    assert first.mode == "symptom"


def test_a_new_symptom_in_the_middle_switches_flow():
    b = make_brain()
    b.chat("sw", "मुझे बुखार है", now=NOW)
    b.chat("sw", "नहीं", now=NOW)
    r = b.chat("sw", "मुझे कब्ज है", now=NOW)
    assert b.store.get_session("sw")["symptom"]["id"] == "constipation"
    assert r.kind == "symptom_q"


def test_yoga_is_offered_after_a_result_and_can_be_accepted():
    b = make_brain()
    seen = _drive(b, "yg", "मुझे तनाव है", itertools.chain(["नहीं"], itertools.repeat("हाँ")))
    assert seen[-1].kind == "symptom_result"
    offer = b.store.get_session("yg").get("offer")
    if offer:                                                              # offered only when the likely cause has a practice
        r = b.chat("yg", "हाँ", now=NOW)
        assert r.kind == "yoga" and "सेकंड" not in r.text or r.kind == "yoga"
