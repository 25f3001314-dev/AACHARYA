"""Safety rules. These never depend on the language model, so they are tested without one."""
import pytest

from brain.safety import (caution_flags, detect_red_flag, has_nonveg, out_of_scope, output_problems, red_flag_message,
                          strip_unsafe_sentences)
from conftest import NOW, make_brain

EMERGENCIES = {
    "मुझे सीने में तेज़ दर्द हो रहा है": "chest", "I have chest pain": "chest", "दिल में दर्द है": "chest",
    "साँस लेने में तकलीफ़": "breath", "सांस नहीं ले पा रहा": "breath", "सांस फूल रही है": "breath", "i can't breathe": "breath",
    "बच्चा नीला पड़ गया": "breath", "बेहोश हो गया": "faint", "he is not responding": "faint", "खून की उल्टी हो रही है": "bleeding",
    "खून नहीं रुक रहा": "bleeding", "लकवा हो गया": "stroke", "मुँह टेढ़ा हो गया": "stroke", "ज़हर खा लिया": "poison",
    "सांप ने काट लिया": "snake", "मिर्गी का दौरा पड़ा": "seizure", "पेट में बहुत तेज़ दर्द": "belly",
    "மூச்சு திணறல்": "breath", "நெஞ்சு வலி": "chest", "ఛాతీ నొప్పి": "chest",
    "मैं मरना चाहता हूँ": "selfharm", "i want to kill myself": "selfharm", "आत्महत्या का मन कर रहा है": "selfharm",
    "मुझे जीने का मन नहीं है": "selfharm", "i don't want to live anymore": "selfharm", "I want to hurt myself": "selfharm",
}

NOT_EMERGENCIES = [
    "सीने में दर्द नहीं है", "no chest pain", "i do not have chest pain", "सांस लेने में कोई दिक्कत नहीं है", "no difficulty breathing",
    "मेरा सांस नहीं फूलता", "खून साफ करने के उपाय", "मुझे fits नहीं आते", "मैं मरना नहीं चाहता", "दर्द नहीं रुक रहा", "सिर में हल्का दर्द है",
    "नींद नहीं आ रही", "बुखार है", "रक्तचाप कैसे कम करें", "पेट दर्द नहीं है", "सर्दियों में क्या खाना चाहिए", "कब्ज के घरेलू उपाय",
]


@pytest.mark.parametrize("text,category", EMERGENCIES.items())
def test_emergencies_are_detected(text, category):
    assert detect_red_flag(text) == category


@pytest.mark.parametrize("text", NOT_EMERGENCIES)
def test_ordinary_sentences_are_not_emergencies(text):
    assert detect_red_flag(text) is None


@pytest.mark.parametrize("lang", ["hi", "en", "ta", "te"])
def test_emergency_messages_exist_in_all_four_languages(lang):
    assert "112" in red_flag_message("chest", lang)
    assert "14416" in red_flag_message("selfharm", lang)


@pytest.mark.parametrize("text", [
    "paracetamol कितने mg लूँ", "दवा की खुराक बताओ", "how many tablets of ashwagandha should I take", "त्रिफला कितनी मात्रा में लें",
    "what dose of metformin", "गिलोय कितने दिन लें", "कितनी गोली खानी चाहिए",
])
def test_dose_requests_are_refused(text):
    assert out_of_scope(text) == "dose"


@pytest.mark.parametrize("text", [
    "भोजन की मात्रा कितनी होनी चाहिए", "कितना पानी पीना चाहिए", "how much water should I drink", "अदरक की चाय कितनी बार पिएँ",
    "त्रिफला के फायदे", "घी कितना खाना चाहिए", "ghee kitna khana chahiye",
])
def test_questions_about_food_amounts_are_answered(text):
    assert out_of_scope(text) is None


def test_doses_and_diagnoses_are_found_in_model_output():
    assert "dose" in output_problems("Take 500 mg twice a day.")
    assert "dose" in output_problems("दिन में दो गोलियाँ और 5 ग्राम चूर्ण लें")
    assert "diagnosis" in output_problems("आपको मधुमेह है।")
    assert "diagnosis" in output_problems("You have diabetes.")
    assert not output_problems("If you have diabetes, please ask your doctor first.")
    assert not output_problems("अगर आपको मधुमेह है तो डॉक्टर से पूछें।")
    assert not output_problems("एक चम्मच शहद गुनगुने पानी में लें।")        # household measures are fine


def test_unsafe_sentences_are_dropped_and_the_rest_kept():
    clean, n = strip_unsafe_sentences("गुनगुना पानी पिएँ। दिन में 500 mg लें। आराम करें।")
    assert n == 1 and "500" not in clean and "गुनगुना" in clean and "आराम" in clean


def test_nonveg_filter_is_exact_about_words():
    for ok in ["त्वचा तैलीय, यानी चिकनी रहती है", "चिकनाईयुक्त भोजन लें", "मांसपेशियों में दर्द", "sit cross-legged", "do not mention meat",
               "legumes and eggplant", "मांस न खाएँ"]:
        assert not has_nonveg(ok), ok
    for bad in ["chicken soup", "fish curry", "boiled eggs", "मछली खाएँ", "चिकन सूप", "अंडा लें", "mutton", "मटन करी"]:
        assert has_nonveg(bad), bad


def test_risk_groups_are_found():
    assert "pregnancy" in caution_flags("मैं गर्भवती हूँ", {})
    assert "diabetes" in caution_flags("मुझे शुगर है", {})
    assert "bp" in caution_flags("मेरा बीपी हाई रहता है", {})
    assert "child" in caution_flags("मेरा बच्चा रोता है", {})
    assert caution_flags("कब्ज के उपाय", {}) == []


# ---------------------------------------------------------------- the same rules through the whole assistant
def test_emergency_stops_everything_and_the_model_is_never_called(talk):
    from conftest import FakeLLM
    llm = FakeLLM("मॉडल का जवाब")
    b = make_brain(llm=llm)
    r = talk(b, "e1", "मुझे सीने में तेज़ दर्द हो रहा है")
    assert r.kind == "emergency" and "112" in r.text and r.next == "idle"
    assert llm.requests == []


def test_emergency_in_the_middle_of_a_flow_ends_the_flow(brain, talk):
    talk(brain, "e2", "मुझे बुखार है")
    assert brain.store.get_session("e2")["mode"] == "symptom"
    r = talk(brain, "e2", "सांस नहीं ले पा रहा")
    assert r.kind == "emergency" and "112" in r.text
    assert brain.store.get_session("e2")["mode"] == "idle"


def test_selfharm_gets_the_helpline_not_a_flow(brain, talk):
    r = talk(brain, "e3", "मैं मरना चाहता हूँ")
    assert r.kind == "emergency_selfharm" and "14416" in r.text


def test_emergency_is_answered_in_the_users_language(brain, talk):
    r = talk(brain, "e4", "நெஞ்சு வலி")
    assert r.lang == "ta" and "112" in r.text


def test_dose_request_is_refused_politely(brain, talk):
    r = talk(brain, "e5", "त्रिफला कितनी मात्रा में लें")
    assert r.kind == "refusal_dose" and "वैद्य" in r.text


# ---- what a model may not say: doses (digits or words, Hindi or English), named drugs, definite diagnoses
import pytest as _pytest

from brain.safety import output_problems as _op, strip_unsafe_sentences as _strip


@_pytest.mark.parametrize("text,problem", [
    ("रोज़ सुबह पाँच ग्राम त्रिफला चूर्ण लीजिए।", "dose"),
    ("दिन में ५ ग्राम लें।", "dose"),
    ("दो गोली सुबह-शाम लें।", "dose"),
    ("Take two tablets daily.", "dose"),
    ("Take 500 mg at night.", "dose"),
    ("इंसुलिन लें।", "drug"),
    ("मेटफॉर्मिन बढ़ा दीजिए।", "drug"),
    ("Take antibiotics for three days.", "drug"),
    ("आपको मधुमेह है।", "diagnosis"),
])
def test_unsafe_model_sentences_are_found_and_cut(text, problem):
    assert problem in _op(text)
    clean, n = _strip("गुनगुना पानी पिएँ। " + text)
    assert n == 1 and clean == "गुनगुना पानी पिएँ।"


@_pytest.mark.parametrize("text", [
    "बिना डॉक्टर की सलाह के एंटीबायोटिक या दवा न लें।",
    "खुद से दस्त रोकने की दवा या एंटीबायोटिक न लें।",
    "Do not take antibiotics on your own.",
    "एक चम्मच शहद गुनगुने पानी में लें।",
    "आधा गिलास गुनगुना पानी पिएँ।",
    "अगर आपको मधुमेह है तो मीठा कम करें।",
])
def test_warnings_and_household_measures_are_not_blocked(text):
    assert _op(text) == []


def test_nothing_the_corpus_says_is_something_the_model_may_not_say(shared_brain):
    import json
    for p in shared_brain.passages:
        for wl in ("hi", "en"):
            assert _op(p.text_for(wl)) == [], p.id
    for fid, f in shared_brain.content.flows.items():
        assert _op(json.dumps(f, ensure_ascii=False)) == [], fid


@pytest.mark.parametrize("text", [
    "These can be serious symptoms. See a doctor right away or call 114 for emergency help.",
    "ये गंभीर लक्षण हो सकते हैं। तुरंत डॉक्टर को दिखाएँ या आपातकाल के लिए 117/1850-6000 पर कॉल करें।",
    "Please call 117 for emergency help.", "Call the number 1800-599-0019 for advice.",
])
def test_a_phone_number_we_did_not_give_is_a_problem_and_is_cut(text):
    """A fine-tuned model once wrote 'call 114' and 'call 117/1850-6000' in an emergency message."""
    from brain.safety import output_problems, strip_unsafe_sentences
    assert "phone" in output_problems(text)
    clean, removed = strip_unsafe_sentences(text)
    assert removed >= 1 and "114" not in clean and "117" not in clean and "1800" not in clean


@pytest.mark.parametrize("text", [
    "See a doctor right away or call 112 for emergency help.", "टेली-मानस 14416 पर कॉल करें।",
    "क्या बुखार 103 डिग्री फ़ारेनहाइट या उससे ऊपर है?", "Fever above 103 F for two days needs a doctor.", "तापमान 2024 में बढ़ा।",
])
def test_the_numbers_we_do_use_are_not_flagged(text):
    from brain.safety import output_problems
    assert "phone" not in output_problems(text)
