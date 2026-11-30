"""The bridge server: WAV in, WAV out, one conversation per device, and the keychain's headers."""
import io
import urllib.parse
import wave

import pytest
from fastapi.testclient import TestClient

from bridge.server import create_app, device_id_from, Limiter
from brain.audio import pcm_to_wav
from conftest import FakeSarvam, make_brain, make_settings


def wav_in(seconds=0.2):
    return pcm_to_wav(b"\x00\x00" * int(16000 * seconds), 16000)


class VoiceSarvam(FakeSarvam):
    """Speech-to-text returns what the test says was spoken; text-to-speech returns a short valid WAV."""

    def __init__(self, heard="", lang="hi", tts_ok=True):
        super().__init__()
        self.heard, self.lang, self.tts_ok, self.spoken = heard, lang, tts_ok, []

    def stt(self, wav, language_code="unknown"):
        return self.heard, (self.lang if self.heard else None)

    def tts(self, text, lang="hi"):
        self.spoken.append((text, lang))
        return pcm_to_wav(b"\x01\x00" * 800, 16000) if self.tts_ok else b""


def client(sarvam=None, **settings):
    sarvam = sarvam or VoiceSarvam("सर्दियों में क्या खाना चाहिए")
    b = make_brain(sarvam=sarvam, **settings)
    return TestClient(create_app(brain=b)), b, sarvam


def test_a_spoken_question_comes_back_as_a_wav_with_the_keychain_headers():
    c, b, sv = client()
    r = c.post("/ask", content=wav_in(), headers={"X-Device-Id": "AABBCCDDEEFF"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(r.content)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
    assert r.headers["x-aacharya-next"] in ("listen", "idle") and r.headers["x-aacharya-lang"] == "hi"
    assert "हेमंत" in urllib.parse.unquote(r.headers["text"]) or "सर्दी" in urllib.parse.unquote(r.headers["text"])
    assert sv.spoken and sv.spoken[0][1] == "hi"


def test_a_question_that_asks_something_back_tells_the_keychain_to_listen():
    c, b, sv = client(VoiceSarvam("मुझे बुखार है"))
    r = c.post("/ask", content=wav_in(), headers={"X-Device-Id": "dev1"})
    assert r.headers["x-aacharya-next"] == "listen" and r.headers["x-aacharya-kind"] == "symptom_q"


def test_each_device_has_its_own_conversation():
    sv = VoiceSarvam("मुझे बुखार है")
    c, b, _ = client(sv)
    c.post("/ask", content=wav_in(), headers={"X-Device-Id": "devA"})
    sv.heard = "सर्दियों में क्या खाना चाहिए"
    c.post("/ask", content=wav_in(), headers={"X-Device-Id": "devB"})
    assert b.store.get_session("devA")["mode"] == "symptom"
    assert b.store.get_session("devB").get("mode", "idle") == "idle"


def test_nothing_heard_means_the_brain_asks_again_then_waits():
    sv = VoiceSarvam("मुझे बुखार है")
    c, b, _ = client(sv)
    c.post("/ask", content=wav_in(), headers={"X-Device-Id": "dev2"})
    sv.heard = ""
    r1 = c.post("/ask", content=wav_in(), headers={"X-Device-Id": "dev2"})
    assert r1.headers["x-aacharya-next"] == "listen"
    r2 = c.post("/ask", content=wav_in(), headers={"X-Device-Id": "dev2"})
    assert r2.headers["x-aacharya-next"] == "idle" and r2.headers["x-aacharya-kind"] == "silence"


def test_last_plays_the_previous_answer_again_without_asking_the_brain_again():
    c, b, sv = client()
    first = c.post("/ask", content=wav_in(), headers={"X-Device-Id": "dev3"})
    turns = b.store.get_session("dev3")["turns"]
    again = c.get("/last", headers={"X-Device-Id": "dev3"})
    assert again.status_code == 200 and again.content == first.content
    assert again.headers["x-aacharya-next"] == "idle"
    assert b.store.get_session("dev3")["turns"] == turns
    assert c.get("/last", headers={"X-Device-Id": "never-asked"}).status_code == 404


def test_the_reply_is_spoken_in_the_language_of_the_question():
    c, b, sv = client(VoiceSarvam("what should I eat in winter", lang="en"))
    r = c.post("/ask", content=wav_in(), headers={"X-Device-Id": "dev4"})
    assert r.headers["x-aacharya-lang"] == "en" and sv.spoken[-1][1] == "en"


def test_bad_requests_are_refused_clearly():
    c, b, sv = client()
    assert c.post("/ask", content=b"not a wav", headers={"X-Device-Id": "x"}).status_code == 400
    big = pcm_to_wav(b"\x00\x00" * 1_200_000, 16000)
    assert c.post("/ask", content=big, headers={"X-Device-Id": "x"}).status_code == 413
    sv.tts_ok = False
    assert c.post("/ask", content=wav_in(), headers={"X-Device-Id": "x"}).status_code == 502


def test_without_a_sarvam_key_the_keychain_gets_a_clear_error_but_the_web_chat_still_works():
    sv = VoiceSarvam()
    sv.available = False
    c, b, _ = client(sv)
    assert c.post("/ask", content=wav_in(), headers={"X-Device-Id": "x"}).status_code == 503
    r = c.post("/chat", json={"text": "सर्दियों में क्या खाना चाहिए", "device_id": "web1"})
    assert r.status_code == 200 and r.json()["kind"] == "answer"


def test_chat_returns_the_reply_with_citations_and_the_agent_trace():
    c, b, sv = client()
    r = c.post("/chat", json={"text": "सर्दियों में क्या खाना चाहिए", "device_id": "web2"}).json()
    assert r["kind"] == "answer" and r["citations"] and r["citations"][0]["work"]
    assert {"language", "safety", "router", "retriever", "generator", "verifier"} <= {s["agent"] for s in r["trace"]}
    assert r["lang"] == "hi" and r["user_text"]
    assert r["next"] == "listen", "a new person is asked, once, to introduce themselves"


def test_chat_rejects_bad_json_and_ignores_unknown_languages():
    c, b, sv = client()
    assert c.post("/chat", content=b"nope", headers={"Content-Type": "application/json"}).status_code == 400
    assert c.post("/chat", json=[1, 2]).status_code == 400
    r = c.post("/chat", json={"text": "नमस्ते", "device_id": "w", "lang": "xx"})
    assert r.status_code == 200


def test_the_profile_can_be_read_and_erased():
    c, b, sv = client()
    for t in ("नमस्ते", "मेरा नाम रमेश है", "चालीस साल", "शाकाहारी", "लखनऊ"):
        c.post("/chat", json={"text": t, "device_id": "web3"})
    assert c.get("/profile", params={"device_id": "web3"}).json()["name"] == "रमेश"
    assert c.delete("/profile", params={"device_id": "web3"}).json() == {"deleted": True}
    assert c.get("/profile", params={"device_id": "web3"}).json() == {}


def test_a_token_puts_every_route_under_a_secret_path():
    b = make_brain(sarvam=VoiceSarvam("सर्दियों में क्या खाना चाहिए"), token="s3cret")
    c = TestClient(create_app(brain=b))
    assert c.get("/").json() == {"ok": True}
    assert c.post("/ask", content=wav_in(), headers={"X-Device-Id": "d"}).status_code == 404
    assert c.post("/chat", json={"text": "नमस्ते"}).status_code == 404
    assert c.post("/s3cret/ask", content=wav_in(), headers={"X-Device-Id": "d"}).status_code == 200
    assert "version" in c.get("/s3cret/").json()


def test_too_many_requests_from_one_device_are_slowed_down():
    c, b, sv = client()
    codes = [c.post("/chat", json={"text": "नमस्ते", "device_id": "spam"}).status_code for _ in range(45)]
    assert codes.count(429) >= 3 and codes[0] == 200
    assert c.post("/chat", json={"text": "नमस्ते", "device_id": "calm"}).status_code == 200


def test_device_ids_are_cleaned():
    assert device_id_from("AA:BB:CC") == "AA:BB:CC"
    assert device_id_from("../../etc/passwd") == "....etcpasswd"
    assert device_id_from("") == "anonymous" and device_id_from(None) == "anonymous"
    assert len(device_id_from("x" * 500)) == 64


def test_the_limiter_forgets_after_a_minute(monkeypatch):
    import bridge.server as srv
    lim = Limiter(per_minute=2)
    t = [1000.0]
    monkeypatch.setattr(srv.time, "monotonic", lambda: t[0])
    assert lim.allow("a") and lim.allow("a") and not lim.allow("a")
    t[0] += 61
    assert lim.allow("a")


def test_the_web_demo_page_is_served_and_is_valid_javascript(tmp_path):
    import re, subprocess, shutil
    c, b, sv = client()
    r = c.get("/app")
    assert r.status_code == 200 and "आचार्य" in r.text and 'fetch(api("chat")' in r.text
    if shutil.which("node"):
        js = re.search(r"<script>(.*)</script>", r.text, re.S).group(1)
        f = tmp_path / "page.js"
        f.write_text(js, encoding="utf-8")
        out = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        assert out.returncode == 0, out.stderr


def test_the_status_page_says_what_is_loaded():
    c, b, sv = client()
    s = c.get("/").json()
    assert s["ok"] and s["version"] == "2.0.0" and s["flows"] == 13 and s["sarvam_key_set"] is True
