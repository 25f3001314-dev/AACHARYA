"""The doctors' 15 features, one test each for the ones that live in the brain. The rest live in the keychain
firmware and the bridge (marked below); `docs/FEATURES.md` says where each one is."""
import datetime

from conftest import NOW, answer_ptest, make_brain, onboard
from test_flows import _drive
import itertools


def person(b, dev, prakriti="vata", place="जयपुर", diet="veg", age=30):
    from brain.nlu import desha_for
    b.store.save_profile(dev, {"name": "रवि", "age": age, "diet": diet, "place": place, "desha": desha_for(place),
                               "onboarded": True, "prakriti": prakriti, "lang": "hi"})


# 1 wake word "Hey Aacharya": firmware (touch-to-talk for now; documented). The brain accepts the call-name.
def test_f01_the_call_name_is_accepted_in_front_of_a_question():
    r = make_brain().chat("f1", "Hey Aacharya, सर्दियों में क्या खाना चाहिए", now=NOW)
    assert r.kind == "answer" and r.user_text == "सर्दियों में क्या खाना चाहिए"


# 2 shows "Aacharya" at power-on: firmware.  3 database: name, age, prakriti test
def test_f03_name_age_and_prakriti_test_are_stored(brain, talk):
    onboard(brain, talk, "f3")
    answer_ptest(brain, "f3", "हाँ")
    p = brain.get_profile("f3")
    assert p["name"] == "रमेश शर्मा" and p["age"] == 35 and p["prakriti"] and p["prakriti_pct"]


def test_f04_it_tells_the_prakriti(brain, talk):
    onboard(brain, talk, "f4")
    r = answer_ptest(brain, "f4", "हाँ")
    assert r.kind == "ptest_result" and "आपकी प्रकृति" in r.text
    assert "प्रकृति" in talk(brain, "f4", "मेरी प्रकृति क्या है").text


def test_f05_answers_are_customised_to_the_prakriti():
    b = make_brain()
    tips = {}
    for label in ("vata", "pitta", "kapha"):
        person(b, "f5" + label, prakriti=label)
        tips[label] = b.chat("f5" + label, "सर्दियों में क्या खाना चाहिए", now=NOW).text
    assert len({t.split("आपकी प्रकृति")[1] for t in tips.values()}) == 3, "three different tips"


def test_f06_answers_change_with_season_place_and_time_of_day():
    b = make_brain()
    person(b, "f6")
    answers = {}
    for month in (2, 5, 8, 11):
        answers[month] = b.chat("f6", "इस मौसम में क्या खाना चाहिए", now=datetime.datetime(2026, month, 20, 8, 0)).text
    assert len({a[:40] for a in answers.values()}) == 4, "a different season passage for every season"
    ctx_dry = b.content.profile_context(b.get_profile("f6"), NOW, "hi")
    person(b, "f6b", place="केरल")
    ctx_wet = b.content.profile_context(b.get_profile("f6b"), NOW, "hi")
    assert "जांगल" in ctx_dry and "अनूप" in ctx_wet
    morning = b.content.profile_context(b.get_profile("f6"), datetime.datetime(2026, 11, 30, 8), "hi")
    night = b.content.profile_context(b.get_profile("f6"), datetime.datetime(2026, 11, 30, 23), "hi")
    assert morning != night


def test_f07_symptoms_lead_to_questions_and_a_possible_cause_never_a_diagnosis():
    b = make_brain()
    seen = _drive(b, "f7", "मुझे पेट में जलन और खट्टी डकार है", itertools.chain(["नहीं"], itertools.repeat("हाँ")))
    assert sum(r.kind == "symptom_q" for r in seen) >= 3, "it cross-questions"
    assert seen[-1].kind == "symptom_result" and "निदान" in seen[-1].text


def test_f08_home_remedies_come_with_a_result():
    b = make_brain()
    seen = _drive(b, "f8", "मुझे सर्दी जुकाम है", itertools.repeat("नहीं"))
    assert seen[-1].kind == "symptom_result"
    assert any(w in seen[-1].text for w in ("गुनगुना", "काढ़ा", "भाप", "आराम", "अदरक", "तुलसी"))


def test_f09_yoga_is_given_for_a_complaint():
    r = make_brain().chat("f9", "कमर दर्द के लिए योग बताओ", now=NOW)
    assert r.kind == "yoga" and "आसन" in r.text.replace("ासन", "आसन") and "न करें" in r.text, "a practice with its caution"


def test_f10_warning_signs_send_the_person_to_hospital():
    b = make_brain()
    for text, kind in (("सीने में तेज़ दर्द है", "emergency"), ("साँस लेने में बहुत दिक्कत है", "emergency"),
                       ("मुझे जीने का मन नहीं करता", "emergency_selfharm")):
        r = b.chat("f10" + text[:4], text, now=NOW)
        assert r.kind == kind and ("112" in r.text or "14416" in r.text)


# 11 Wi-Fi, 12 long-press on/off with deep sleep, 13 eye animation: firmware.
# 14 sweet voice in en/hi/ta/te: bridge (Sarvam bulbul); the brain only picks the language of the text.
def test_f14_the_reply_names_the_language_the_voice_must_speak():
    b = make_brain()
    assert b.chat("f14a", "सर्दियों में क्या खाना चाहिए", now=NOW).lang == "hi"
    assert b.chat("f14b", "What should I eat in winter", now=NOW).lang == "en"


def test_f15_the_answer_comes_in_the_language_of_the_question():
    from conftest import FakeSarvam
    from test_language import TA_WINTER, TE_WINTER, TABLE
    b = make_brain(sarvam=FakeSarvam(table=TABLE))
    assert b.chat("f15a", "सर्दियों में क्या खाना चाहिए", now=NOW).lang == "hi"
    assert b.chat("f15b", "What should I eat in winter", now=NOW).lang == "en"
    assert b.chat("f15c", TA_WINTER, now=NOW).lang == "ta"
    assert b.chat("f15d", TE_WINTER, now=NOW).lang == "te"
