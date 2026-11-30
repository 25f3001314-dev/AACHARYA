"""What does a sentence ask for? Plain rules, so the table of examples is the specification."""
import pytest

from conftest import NOW, make_brain

CASES = [
    # (utterance, intent, flow or None)
    ("नमस्ते", "greeting", None), ("hello", "greeting", None), ("धन्यवाद", "thanks", None), ("bye", "bye", None),
    ("तुम क्या कर सकते हो", "help", None), ("तुम कौन हो", "identity", None), ("what can you do", "help", None),
    ("मेरी प्रकृति क्या है", "prakriti_query", None), ("मेरा नाम क्या है", "name_query", None),
    ("प्रकृति परीक्षण करो", "ptest_start", None), ("test my prakriti", "ptest_start", None),
    ("मेरा डेटा मिटा दो", "delete", None), ("delete my data", "delete", None), ("सेटअप", "setup", None),
    # a problem the person has
    ("मुझे बुखार है", "symptom", "fever"), ("मुझे सिरदर्द है", "symptom", "headache"), ("सिरदर्द", "symptom", "headache"),
    ("मुझे कब्ज है", "symptom", "constipation"), ("मेरी कमर में दर्द है", "symptom", "back_pain"), ("i have a headache", "symptom", "headache"),
    ("मुझे नींद नहीं आती", "symptom", "insomnia"), ("मुझे चक्कर आ रहे हैं", "symptom", "dizziness"),
    # general questions about the same things go to retrieval
    ("खाँसी के घरेलू उपाय क्या हैं", "knowledge", None), ("बुखार क्या होता है", "knowledge", None),
    ("सर्दियों में क्या खाना चाहिए", "knowledge", None), ("what is prakriti", "knowledge", None), ("घी के फायदे क्या हैं", "knowledge", None),
    # yoga
    ("कमर दर्द के लिए योग", "yoga", None), ("तनाव कम करने के लिए प्राणायाम बताओ", "yoga", None), ("योग क्या है", "knowledge", None),
    # not ours
    ("आज का मौसम कैसा रहेगा", "offtopic", None), ("मौसम कैसा है आज", "offtopic", None), ("क्रिकेट का स्कोर क्या है", "offtopic", None),
    ("tell me a joke", "offtopic", None), ("देश का प्रधानमंत्री कौन है", "offtopic", None), ("write a python program", "offtopic", None),
    ("नहीं", "bare_answer", None), ("हाँ", "bare_answer", None),
    # words that look off-topic but are about health or about the season are not turned away
    ("बदलते मौसम में क्या खाएँ", "knowledge", None), ("आज मौसम बदल रहा है क्या खाऊँ", "knowledge", None),
    ("क्रिकेट खेलते समय कंधे में दर्द है", "knowledge", None),
]


def _classify(b, text, dev="r1", expecting=False):
    turn = b._new_turn(dev, text, None, NOW)
    b.language.inbound(turn)
    return b.router.classify(turn, expecting_answer=expecting)


@pytest.mark.parametrize("text,intent,flow", CASES)
def test_intent(shared_brain, text, intent, flow):
    d = _classify(shared_brain, text)
    assert d["intent"] == intent, d
    if flow:
        assert d["flow"] == flow, d


def test_resume_beats_start_when_a_test_is_paused():
    b = make_brain()
    b.store.save_session("r2", {"paused": {"mode": "ptest", "state": {"order": ["K1"], "i": 0, "answers": {}}}})
    assert _classify(b, "प्रकृति परीक्षण जारी रखो", "r2")["intent"] == "ptest_resume"
    assert _classify(b, "प्रकृति परीक्षण करो", "r2")["intent"] == "ptest_start"


def test_while_a_question_is_pending_only_clear_new_requests_count(shared_brain):
    assert _classify(shared_brain, "हाँ", expecting=True)["intent"] == "unknown"
    assert _classify(shared_brain, "थोड़ा सा", expecting=True)["intent"] == "unknown"
    assert _classify(shared_brain, "मुझे बुखार है", expecting=True)["intent"] == "symptom"


def test_offtopic_kinds(shared_brain):
    r = shared_brain.router
    assert r.offtopic("आज का मौसम कैसा है") == "weather"
    assert r.offtopic("what is the weather today") == "weather"
    assert r.offtopic("क्रिकेट कौन जीता") == "other"
    assert r.offtopic("बरसात में क्या खाएँ") is None
    assert r.offtopic("गर्मी में पानी कितना पिएँ") is None
