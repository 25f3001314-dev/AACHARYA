"""A person we know nothing about is asked name, age and sex, takes the prakriti test, and only then gets their answer."""
from conftest import NOW, answer_ptest, make_brain


def _talk(b, dev, *utts):
    return [b.chat(dev, u, now=NOW) for u in utts]


def test_first_question_waits_for_introduction_and_test():
    b = make_brain(intake_first=True)
    r = b.chat("n1", "सर्दी में क्या खाना चाहिए?", now=NOW)
    assert r.mode == "onboard" and "नाम" in r.text                     # asked who they are, not answered
    assert b.store.get_session("n1")["held"]["text"].startswith("सर्दी")
    r = b.chat("n1", "मेरा नाम रमेश शर्मा है", now=NOW)
    assert "उम्र" in r.text
    r = b.chat("n1", "पैंतीस साल", now=NOW)
    assert "पुरुष" in r.text and "महिला" in r.text
    r = b.chat("n1", "पुरुष", now=NOW)
    assert r.mode == "ptest"                                            # the test starts straight away
    prof = b.get_profile("n1")
    assert prof["name"] and prof["age"] == 35 and prof["sex"] == "male"
    r = answer_ptest(b, "n1", "yes")
    # the result and, after it, the answer to the very first question
    assert "प्रकृति" in r.text and "अब आपके सवाल पर" in r.text
    assert "held" not in b.store.get_session("n1")
    assert b.get_profile("n1").get("prakriti")


def test_greeting_starts_with_the_same_intake_and_nothing_is_held():
    b = make_brain(intake_first=True)
    r = b.chat("n2", "नमस्ते", now=NOW)
    assert "नाम" in r.text and r.mode == "onboard"
    _talk(b, "n2", "मेरा नाम सीता है", "तीस", "महिला")
    assert b.store.get_session("n2")["mode"] == "ptest"
    assert b.get_profile("n2")["sex"] == "female"


def test_known_person_is_answered_at_once():
    b = make_brain(intake_first=True)
    b.store.save_profile("n3", {"name": "राम", "age": 40, "sex": "male", "prakriti": "pitta", "intake_done": True})
    r = b.chat("n3", "सर्दी में क्या खाना चाहिए?", now=NOW)
    assert r.mode != "onboard" and r.kind.startswith("answer")


def test_asked_once_only_a_person_who_stops_is_not_trapped():
    b = make_brain(intake_first=True)
    b.chat("n4", "सर्दी में क्या खाना चाहिए?", now=NOW)
    b.chat("n4", "रुकिए", now=NOW)
    r = b.chat("n4", "सर्दी में क्या खाना चाहिए?", now=NOW)
    assert r.mode != "onboard"                                          # paused, and asked about it only once


def test_emergency_is_never_held():
    b = make_brain(intake_first=True)
    r = b.chat("n5", "सीने में तेज़ दर्द हो रहा है और सांस नहीं आ रही", now=NOW)
    assert r.kind.startswith("emergency") or "112" in r.text


def test_sex_parser():
    from brain.agents.profile import parse_sex
    assert parse_sex("female") == "female" and parse_sex("male") == "male"
    assert parse_sex("मैं एक लड़की हूँ") == "female" and parse_sex("पुरुष") == "male"
    assert parse_sex("महिला") == "female" and parse_sex("other") == "other"
    assert parse_sex("पैंतीस") is None
