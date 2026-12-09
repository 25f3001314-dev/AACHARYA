"""Field test of 9 Dec: spoken answers end with a full stop, people introduce themselves, ask what Aacharya can do, and
answer yes/no in their own words. Gemini reads what the rules cannot, but never while a name or place is being given."""
import json

import pytest

from brain.nlu import extract_name_statement, parse_yesno
from brain.textutil import clean_user_text
from conftest import FakeLLM, NOW, make_brain
from test_voice_history_gemini import FakeGemini, grounded


@pytest.mark.parametrize("spoken,expected", [("नहीं।", "no"), ("हाँ।", "yes"), ("जी नहीं।", "no"), ("हाँ, ठीक है।", "yes"), ("पता नहीं।", "skip")])
def test_a_spoken_answer_ending_in_a_danda_is_still_an_answer(spoken, expected):
    assert parse_yesno(clean_user_text(spoken)) == expected


def test_the_prakriti_test_accepts_spoken_noes_and_yeses_with_a_full_stop(talk):
    b = make_brain()
    talk(b, "f1", "मेरी प्रकृति क्या है?", "हाँ, मैं प्रकृति परीक्षण करना चाहूँगा।")
    r = talk(b, "f1", "नहीं।")
    assert r.kind == "ptest_q" and "कृपया हाँ या नहीं" not in r.text and "सवाल 2" in r.text
    r = talk(b, "f1", "हाँ।")
    assert "सवाल 3" in r.text


def test_a_greeting_with_a_name_and_a_question_is_answered_and_the_name_kept(talk):
    b = make_brain()
    r = talk(b, "f2", "नमस्ते, मेरा नाम सुनीता है। आप मेरी किस प्रकार सहायता कर सकती हैं?")
    assert r.kind == "help" and "सुनीता" in r.text and "आयुर्वेद" in r.text
    assert b.get_profile("f2")["name"] == "सुनीता"


def test_asking_what_aacharya_can_tell_gets_the_help_text(talk):
    b = make_brain()
    for q in ("मुझे आप क्या-क्या जानकारी देना चाहेंगे?", "आप मुझे क्या बता सकते हैं"):
        assert talk(b, "f3", q).kind == "help", q


def test_are_you_listening_is_answered_politely(talk):
    r = talk(make_brain(), "f4", "क्या आप मेरी आवाज़ सुन पा रहे हैं?")
    assert r.kind == "smalltalk" and "समझ पा रहा" in r.text


def test_the_name_statement_looks_only_at_its_own_sentence():
    assert extract_name_statement("नमस्ते, मेरा नाम सुनीता है। आप क्या बता सकते हैं?") == "सुनीता"
    assert extract_name_statement("मेरा नाम क्या है?") is None


def yn(answer):
    return lambda system, user: json.dumps({"answer": answer}) if "yes|no|skip|stop|repeat|other" in system else ""


def test_gemini_reads_an_answer_the_rules_cannot(talk):
    reply = "चलो देखते हैं कैसा रहता है"
    assert parse_yesno(reply) is None
    g = FakeGemini(yn("yes"))
    b = make_brain(llm=FakeLLM(answer=grounded), gemini=g)
    talk(b, "f5", "नमस्ते", "मेरा नाम गीता है", "तीस साल", "शाकाहारी", "लखनऊ", "हाँ")        # profile exists
    before = b.store.get_session("f5")
    assert before["mode"] == "ptest"                                   # the prakriti test is running and waits for yes/no
    i = before["ptest"]["i"]
    r = talk(b, "f5", reply)
    assert r.kind == "ptest_q" and b.store.get_session("f5")["ptest"]["i"] == i + 1, "read as 'yes', the test moved on"
    assert any(s["agent"] == "gemini" and s["step"] == "answer_kind" and s["answer"] == "yes" for s in r.trace)


def test_nothing_is_sent_to_gemini_while_the_person_is_giving_name_age_or_place(talk):
    g = FakeGemini(yn("yes"))
    b = make_brain(gemini=g)
    talk(b, "f7", "नमस्ते", "सुनीता वर्मा", "चालीस के आसपास", "शाकाहारी", "कानपुर")
    assert not g.calls, g.sent()


def test_gemini_recognises_small_talk_the_word_lists_miss(talk):
    def handler(system, user):
        if "JSON" in system and "kind" in system:
            return json.dumps({"on_topic": False, "kind": "help", "question": "आप क्या कर सकते हैं"}, ensure_ascii=False)
        return ""
    b = make_brain(llm=FakeLLM(answer=grounded), gemini=FakeGemini(handler))
    r = talk(b, "f8", "ज़रा बताओ तुम्हारी ख़ासियत क्या है")
    assert r.kind == "help"


# ---------------------------------------------------------------------------------------------- leaving a flow
@pytest.mark.parametrize("said", ["छोड़ो।", "इसको रहने दें।", "छोड़ दो यार", "बस रुको"])
def test_saying_leave_it_stops_the_prakriti_test(talk, said):
    b = make_brain()
    talk(b, "f9", "मेरी प्रकृति क्या है?", "हाँ")
    r = talk(b, "f9", said)
    assert r.kind == "paused" and b.store.get_session("f9")["mode"] == "idle"


def test_a_skipped_question_still_moves_on(talk):
    b = make_brain()
    talk(b, "f10", "मेरी प्रकृति क्या है?", "हाँ")
    i = b.store.get_session("f10")["ptest"]["i"]
    r = talk(b, "f10", "पता नहीं।")
    assert r.kind == "ptest_q" and b.store.get_session("f10")["ptest"]["i"] == i + 1


def test_the_hint_no_longer_offers_a_word_that_means_stop(talk):
    b = make_brain()
    talk(b, "f11", "मेरी प्रकृति क्या है?", "हाँ")
    r = talk(b, "f11", "हम्म पता नहीं क्या कहूँ शायद कभी कभी ऐसा लगता है")
    assert "'छोड़ो'" not in r.text


def test_gemini_lets_a_real_question_asked_mid_test_be_answered(talk):
    def handler(system, user):
        if "kind" in system and "JSON" in system:
            return json.dumps({"on_topic": True, "kind": "health", "question": "सर्दियों में क्या खाना चाहिए"}, ensure_ascii=False)
        if "yes|no|skip|stop|repeat|other" in system:
            return json.dumps({"answer": "other"})
        return ""
    b = make_brain(llm=FakeLLM(answer=grounded), gemini=FakeGemini(handler))
    talk(b, "f12", "मेरी प्रकृति क्या है?", "हाँ")
    r = talk(b, "f12", "अच्छा ये बताइए इस मौसम में क्या खाना ठीक रहेगा")
    assert r.kind in ("answer", "answer_weak") and r.citations
    assert any(s["agent"] == "router" and s["step"] == "interrupt" for s in r.trace)


def test_a_mumbled_answer_mid_test_is_not_turned_into_a_question(talk):
    g = FakeGemini(yn("yes"))
    b = make_brain(llm=FakeLLM(answer=grounded), gemini=g)
    talk(b, "f13", "मेरी प्रकृति क्या है?", "हाँ")
    i = b.store.get_session("f13")["ptest"]["i"]
    r = talk(b, "f13", "हाँ जी शायद")
    assert r.kind == "ptest_q" and b.store.get_session("f13")["ptest"]["i"] == i + 1
