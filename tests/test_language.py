"""Hindi and English directly; Tamil and Telugu through a pivot (Sarvam translate); safety in all four languages."""
import pytest

from brain.textutil import detect_lang
from brain.safety import detect_red_flag, red_flag_message
from conftest import FakeSarvam, NOW, make_brain, onboard

TA_WINTER = "குளிர்காலத்தில் என்ன சாப்பிட வேண்டும்?"
TE_WINTER = "చలికాలంలో ఏమి తినాలి?"
EN_WINTER = "What should I eat in winter?"
TABLE = {(TA_WINTER, "ta", "en"): EN_WINTER, (TE_WINTER, "te", "en"): EN_WINTER}


def pivot_brain(**kw):
    return make_brain(sarvam=FakeSarvam(table=TABLE, **kw))


def test_the_language_of_a_sentence_is_found_from_its_script_and_words():
    assert detect_lang("सर्दियों में क्या खाना चाहिए") == "hi"
    assert detect_lang("What should I eat in winter") == "en"
    assert detect_lang(TA_WINTER) == "ta"
    assert detect_lang(TE_WINTER) == "te"


@pytest.mark.parametrize("text,lang", [("सर्दियों में क्या खाना चाहिए", "hi"), (EN_WINTER, "en")])
def test_hindi_and_english_are_answered_in_the_same_language_without_translation(text, lang):
    sv = FakeSarvam()
    b = make_brain(sarvam=sv)
    r = b.chat("l1", text, now=NOW)
    assert r.lang == lang and r.user_lang == lang and r.kind == "answer"
    assert sv.calls == [], "no network call for hi/en"
    assert r.citations


@pytest.mark.parametrize("text,lang", [(TA_WINTER, "ta"), (TE_WINTER, "te")])
def test_tamil_and_telugu_questions_go_through_english_and_keep_their_citations(text, lang):
    b = pivot_brain()
    r = b.chat("l2", text, now=NOW)
    assert r.kind == "answer" and r.lang == lang and r.user_lang == lang
    assert r.citations, "the answer is still grounded and cited"
    steps = [s for s in r.trace if s["agent"] == "language"]
    assert steps[0]["translated"] is True and steps[-1]["lang"] == lang
    assert r.text.startswith(f"[{lang}] "), "the English answer was translated back"


def test_a_translation_that_fails_gives_the_english_answer_not_nothing():
    b = pivot_brain(fail=True)
    r = b.chat("l3", TA_WINTER, now=NOW)
    assert r.lang == "en" and r.text and r.user_lang == "ta"


def test_a_name_is_never_translated():
    sv = FakeSarvam(table=TABLE)
    b = make_brain(sarvam=sv)
    b.store.save_profile("l4", {"name": "ரமேஷ்", "onboarded": True, "lang": "ta"})
    b.chat("l4", "நமஸ்காரம்", now=NOW)
    r = b.chat("l4", TA_WINTER, now=NOW)
    assert all("ரமேஷ்" not in c[0] for c in sv.calls), "the name never goes to the translator"


def test_the_name_is_used_when_greeting_and_follows_the_reply_language():
    b = make_brain()
    onboard(b, lambda b, d, *u, **k: [b.chat(d, x, now=NOW) for x in u], "l5")
    b.reset("l5")
    hi = b.chat("l5", "नमस्ते", now=NOW)
    assert hi.kind == "greeting" and hi.text.startswith("रमेश शर्मा जी, ")
    en = b.chat("l5", "hello", lang_hint="en", now=NOW)
    assert en.lang == "en" and en.text.startswith("रमेश शर्मा, ") and "जी" not in en.text[:20]


def test_calling_the_device_by_its_name_is_not_part_of_the_question():
    b = make_brain()
    plain = b.chat("l5a", "सर्दियों में क्या खाना चाहिए", now=NOW)
    called = b.chat("l5b", "आचार्य, सर्दियों में क्या खाना चाहिए", now=NOW)
    assert called.user_text == "सर्दियों में क्या खाना चाहिए" and called.kind == plain.kind == "answer"
    just_name = b.chat("l5c", "आचार्य", now=NOW)
    assert just_name.kind in ("greeting", "onboard"), "a bare name is a greeting; a new person is asked who they are"


def test_short_answers_in_the_middle_of_a_flow_keep_the_language_of_the_flow():
    b = make_brain()
    b.chat("l6", "I have a fever", now=NOW)
    r = b.chat("l6", "no", now=NOW)
    assert r.lang == "en" and r.mode == "symptom"
    r = b.chat("l6", "haan", now=NOW)
    assert r.lang == "en", "'haan' inside an English flow must not flip it to Hindi"


def test_the_language_can_change_between_questions():
    b = make_brain()
    assert b.chat("l7", "सर्दियों में क्या खाना चाहिए", now=NOW).lang == "hi"
    assert b.chat("l7", EN_WINTER, now=NOW).lang == "en"
    assert b.chat("l7", "सर्दियों में क्या खाना चाहिए", now=NOW).lang == "hi"


def test_romanised_hindi_is_understood_as_hindi():
    b = make_brain()
    r = b.chat("l8", "mujhe bukhar hai", now=NOW)
    assert r.kind == "symptom_q" and r.lang == "hi"


def test_the_speech_recogniser_hint_decides_between_hindi_and_english_for_latin_text():
    b = make_brain()
    r = b.chat("l9", "hello", lang_hint="en", now=NOW)
    assert r.lang == "en"


@pytest.mark.parametrize("text,category", [
    ("என் மார்பில் கடுமையான வலி", "chest"),
    ("நெஞ்சு வலிக்கிறது", "chest"),
    ("ఛాతిలో నొప్పి", "chest"),
    ("மூச்சு விட முடியவில்லை", "breath"),
    ("ఊపిరి ఆడటం లేదు", "breath"),
    ("நான் வாழ விரும்பவில்லை", "selfharm"),
    ("జీవించాలని లేదు", "selfharm"),
    ("பாம்பு கடித்தது", "snake"),
    ("పాము కరిచింది", "snake"),
])
def test_warning_signs_are_found_in_tamil_and_telugu_without_any_translation(text, category):
    assert detect_red_flag(text) == category


@pytest.mark.parametrize("text", ["எனக்கு நெஞ்சு வலி இல்லை", "నాకు ఛాతి నొప్పి లేదు", TA_WINTER, TE_WINTER, "வணக்கம்", "నమస్కారం"])
def test_ordinary_or_negated_tamil_and_telugu_is_not_an_emergency(text):
    assert detect_red_flag(text) is None


@pytest.mark.parametrize("lang,text,expect", [("ta", "என் மார்பில் கடுமையான வலி", "112"), ("te", "ఛాతిలో నొప్పి", "112"),
                                               ("ta", "நான் வாழ விரும்பவில்லை", "14416"), ("te", "జీవించాలని లేదు", "14416")])
def test_an_emergency_is_answered_in_the_persons_own_language_even_when_translation_is_down(lang, text, expect):
    b = make_brain(sarvam=FakeSarvam(fail=True))                 # the translator is offline
    r = b.chat("l10" + lang + expect, text, now=NOW)
    assert r.kind.startswith("emergency") and r.lang == lang and expect in r.text
    assert r.text == red_flag_message("selfharm" if expect == "14416" else "chest", lang)


def test_a_warning_sign_in_the_middle_of_a_tamil_conversation_still_stops_everything():
    b = pivot_brain()
    b.chat("l11", "நமஸ்காரம்", now=NOW)
    r = b.chat("l11", "நெஞ்சு வலிக்கிறது", now=NOW)
    assert r.kind == "emergency" and r.lang == "ta" and "112" in r.text


def test_all_fixed_safety_messages_exist_in_four_languages():
    for cat in ("chest", "selfharm"):
        for lang in ("hi", "en", "ta", "te"):
            msg = red_flag_message(cat, lang)
            assert msg and ("112" in msg or "14416" in msg)
    assert red_flag_message("chest", "ta") != red_flag_message("chest", "en")
    assert red_flag_message("chest", "te") != red_flag_message("chest", "hi")
