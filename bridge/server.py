"""
Aacharya bridge server.

The keychain records a short voice question and POSTs it here as a WAV file.
This server does the heavy work the ESP32 cannot:

  voice (WAV) -> Sarvam speech-to-text -> safety check -> AyurParam (Hugging Face Space)
              -> short, simple answer -> Sarvam text-to-speech -> WAV back to the keychain

API keys stay on this server, never on the device.

Run:  uvicorn server:app --host 0.0.0.0 --port 8000
"""

import array
import base64
import io
import json
import os
import re
import wave

import requests
from fastapi import FastAPI, Request, Response

SARVAM_KEY = os.environ.get("SARVAM_API_KEY", "")
HF_TOKEN = os.environ.get("HF_TOKEN", "")  # optional
SPACE_API = os.environ.get(
    "AYURPARAM_API",
    "https://25f3001314-ayurparam-api.hf.space/gradio_api/call/chat",
)
LANG = os.environ.get("AACHARYA_LANG", "hi-IN")
STT_MODEL = os.environ.get("SARVAM_STT_MODEL", "saaras:v3")
TTS_MODEL = os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3")
TTS_SPEAKER = os.environ.get("SARVAM_TTS_SPEAKER", "shubh")
TTS_PACE = float(os.environ.get("SARVAM_TTS_PACE", "0.85"))  # a little slower for elders
SAMPLE_RATE = 16000  # the keychain plays 16 kHz, 16-bit, mono
MAX_SENTENCES = 3

app = FastAPI(title="Aacharya bridge")
_last_audio = {"wav": b""}

# Words that mean "see a doctor now", not "here is a routine".
RED_FLAGS = [
    "chest pain", "seene me dard", "seene mein dard", "सीने में दर्द", "छाती में दर्द",
    "saans nahi", "saans lene me dikkat", "saans lene mein dikkat", "saans phool",
    "सांस नहीं", "साँस नहीं", "सांस लेने में", "साँस लेने में", "सांस फूल", "साँस फूल",
    "can't breathe", "breathless", "shortness of breath",
    "behosh", "बेहोश", "unconscious", "faint",
    "khoon aa", "khoon beh", "खून आ", "खून बह", "bleeding", "vomiting blood",
    "lakwa", "लकवा", "stroke", "paralysis",
    "heart attack", "दिल का दौरा",
    "tez bukhar", "तेज बुखार", "high fever",
    "chakkar", "चक्कर",
    "zeher", "ज़हर", "जहर", "poison",
]

DOCTOR_REPLY = (
    "यह लक्षण गंभीर हो सकता है। कृपया तुरंत डॉक्टर को दिखाइए, "
    "या एम्बुलेंस के लिए एक सौ आठ पर फ़ोन कीजिए।"
)
SORRY_REPLY = "माफ़ कीजिए, अभी जवाब नहीं मिल पाया। थोड़ी देर बाद फिर से पूछिए।"
NOT_HEARD_REPLY = "माफ़ कीजिए, आवाज़ साफ़ नहीं आई। कृपया पास आकर धीरे से फिर बोलिए।"


def has_red_flag(text: str) -> bool:
    t = text.lower()
    return any(w in t for w in RED_FLAGS)


def speech_to_text(wav_bytes: bytes) -> str:
    r = requests.post(
        "https://api.sarvam.ai/speech-to-text",
        headers={"api-subscription-key": SARVAM_KEY},
        files={"file": ("question.wav", wav_bytes, "audio/wav")},
        data={"model": STT_MODEL, "language_code": LANG, "mode": "transcribe"},
        timeout=60,
    )
    r.raise_for_status()
    return (r.json().get("transcript") or "").strip()


def ask_ayurparam(question: str) -> str:
    headers = {"Content-Type": "application/json"}
    if HF_TOKEN:
        headers["Authorization"] = f"Bearer {HF_TOKEN}"
    r = requests.post(SPACE_API, headers=headers,
                      json={"data": [question, []]}, timeout=60)
    r.raise_for_status()
    event_id = r.json()["event_id"]
    get_headers = {"Authorization": headers["Authorization"]} if HF_TOKEN else {}
    r = requests.get(f"{SPACE_API}/{event_id}", headers=get_headers, timeout=180)
    r.raise_for_status()
    for block in re.split(r"\r?\n\r?\n", r.text):
        lines = block.splitlines()
        name = next((l[6:].strip() for l in lines if l.startswith("event:")), "")
        data = next((l[5:].strip() for l in lines if l.startswith("data:")), "")
        if name == "complete" and data:
            parsed = json.loads(data)
            return parsed[0] if isinstance(parsed, list) else str(parsed)
        if name == "error":
            raise RuntimeError(f"AyurParam error: {data}")
    raise RuntimeError("AyurParam returned no answer")


def make_simple(answer: str) -> str:
    """Keep the answer short and easy to listen to."""
    answer = re.split(r"\s0[A-Za-z]?\s*:|\s0\s", answer)[0]   # leaked training labels
    answer = re.sub(r"[*#_`>\[\]]", " ", answer)              # markdown symbols
    answer = re.sub(r"\s+", " ", answer).strip()
    sentences = re.split(r"(?<=[।.!?])\s+", answer)
    short = " ".join(sentences[:MAX_SENTENCES]).strip()
    return short or SORRY_REPLY


def text_to_speech(text: str) -> bytes:
    r = requests.post(
        "https://api.sarvam.ai/text-to-speech",
        headers={"api-subscription-key": SARVAM_KEY, "Content-Type": "application/json"},
        json={
            "text": text[:2400],
            "target_language_code": LANG,
            "model": TTS_MODEL,
            "speaker": TTS_SPEAKER,
            "pace": TTS_PACE,
            "speech_sample_rate": SAMPLE_RATE,
        },
        timeout=60,
    )
    r.raise_for_status()
    return b"".join(base64.b64decode(a) for a in r.json()["audios"])


def to_device_wav(wav_bytes: bytes) -> bytes:
    """Convert whatever the TTS returns into plain 16 kHz, 16-bit, mono PCM WAV."""
    with wave.open(io.BytesIO(wav_bytes)) as w:
        ch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        frames = w.readframes(w.getnframes())
    if width != 2:
        raise RuntimeError(f"Unsupported TTS sample width: {width * 8} bit")
    samples = array.array("h", frames)
    if ch == 2:  # stereo -> mono
        samples = array.array("h", ((samples[i] + samples[i + 1]) // 2
                                    for i in range(0, len(samples) - 1, 2)))
    if rate != SAMPLE_RATE and len(samples) > 1:  # linear resample
        n_out = int(len(samples) * SAMPLE_RATE / rate)
        step = rate / SAMPLE_RATE
        out = array.array("h", bytes(2 * n_out))
        last = len(samples) - 1
        for i in range(n_out):
            pos = i * step
            j = int(pos)
            if j >= last:
                out[i] = samples[last]
            else:
                f = pos - j
                out[i] = int(samples[j] * (1 - f) + samples[j + 1] * f)
        samples = out
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(samples.tobytes())
    return buf.getvalue()


def answer_for(question: str) -> str:
    if not question:
        return NOT_HEARD_REPLY
    if has_red_flag(question):
        return DOCTOR_REPLY
    try:
        return make_simple(ask_ayurparam(question))
    except Exception as e:  # model busy, GPU quota, network
        print("AyurParam failed:", e)
        return SORRY_REPLY


@app.get("/")
def health():
    return {"ok": True, "sarvam_key_set": bool(SARVAM_KEY)}


@app.post("/ask")
async def ask(request: Request):
    wav_in = await request.body()
    try:
        question = speech_to_text(wav_in)
    except Exception as e:
        print("Speech-to-text failed:", e)
        question = ""
    reply = answer_for(question)
    print("Q:", question, "| A:", reply)
    wav_out = to_device_wav(text_to_speech(reply))
    _last_audio["wav"] = wav_out
    return Response(content=wav_out, media_type="audio/wav")


@app.get("/last")
def last():
    """Play the last answer again (for the 'sunein phir se' touch)."""
    return Response(content=_last_audio["wav"], media_type="audio/wav")
