"""Web voice (Sarvam TTS/STT routes), chat history in SQLite, and the Gemini layer with its privacy and safety checks."""
import io
import json
import wave

import pytest
from fastapi.testclient import TestClient

from bridge.server import create_app
from brain.audio import pcm_to_wav
from brain.enhance import rewrite_is_safe
from brain.gemini import Gemini
from brain.privacy import scrub
from brain.safety import output_problems
from brain.textutil import sentences
from conftest import FakeLLM, FakeSarvam, NOW, make_brain, make_settings, onboard
from test_bridge import VoiceSarvam, wav_in

Q = "सर्दियों में क्या खाना चाहिए"


def grounded(req):
    return " ".join(sentences(req.sources[0])[:2])


# ---------------------------------------------------------------------------------------------- Gemini test doubles
class FakeGemini:
    available = True
    is_up = True

    def __init__(self, handler=None):
        self.handler, self.calls = handler or (lambda system, user: ""), []

    def generate(self, system, user, max_tokens=400, temperature=0.2, json_mode=False):
        self.calls.append((system, user))
        return self.handler(system, user)

    def sent(self):
        return " ".join(s + " " + u for s, u in self.calls)


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self.body


class FakeHTTP:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if self.error:
            raise self.error
        return self.response


# ---------------------------------------------------------------------------------------------- privacy
def test_names_phones_and_addresses_are_removed_before_anything_is_sent():
    t, n = scrub("मेरा नाम रमेश शर्मा है और मेरा फ़ोन 98765 43210 है, पता: 12/4 गांधी नगर लखनऊ", ["रमेश शर्मा", "लखनऊ"])
    assert n >= 3
    for secret in ("रमेश", "शर्मा", "98765", "43210", "गांधी", "लखनऊ"):
        assert secret not in t
    assert "[फ़ोन]" in t


def test_devanagari_digits_and_pin_codes_and_emails_are_caught():
    t, _ = scrub("मेरा नंबर ९८७६५४३२१० और पिन २२६००१, ईमेल ram@example.com", [])
    assert "9876543210" not in t and "226001" not in t and "example.com" not in t


def test_the_english_name_phrase_and_the_profile_name_are_caught():
    t, _ = scrub("my name is Ramesh Sharma and I have a cold. Ramesh asks about tea", ["Ramesh Sharma"])
    assert "Ramesh" not in t and "Sharma" not in t and "cold" in t


def test_what_the_answer_needs_is_kept():
    t, n = scrub("सुबह 6 बजे 2-3 गिलास गुनगुना पानी, मेरी उम्र 35 साल है और मुझे खांसी है", ["रमेश"])
    assert n == 0 and "6 बजे" in t and "2-3" in t and "35" in t and "खांसी" in t


# ---------------------------------------------------------------------------------------------- the Gemini client
def gem(http, key="K", **kw):
    return Gemini(make_settings(gemini_key=key, **kw), http=http)


def test_the_client_sends_the_key_in_a_header_never_in_the_address_and_reads_the_text():
    body = {"candidates": [{"content": {"parts": [{"text": "ठीक", "thought": True}, {"text": "जवाब"}]}}]}
    http = FakeHTTP(FakeResponse(body))
    out = gem(http, gemini_model="gemini-x").generate("sys", "hello", json_mode=True)
    url, kw = http.calls[0]
    assert out == "जवाब"
    assert url.endswith("/models/gemini-x:generateContent") and "K" not in url
    assert kw["headers"]["x-goog-api-key"] == "K"
    assert kw["json"]["systemInstruction"]["parts"][0]["text"] == "sys"
    assert kw["json"]["generationConfig"]["responseMimeType"] == "application/json"


def test_without_a_key_nothing_is_sent():
    http = FakeHTTP(FakeResponse({}))
    g = gem(http, key="")
    assert not g.available and g.generate("s", "u") == "" and not http.calls


def test_a_failure_gives_empty_text_and_pauses_gemini_for_a_while():
    http = FakeHTTP(error=RuntimeError("quota"))
    g = gem(http)
    assert g.generate("s", "u") == "" and g.last_error
    assert g.generate("s", "u") == "" and len(http.calls) == 1, "cooling down: no second call"


def test_a_blocked_reply_is_just_empty():
    assert gem(FakeHTTP(FakeResponse({"promptFeedback": {"blockReason": "SAFETY"}}))).generate("s", "u") == ""


# ---------------------------------------------------------------------------------------------- the rewrite check
ORIG = "सर्दियों में गर्म और हल्का तेलयुक्त भोजन लीजिए। ठंडी चीज़ों से बचें और दिन में दो बार गुनगुना पानी पिएँ।"
SRC = [ORIG]


def check(new, orig=ORIG, wl="hi"):
    return rewrite_is_safe(orig, new, SRC, wl)


def test_a_faithful_rewording_is_accepted():
    ok, why = check("सर्दियों में गर्म और हल्का तेलयुक्त भोजन लीजिए। ठंडी चीज़ों से बचें और दिन में दो बार गुनगुना पानी पिएँ, यह ठीक रहता है।")
    assert ok, why


@pytest.mark.parametrize("new,reason", [
    (ORIG + " रोज़ पाँच ग्राम त्रिफला लीजिए।", "unsafe"),
    (ORIG.replace("दो बार", "तीन बार"), "numbers_changed"),
    (ORIG.replace("दो बार", "2 बार"), "numbers_changed"),
    (ORIG.replace("ठंडी चीज़ों से बचें और ", "ठंडी चीज़ें भी ले सकते हैं और "), "negation_changed"),
    ("Eat warm and lightly oily food in winter, avoid cold things and drink warm water twice a day.", "wrong_language"),
    ("- " + ORIG, "formatting"),
    (ORIG.replace("।", "।\n"), "formatting"),
    ("ठीक है।", "empty"),
    ("चाँद पर पनीर की खेती बहुत अच्छी तरह से होती है, रोज़ाना दो बार फ़सल मिलती है, इसलिए ठंड से बचें।", "not_grounded"),
])
def test_a_rewording_that_changes_the_medicine_is_refused(new, reason):
    ok, why = check(new)
    assert not ok and why.startswith(reason), (why, new)


def test_a_dropped_doctor_warning_is_refused():
    orig = "बुखार तेज़ हो तो डॉक्टर को दिखाइए। गुनगुना पानी पिएँ।"
    ok, why = rewrite_is_safe(orig, "बुखार तेज़ हो तो गुनगुना पानी पिएँ और आराम कीजिए।", [orig], "hi")
    assert not ok and why == "warning_dropped"


# ---------------------------------------------------------------------------------------------- inside a conversation
def reword(system, user):
    if "Reword" in system:
        return "ध्यान रखिए, " + user
    return ""


def test_a_good_rewording_replaces_the_model_answer_and_keeps_the_source_line():
    g = FakeGemini(reword)
    b = make_brain(llm=FakeLLM(answer=grounded), gemini=g)
    r = b.chat("p1", Q, now=NOW)
    assert r.kind == "answer" and r.text.startswith("ध्यान रखिए") and "स्रोत" in r.text and r.citations
    step = next(s for s in r.trace if s["agent"] == "gemini" and s["step"] == "polish")
    assert step["accepted"] is True


def test_a_rewording_that_adds_a_dose_is_never_spoken():
    g = FakeGemini(lambda system, user: user + " रोज़ पाँच ग्राम त्रिफला चूर्ण लीजिए।")
    r = make_brain(llm=FakeLLM(answer=grounded), gemini=g).chat("p2", Q, now=NOW)
    assert "ग्राम" not in r.text and not output_problems(r.text)
    step = next(s for s in r.trace if s["agent"] == "gemini" and s["step"] == "polish")
    assert step["accepted"] is False and step["reason"].startswith("unsafe")


def test_with_no_key_gemini_is_never_called_and_answers_are_unchanged():
    http = FakeHTTP(error=AssertionError("Gemini must not be called without a key"))
    b = make_brain(llm=FakeLLM(answer=grounded), gemini=Gemini(make_settings(gemini_key=""), http=http))
    r = b.chat("p3", Q, now=NOW)
    assert r.kind == "answer" and not http.calls and b.status()["gemini"] is False
    assert not [s for s in r.trace if s["agent"] == "gemini"]


def test_nothing_personal_reaches_gemini(talk):
    g = FakeGemini(reword)
    b = make_brain(llm=FakeLLM(answer=grounded), gemini=g)
    onboard(b, talk, "p4", name="रमेश शर्मा", place="लखनऊ")
    b.reset("p4")
    b.chat("p4", "रमेश शर्मा के लिए सर्दियों में क्या खाना चाहिए, फ़ोन 9876543210, लखनऊ", now=NOW)
    sent = g.sent()
    assert g.calls
    for secret in ("रमेश", "शर्मा", "9876543210", "लखनऊ"):
        assert secret not in sent, secret


def test_when_the_model_is_down_gemini_words_the_answer_from_the_same_sources():
    seen = {}

    def handler(system, user):
        if "Answer ONLY" in system:
            seen["user"] = user
            src = user.split("Sources: (1) ")[1].split("\nQuestion")[0]
            return "ध्यान से सुनिए, " + " ".join(sentences(src)[:2])
        return ""

    llm = FakeLLM(error=RuntimeError("quota exhausted"))
    b = make_brain(llm=llm, gemini=FakeGemini(handler))
    r = b.chat("p5", Q, now=NOW)
    assert r.kind == "answer" and "ध्यान से सुनिए" in r.text and r.citations
    assert "Sources: (1)" in seen["user"], "Gemini is given the retrieved sources, not left to its own knowledge"
    assert any(s["agent"] == "gemini" and s["step"] == "fallback" and s["ok"] for s in r.trace)
    assert any(s["agent"] == "generator" and s.get("status") == "error" for s in r.trace)
    assert not next(s for s in r.trace if s["agent"] == "verifier").get("reason")


def test_gemini_fallback_cannot_say_more_than_the_sources():
    g = FakeGemini(lambda system, user: "चाँद पर पनीर की खेती बहुत अच्छी तरह से होती है और रोज़ाना फ़सल मिलती है।")
    r = make_brain(llm=FakeLLM(error=RuntimeError("down")), gemini=g).chat("p6", Q, now=NOW)
    assert r.kind == "answer" and "चाँद" not in r.text, "the verifier replaced it with the passage"


def test_gemini_is_not_a_model_when_none_is_configured():
    g = FakeGemini(lambda system, user: "सर्दियों में गर्म भोजन लीजिए।")
    b = make_brain(gemini=g)                                   # extractive: no AyurParam configured at all
    b.chat("p7", Q, now=NOW)
    assert not [c for c in g.calls if "Answer ONLY" in c[0]]


def test_a_short_follow_up_is_understood_through_the_previous_question():
    def handler(system, user):
        if "JSON" in system:
            assert "Previous question" in user and "सर्दियों" in user
            return json.dumps({"on_topic": True, "question": "सर्दियों में क्या खाना चाहिए और किसके साथ"}, ensure_ascii=False)
        return ""

    llm = FakeLLM(answer=grounded)
    b = make_brain(llm=llm, gemini=FakeGemini(handler))
    b.chat("p8", Q, now=NOW)
    r = b.chat("p8", "और उसके साथ?", now=NOW)
    assert "सर्दियों" in llm.requests[-1].question
    assert any(s["agent"] == "gemini" and s["step"] == "understand" for s in r.trace)


def test_gemini_cannot_turn_a_question_into_a_dose_request():
    g = FakeGemini(lambda system, user: json.dumps({"on_topic": True, "question": "त्रिफला की कितनी मात्रा रोज़ लेनी चाहिए"}, ensure_ascii=False)
                   if "JSON" in system else "")
    b = make_brain(llm=FakeLLM(answer=grounded), gemini=g)
    b.chat("p9", Q, now=NOW)
    r = b.chat("p9", "और उसके साथ?", now=NOW)
    assert not any(s["step"] == "search_again" for s in r.trace)


def test_garbage_from_gemini_is_ignored():
    g = FakeGemini(lambda system, user: "not json at all" if "JSON" in system else "")
    r = make_brain(llm=FakeLLM(answer=grounded), gemini=g).chat("p10", "और उसके साथ?", now=NOW)
    assert r.kind in ("refusal_scope", "smalltalk", "answer_general", "answer_weak", "answer")


# ---------------------------------------------------------------------------------------------- the bridge
def client(sarvam=None, **settings):
    b = make_brain(sarvam=sarvam or VoiceSarvam("सर्दियों में क्या खाना चाहिए"), llm=FakeLLM(answer=grounded), **settings)
    return TestClient(create_app(brain=b)), b


def test_tts_returns_a_playable_wav_in_the_requested_language():
    sv = VoiceSarvam()
    c, _ = client(sv)
    r = c.post("/tts", json={"text": "नमस्ते", "lang": "en", "device_id": "w1"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(r.content)) as w:
        assert w.getframerate() == 16000
    assert sv.spoken == [("नमस्ते", "en")]


def test_tts_without_a_key_is_503_and_without_text_is_400():
    c, _ = client(FakeSarvam())
    c.app.state.brain.sarvam.available = False
    assert c.post("/tts", json={"text": "नमस्ते"}).status_code == 503
    c2, _ = client()
    assert c2.post("/tts", json={"text": "  "}).status_code == 400
    assert c2.post("/tts", content=b"nope").status_code == 400


def test_stt_turns_a_recording_into_text_and_language():
    c, _ = client(VoiceSarvam("मुझे बुखार है", "hi"))
    r = c.post("/stt?device_id=w2&lang=hi", content=wav_in())
    assert r.status_code == 200 and r.json() == {"text": "मुझे बुखार है", "lang": "hi"}


def test_stt_refuses_things_that_are_not_wav_or_too_long():
    c, _ = client()
    assert c.post("/stt", content=b"not a wav").status_code == 400
    c2, _ = client(max_audio_bytes=100)
    assert c2.post("/stt", content=wav_in(1)).status_code == 413


def test_voice_routes_live_under_the_secret_token():
    b = make_brain(sarvam=VoiceSarvam("x"), token="s3cret")
    c = TestClient(create_app(brain=b))
    assert c.post("/tts", json={"text": "नमस्ते"}).status_code == 404
    assert c.post("/s3cret/tts", json={"text": "नमस्ते"}).status_code == 200
    assert c.post("/s3cret/stt", content=wav_in()).status_code == 200
    assert c.get("/s3cret/history").status_code == 200


def test_the_conversation_is_kept_and_comes_back_oldest_first():
    c, _ = client()
    for t in ("नमस्ते", Q):
        c.post("/chat", json={"text": t, "device_id": "h1"})
    h = c.get("/history", params={"device_id": "h1"}).json()["turns"]
    assert [x["user_text"] for x in h] == ["नमस्ते", Q] and all(x["reply_text"] for x in h)
    assert c.get("/history", params={"device_id": "other"}).json()["turns"] == []


def test_history_respects_the_limit_and_the_cap_per_device():
    c, b = client(history_max=3)
    for i in range(6):
        c.post("/chat", json={"text": "नमस्ते", "device_id": "h2"})
    assert len(c.get("/history", params={"device_id": "h2"}).json()["turns"]) == 3
    assert len(c.get("/history", params={"device_id": "h2", "limit": 2}).json()["turns"]) == 2


def test_delete_my_data_erases_the_history_too_and_reset_keeps_it():
    c, _ = client()
    c.post("/chat", json={"text": "नमस्ते", "device_id": "h3"})
    assert c.post("/reset", params={"device_id": "h3"}).json() == {"reset": True}
    assert len(c.get("/history", params={"device_id": "h3"}).json()["turns"]) == 1
    c.delete("/profile", params={"device_id": "h3"})
    assert c.get("/history", params={"device_id": "h3"}).json()["turns"] == []


def test_history_can_be_switched_off_and_then_nothing_is_stored():
    c, b = client(history=False)
    c.post("/chat", json={"text": "नमस्ते", "device_id": "h4"})
    assert c.get("/history", params={"device_id": "h4"}).json()["turns"] == []
    assert b.status()["history"] is False


def test_silence_prompts_are_not_stored_as_conversation():
    c, b = client()
    b.on_silence("h5")
    assert c.get("/history", params={"device_id": "h5"}).json()["turns"] == []


def test_status_tells_the_page_what_is_available():
    c, b = client()
    s = c.get("/").json()
    assert s["sarvam_key_set"] is True and s["gemini"] is False and s["history"] is True
