"""
The words people actually type.

From the live site on 10 Dec: "hii" and "nmaste" were answered with "that is outside what I can help with", and a
plain "nhi" to a yes/no question did the same. Locally they worked — because Gemini was on there and read the
intent. That is the wrong place for this job: Gemini took 4.7 seconds to recognise "hii", costs money, and is off
whenever the key is missing or the service is down. A greeting and a "no" must work with nothing switched on.
"""
import pytest

from brain.nlu import extract_name_statement, is_greeting, is_thanks_or_bye, parse_yesno
from conftest import make_brain, NOW


@pytest.mark.parametrize("t", ["hi", "hii", "hiii", "hey", "heyy", "helo", "hllo", "hello", "hlo",
                               "hy", "hyy", "hlw", "hiya", "heya", "hola",
                               "namaste", "namste", "nmaste", "nmste", "namaskar", "namaskaar", "pranam",
                               "नमस्ते", "नमस्कार", "प्रणाम"])
def test_a_greeting_is_recognised_however_it_is_spelled(t):
    assert is_greeting(t)


@pytest.mark.parametrize("t", ["सर्दियों में क्या खाना चाहिए", "मुझे बुखार है", "कब्ज के लिए क्या करें"])
def test_an_ordinary_question_is_not_a_greeting(t):
    assert not is_greeting(t)


@pytest.mark.parametrize("t", ["nhi", "nhii", "nhin", "nahi", "nahin", "nai", "no", "nope", "नहीं", "नही", "ना"])
def test_no_is_understood_however_it_is_spelled(t):
    assert parse_yesno(t) == "no"


@pytest.mark.parametrize("t", ["haan", "haa", "hn", "ha", "ji", "jii", "yes", "yeah", "ya", "ok", "okk", "हाँ", "जी"])
def test_yes_is_understood_however_it_is_spelled(t):
    assert parse_yesno(t) == "yes"


@pytest.mark.parametrize("t", ["thanks", "thanx", "thx", "धन्यवाद"])
def test_thanks_is_understood(t):
    assert is_thanks_or_bye(t) == "thanks"


@pytest.mark.parametrize("t", ["nmaste", "hii", "hyy", "hy", "hlw", "namste", "helo", "hello"])
def test_a_greeting_is_never_taken_as_a_persons_name(t):
    """Answering "what is your name?" with another greeting left Aacharya calling the person "Nmaste"."""
    assert extract_name_statement(t) is None


def test_a_real_name_is_still_a_name():
    assert extract_name_statement("मेरा नाम अमित है") == "अमित"


def test_a_squeezed_word_is_only_tried_in_addition_to_the_word_as_typed():
    """Collapsing doubled letters must not turn an ordinary word into a command. ("sorry" is deliberately a
    "say that again", so it is not the word to test this with.)"""
    assert parse_yesno("khaana") is None
    assert parse_yesno("bhookh") is None
    assert not is_greeting("hill station")
    assert not is_greeting("heel")


def test_greeting_and_no_work_with_gemini_switched_off(monkeypatch):
    """The production case: no Gemini key, so nothing but the word lists."""
    monkeypatch.setenv("AACHARYA_GEMINI_ROLES", "")
    b = make_brain()
    assert b.chat("t1", "hii", now=NOW).kind != "refusal_scope"
    b.chat("t2", "मेरी प्रकृति क्या है", now=NOW)
    assert b.chat("t2", "nhi", now=NOW).kind != "refusal_scope"


@pytest.mark.parametrize("t", ["nm aste", "na maste", "nam aste", "hel lo", "namas te"])
def test_a_greeting_broken_by_a_stray_space_is_still_a_greeting(t):
    """A thumb puts a space in the middle of a word often enough that treating the halves as separate words loses
    the greeting entirely, and the person gets "that is outside what I can help with" for saying hello."""
    assert is_greeting(t)


@pytest.mark.parametrize("t,want", [("na hi", "no"), ("nah i", "no"), ("ha an", "yes")])
def test_a_yes_or_no_broken_by_a_stray_space_is_still_understood(t, want):
    assert parse_yesno(t) == want


def test_joining_words_does_not_invent_a_greeting_or_an_answer():
    """Only two or three short tokens are joined, and only against the word lists — a sentence is never glued."""
    assert not is_greeting("hill station")
    assert not is_greeting("सर्दियों में क्या खाना चाहिए")
    assert parse_yesno("sardi me kya khaye") is None
    assert parse_yesno("naak band hai") is None
