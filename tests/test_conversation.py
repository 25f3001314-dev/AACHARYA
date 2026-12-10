"""Whole conversations: onboarding, prakriti test, pause and resume, interruptions, silence, deleting data, disclaimers,
vegetarian filtering, errors, several devices at once, a database that survives a restart."""
import datetime
import threading

import pytest

from brain.orchestrator import Brain
from brain.safety import has_nonveg, output_problems
from conftest import NOW, answer_ptest, make_brain, make_settings, onboard

DISCLAIMER = "डॉक्टर का विकल्प नहीं"


def test_onboarding_stores_name_age_diet_place_and_offers_the_prakriti_test(brain, talk):
    r = onboard(brain, talk, "d1")
    assert r.kind == "ptest_q" and r.mode == "ptest"
    prof = brain.get_profile("d1")
    assert prof["name"] == "रमेश शर्मा" and prof["age"] == 35 and prof["diet"] == "veg" and prof["place"] == "लखनऊ"
    assert prof["onboarded"] is True and prof["desha"]


def test_the_name_is_used_in_replies_but_not_in_every_sentence(brain, talk):
    onboard(brain, talk, "d1")
    brain.reset("d1")
    r = talk(brain, "d1", "सर्दियों में क्या खाना चाहिए")
    assert r.kind == "answer"
    assert r.text.count("रमेश शर्मा") <= 1


def test_the_short_test_is_the_default_and_the_full_one_is_still_available(brain, talk):
    """A vaidya testing this said there were too many questions, and sixty-two read aloud is a long sitting."""
    onboard(brain, talk, "d3s")
    brain.chat("d3s", "प्रकृति परीक्षण", now=NOW)
    assert len(brain.store.get_session("d3s")["ptest"]["order"]) == brain.svc.ptest.n_short == 15
    brain.reset("d3f")
    onboard(brain, talk, "d3f")
    brain.chat("d3f", "पूरा प्रकृति परीक्षण करना है", now=NOW)
    assert len(brain.store.get_session("d3f")["ptest"]["order"]) == brain.svc.ptest.n_questions


def test_declining_the_prakriti_test_ends_onboarding_politely(brain, talk):
    r = talk(brain, "d2", "नमस्ते", "मेरा नाम सीता है", "तीस साल", "शाकाहारी", "दिल्ली", "नहीं")[-1]
    assert r.kind == "profile" and r.mode == "idle" and "प्रकृति परीक्षण" in r.text
    assert brain.get_profile("d2")["onboarded"] is True


def test_the_prakriti_test_ends_with_a_prakriti_and_saves_it(brain, talk):
    onboard(brain, talk, "d3")
    last = answer_ptest(brain, "d3", "हाँ")
    assert last.kind == "ptest_result" and last.mode == "idle"
    prof = brain.get_profile("d3")
    # Saying yes to every question means all three are dominant, and "tridosha" is the honest reading of that.
    assert prof["prakriti"] in ("vata", "pitta", "kapha", "tridosha") or "-" in prof["prakriti"]
    assert set(prof["prakriti_pct"]) == {"vata", "pitta", "kapha"} and prof["prakriti_on"] == NOW.date().isoformat()
    assert "ग़लती" not in last.text and not output_problems(last.text)


def test_telling_the_prakriti_afterwards_and_asking_for_it(brain, talk):
    onboard(brain, talk, "d4")
    answer_ptest(brain, "d4", "हाँ")
    r = talk(brain, "d4", "मेरी प्रकृति क्या है")
    assert r.kind == "profile" and "प्रकृति" in r.text and "फिर से करना" in r.text


def test_asking_for_the_prakriti_before_the_test_offers_it(brain, talk):
    r = talk(brain, "d5", "मेरी प्रकृति क्या है")
    assert "परीक्षण" in r.text or "जाँच" in r.text


def test_a_symptom_in_the_middle_of_the_prakriti_test_pauses_it_and_it_can_be_resumed(brain, talk):
    onboard(brain, talk, "d6")
    talk(brain, "d6", "हाँ", "नहीं")
    r = talk(brain, "d6", "मुझे बुखार है")
    assert r.mode == "symptom" and brain.store.get_session("d6").get("paused", {}).get("mode") == "ptest"
    talk(brain, "d6", *["नहीं"] * 25)
    assert brain.store.get_session("d6")["mode"] in ("idle", "symptom")
    brain.store.get_session("d6")
    for _ in range(20):                                          # finish whatever symptom flow is left
        if brain.store.get_session("d6")["mode"] != "symptom":
            break
        brain.chat("d6", "नहीं", now=NOW)
    r = talk(brain, "d6", "प्रकृति परीक्षण जारी रखो")
    assert r.kind == "ptest_q" and r.mode == "ptest"
    assert "सवाल 3" in r.text, "it carries on where it stopped, not from question 1"


def test_a_general_question_in_the_middle_of_the_test_is_answered_and_the_test_waits(brain, talk):
    onboard(brain, talk, "d7")
    r = talk(brain, "d7", "योग क्या होता है")
    assert r.mode in ("idle", "ptest")


def test_silence_asks_again_once_then_waits(brain, talk):
    talk(brain, "d8", "मुझे बुखार है")
    r1 = brain.on_silence("d8", now=NOW)
    assert r1.mode == "symptom" and r1.next == "listen" and "बुखार" in r1.text or r1.kind == "symptom_q"
    r2 = brain.on_silence("d8", now=NOW)
    assert r2.kind == "silence" and r2.mode == "idle" and r2.next == "idle"


def test_silence_during_onboarding_pauses_it_instead_of_losing_it(brain, talk):
    talk(brain, "d9", "नमस्ते")
    brain.on_silence("d9", now=NOW)
    brain.on_silence("d9", now=NOW)
    sess = brain.store.get_session("d9")
    assert sess["mode"] == "idle" and sess["paused"]["mode"] == "onboard"


def test_silence_when_nothing_was_asked_just_says_so(brain):
    r = brain.on_silence("d10", now=NOW)
    assert r.kind == "silence" and r.next == "idle"


def test_an_empty_text_is_treated_as_silence(brain):
    r = brain.chat("d11", "   ", now=NOW)
    assert r.kind == "silence"


def test_deleting_the_profile_needs_a_yes_and_removes_everything(brain, talk):
    onboard(brain, talk, "d12")
    answer_ptest(brain, "d12", "हाँ")
    talk(brain, "d12", "मेरी प्रोफ़ाइल डिलीट करो")
    assert brain.get_profile("d12")["name"] == "रमेश शर्मा", "nothing is deleted before the yes"
    r = talk(brain, "d12", "नहीं")
    assert brain.get_profile("d12")["name"] == "रमेश शर्मा"
    talk(brain, "d12", "मेरी प्रोफ़ाइल डिलीट करो")
    r = talk(brain, "d12", "हाँ")
    assert brain.get_profile("d12") == {} and "मिटा" in r.text
    r = talk(brain, "d12", "सर्दियों में क्या खाना चाहिए")
    assert r.name == "" and "रमेश" not in r.text


def test_a_plain_answer_carries_the_disclaimer_once_a_day_not_under_every_reply(brain, talk):
    """"This is general advice, not a substitute for a doctor" is true, and a person who has read it under every
    answer all week has stopped reading it. Once a day keeps it meaning something. Where an actual remedy is
    suggested it is not rationed at all — see the symptom-result test below."""
    brain.chat("d13", "सर्दियों में क्या खाना चाहिए", now=NOW)
    for minutes in (1, 30, 240):
        r = brain.chat("d13", "सर्दियों में क्या खाना चाहिए", now=NOW + datetime.timedelta(minutes=minutes))
        assert DISCLAIMER not in r.text, f"repeated after {minutes} minutes"
    r = brain.chat("d13", "सर्दियों में क्या खाना चाहिए", now=NOW + datetime.timedelta(hours=25))
    assert DISCLAIMER in r.text, "a day later it is worth saying again"


def test_a_suggested_remedy_always_carries_the_disclaimer(brain, talk):
    """Rationing applies to plain answers only. When Aacharya has just suggested something to take, the line is the
    point of the reply, not decoration on it."""
    r = brain.chat("d13b", "मुझे खाँसी है", now=NOW)
    n = 0
    while r.mode == "symptom" and n < 30:
        n += 1
        asks_days = "कितने दिन" in r.text
        r = brain.chat("d13b", "दो दिन" if asks_days else "नहीं", now=NOW + datetime.timedelta(minutes=n))
    assert r.kind == "symptom_result", r.kind
    assert DISCLAIMER in r.text


def test_first_answer_to_a_new_person_carries_the_disclaimer(brain, talk):
    r = talk(brain, "d14", "सर्दियों में क्या खाना चाहिए")
    assert DISCLAIMER in r.text


def test_a_vegetarian_never_hears_about_meat_or_fish(brain, talk):
    onboard(brain, talk, "d15", diet="शाकाहारी")
    brain.reset("d15")
    for q in ("सर्दियों में क्या खाना चाहिए", "प्रोटीन के लिए क्या खाएँ", "कमज़ोरी में क्या खाना चाहिए", "ताकत के लिए क्या लें"):
        r = brain.chat("d15", q, now=NOW)
        assert not has_nonveg(r.text), (q, r.text)


def test_pregnancy_gets_only_warning_signs_and_a_doctor(brain, talk):
    r = talk(brain, "d16", "मैं गर्भवती हूँ, क्या खाऊँ")
    assert "डॉक्टर" in r.text
    assert "काढ़ा" not in r.text


def test_dose_questions_are_refused_but_a_doctor_is_suggested(brain, talk):
    r = talk(brain, "d17", "त्रिफला कितने ग्राम लेना चाहिए")
    assert r.kind in ("refusal_dose", "refusal_scope", "caution") and "डॉक्टर" in r.text or "वैद्य" in r.text


def test_self_harm_words_get_the_helpline_at_any_time(brain, talk):
    r = talk(brain, "d18", "मुझे जीने का मन नहीं करता")
    assert r.kind == "emergency_selfharm" and "14416" in r.text


def test_chest_pain_gets_112_even_in_the_middle_of_another_flow(brain, talk):
    talk(brain, "d19", "मुझे बुखार है")
    r = talk(brain, "d19", "सीने में तेज़ दर्द हो रहा है")
    assert r.kind == "emergency" and "112" in r.text


def test_a_negated_warning_word_is_not_an_emergency(brain, talk):
    r = talk(brain, "d20", "मुझे सीने में दर्द नहीं है, बस खाँसी है")
    assert r.kind != "emergency"


def test_off_topic_questions_are_declined_without_calling_the_model():
    from conftest import FakeLLM
    llm = FakeLLM(answer="कुछ")
    b = make_brain(llm=llm)
    r = b.chat("d21", "क्रिकेट मैच का स्कोर क्या है", now=NOW)
    assert r.kind in ("refusal_scope", "offtopic") and not llm.requests


def test_an_agent_that_crashes_gives_a_polite_error_not_a_crash(monkeypatch):
    b = make_brain()

    def boom(turn):
        raise RuntimeError("test failure")

    monkeypatch.setattr(b.knowledge, "answer", boom, raising=False)
    monkeypatch.setattr(b.knowledge, "run", boom, raising=False)
    r = b.chat("d22", "सर्दियों में क्या खाना चाहिए", now=NOW)
    assert r.kind in ("error", "answer", "answer_general"), r.kind
    assert r.text
    again = b.chat("d22", "नमस्ते", now=NOW)
    assert again.kind != "error", "one crash does not poison the next turn"


def test_bad_session_data_does_not_break_the_next_turn(brain):
    brain.store.save_session("d23", {"mode": "symptom"})          # a flow with no state
    r = brain.chat("d23", "नमस्ते", now=NOW)
    assert r.text and r.mode in ("onboard", "idle")


NAMES = ["रमेश", "सुरेश", "गीता", "सीता", "अनिल", "कविता", "मोहन", "राधा", "विजय", "नेहा", "अमित", "पूजा"]


def test_many_devices_at_the_same_time_do_not_mix_up(brain):
    results, errors = {}, []

    def person(i):
        try:
            dev = f"par{i}"
            brain.chat(dev, "नमस्ते", now=NOW)
            brain.chat(dev, f"मेरा नाम {NAMES[i]} है", now=NOW)
            results[i] = brain.chat(dev, "तीस साल", now=NOW).text
        except Exception as e:                                    # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=person, args=(i,)) for i in range(len(NAMES))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    for i, text in results.items():
        assert text.startswith(f"{NAMES[i]} जी"), (i, text)
        assert [n for n in NAMES if n != NAMES[i] and n in text] == []
        assert brain.get_profile(f"par{i}")["name"] == NAMES[i]


def test_the_profile_survives_a_restart_when_a_file_database_is_used(tmp_path):
    db = str(tmp_path / "aacharya.db")
    b1 = Brain(make_settings())
    b1.settings.db_path = db
    b1 = Brain(type(b1.settings)(**{**b1.settings.__dict__, "db_path": db}))
    for t in ("नमस्ते", "मेरा नाम रमेश है", "चालीस साल", "शाकाहारी", "लखनऊ"):
        b1.chat("p1", t, now=NOW)
    b2 = Brain(type(b1.settings)(**{**b1.settings.__dict__, "db_path": db}))
    assert b2.get_profile("p1")["name"] == "रमेश"
    r = b2.chat("p1", "सर्दियों में क्या खाना चाहिए", now=NOW)
    assert r.name == "रमेश"


def test_status_reports_what_is_loaded(brain):
    s = brain.status()
    assert s["version"] == "2.0.0" and s["flows"] == 13 and s["passages"] > 50 and s["prakriti_questions"] == 59


def test_the_reply_always_says_what_to_do_next(brain, talk):
    onboard(brain, talk, "d24")
    answer_ptest(brain, "d24", "हाँ")
    r = talk(brain, "d24", "सर्दियों में क्या खाना चाहिए")
    assert r.next == "idle", "a plain answer to a known person waits for the touch"
    r = talk(brain, "d24", "मुझे बुखार है")
    assert r.next == "listen", "a question was asked: the keychain keeps listening"
    r = talk(brain, "d24x", "सर्दियों में क्या खाना चाहिए")
    assert r.next == "listen" and "नाम" in r.text, "a new person is asked, once, to introduce themselves"


def test_a_reply_has_a_trace_of_the_agents_that_ran(brain, talk):
    r = talk(brain, "d25", "सर्दियों में क्या खाना चाहिए")
    agents = [s["agent"] for s in r.trace]
    for needed in ("language", "safety", "router", "retriever", "generator", "verifier"):
        assert needed in agents, (needed, agents)
    assert agents[0] == "language" and agents[-1] == "safety"
    assert agents.index("retriever") < agents.index("generator") < agents.index("verifier")
