"""Understanding short replies: yes/no, age, name, how long."""
import pytest

from brain.nlu import parse_age, parse_duration_days, parse_name, parse_yesno

YESNO = {
    # answers
    "हाँ": "yes", "हां जी": "yes", "जी हाँ": "yes", "yes": "yes", "haan": "yes", "बिल्कुल": "yes", "ठीक है": "yes", "है": "yes",
    "होता है": "yes", "कभी कभी होता है": "yes", "नहीं": "no", "नहीं नहीं": "no", "जी नहीं": "no", "no": "no", "nahi": "no",
    "बिल्कुल नहीं": "no", "नहीं होता": "no", "हाँ मुझे पिछले तीन दिन से बुखार है": "yes", "नहीं मुझे ऐसा कुछ नहीं लगता": "no",
    "हाँ नींद नहीं आती": "yes", "हाँ नहीं": None, "मुझे नहीं पता": "skip", "पता नहीं": "skip", "छोड़ो": "stop", "इसको रहने दें": "stop", "आगे": "skip", "बाद में": "stop",
    "रुको": "stop", "stop": "stop", "बस": "stop", "फिर से बोलो": "repeat", "दोबारा": "repeat", "क्या": "repeat",
    "क्या कहा": "repeat", "kya": "repeat", "repeat please": "repeat",
    # a new question or a statement is NOT an answer, even though it contains क्या / है / ठीक / न
    "बदलते मौसम में क्या खाएँ": None, "सर्दियों में क्या खाना चाहिए": None, "मौसम कैसा है": None, "आज क्या खाऊँ": None,
    "मुझे नींद न आने की समस्या है": None, "मेरा नाम रमेश है": None, "आगे झुकने पर दर्द होता है": None, "बस थोड़ा सा सिरदर्द है": None,
    "what should I eat in winter": None, "is it right to sleep in the afternoon": None,
}


@pytest.mark.parametrize("text,expected", YESNO.items())
def test_yesno(text, expected):
    assert parse_yesno(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("पैंतीस साल", 35), ("35", 35), ("मेरी उम्र 42 साल है", 42), ("thirty five", 35), ("twenty", 20), ("मैं 8 साल का हूँ", 8),
    ("सत्तर", 70), ("बाईस साल का हूँ", 22), ("एक सौ पाँच", 105), ("मुझे नहीं पता", None), ("999", None), ("0", None),
    ("दो सौ", None),
])
def test_age(text, expected):
    assert parse_age(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("मेरा नाम रमेश शर्मा है", "रमेश शर्मा"), ("my name is Ramesh", "Ramesh"), ("रमेश", "रमेश"), ("मैं सुरेश हूँ", "सुरेश"),
    ("नाम राधा", "राधा"), ("जी मेरा नाम अंजलि है", "अंजलि"), ("I am Priya Nair", "Priya Nair"), ("mera naam Aman hai", "Aman"),
    ("हाँ", None), ("क्या", None),
])
def test_name(text, expected):
    assert parse_name(text) == expected


@pytest.mark.parametrize("text,days", [
    ("तीन दिन से", 3), ("एक हफ्ते से", 7), ("दो हफ़्ते", 14), ("पाँच दिन", 5), ("कल से", 1), ("आज सुबह से", 0), ("one month", 30),
    ("3 days", 3), ("दो महीने से", 60), ("पिछले साल से", 365), ("कुछ घंटों से", 0.2), ("बहुत दिनों से", 30), ("कई दिनों से", 4),
])
def test_duration(text, days):
    assert parse_duration_days(text) == days


def test_duration_unknown():
    assert parse_duration_days("पता नहीं") is None
    assert parse_duration_days("") is None
