"""
Sarvam AI clients: speech-to-text, text-to-speech and translation (Hindi, English, Tamil, Telugu).

Everything here fails soft: if the key is missing or a call fails, the caller gets an empty result or the original
text back, and the orchestrator falls back to text-only behaviour instead of crashing.
"""
import base64
import re
from typing import Optional, Tuple

from .audio import concat_wavs, to_device_wav
from .textutil import CODES, lang_from_code

STT_URL = "https://api.sarvam.ai/speech-to-text"
TTS_URL = "https://api.sarvam.ai/text-to-speech"
TRANSLATE_URL = "https://api.sarvam.ai/translate"
_SPLIT = re.compile(r"(?<=[।.!?])\s+")


def chunk_text(text: str, limit: int) -> list:
    """Split on sentence ends so that every chunk is at most `limit` characters."""
    out, cur = [], ""
    for s in _SPLIT.split((text or "").strip()):
        if not s:
            continue
        while len(s) > limit:                       # one very long sentence: cut at a space
            cut = s.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            out.append(s[:cut].strip())
            s = s[cut:].strip()
        if len(cur) + len(s) + 1 > limit and cur:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


class Sarvam:
    def __init__(self, settings, cache=None, http=None):
        self.s = settings
        self.cache = cache            # object with get_translation(key)/put_translation(key, text), optional
        self._http = http
        self._mem = {}

    @property
    def available(self) -> bool:
        return bool(self.s.sarvam_key)

    @property
    def http(self):
        if self._http is None:
            import requests
            self._http = requests
        return self._http

    def _headers(self, json_body=False):
        h = {"api-subscription-key": self.s.sarvam_key}
        if json_body:
            h["Content-Type"] = "application/json"
        return h

    # ------------------------------------------------------------------ speech to text
    def stt(self, wav: bytes, language_code: str = "unknown") -> Tuple[str, Optional[str]]:
        """Returns (transcript, language 'hi'|'en'|'ta'|'te' or None). Empty transcript on any failure."""
        if not self.available:
            return "", None
        data = {"model": self.s.stt_model, "mode": "transcribe", "language_code": language_code}
        for attempt in (0, 1):
            try:
                r = self.http.post(STT_URL, headers=self._headers(), files={"file": ("q.wav", wav, "audio/wav")},
                                   data=data, timeout=60)
                if r.status_code in (400, 422) and attempt == 0:
                    data = {"language_code": language_code}          # older model names: let the server choose
                    continue
                r.raise_for_status()
                j = r.json()
                code = j.get("language_code")
                return (j.get("transcript") or "").strip(), (lang_from_code(code, "") or None) if code else None
            except Exception as e:  # noqa: BLE001 - network, quota, bad audio
                print("[sarvam] STT failed:", e)
                break
        return "", None

    # ------------------------------------------------------------------ text to speech
    def tts(self, text: str, lang: str = "hi") -> bytes:
        """16 kHz mono WAV, or b'' on failure."""
        if not self.available or not (text or "").strip():
            return b""
        parts = []
        for chunk in chunk_text(text, 1500):
            wav = self._tts_chunk(chunk, CODES.get(lang, "hi-IN"))
            if wav:
                parts.append(to_device_wav(wav))
        return concat_wavs(parts) if parts else b""

    def _tts_chunk(self, text: str, code: str) -> bytes:
        body = {"text": text, "target_language_code": code, "model": self.s.tts_model, "speaker": self.s.tts_speaker,
                "pace": self.s.tts_pace, "speech_sample_rate": 16000, "output_audio_codec": "wav"}
        try:
            r = self.http.post(TTS_URL, headers=self._headers(True), json=body, timeout=60)
            if r.status_code == 422:                               # newer API spells the field language_code
                body["language_code"] = body.pop("target_language_code")
                r = self.http.post(TTS_URL, headers=self._headers(True), json=body, timeout=60)
            r.raise_for_status()
            return b"".join(base64.b64decode(a) for a in r.json()["audios"])
        except Exception as e:  # noqa: BLE001
            print("[sarvam] TTS failed:", e)
            return b""

    # ------------------------------------------------------------------ translation
    def translate(self, text: str, src: str, tgt: str) -> str:
        """Translate between hi / en / ta / te ('auto' as source is allowed). Returns the input if it cannot."""
        text = (text or "").strip()
        if not text or src == tgt or not self.available:
            return text
        key = f"{src}>{tgt}:{text}"
        if key in self._mem:
            return self._mem[key]
        if self.cache is not None:
            hit = self.cache.get_translation(key)
            if hit:
                self._mem[key] = hit
                return hit
        out = []
        for chunk in chunk_text(text, 900):
            out.append(self._translate_chunk(chunk, CODES.get(src, "auto") if src != "auto" else "auto", CODES[tgt]))
        result = " ".join(out).strip() or text
        self._mem[key] = result
        if self.cache is not None and result != text:
            self.cache.put_translation(key, result)
        return result

    def _translate_chunk(self, text: str, src_code: str, tgt_code: str) -> str:
        body = {"input": text, "source_language_code": src_code, "target_language_code": tgt_code,
                "model": self.s.translate_model, "mode": "formal", "numerals_format": "international"}
        try:
            r = self.http.post(TRANSLATE_URL, headers=self._headers(True), json=body, timeout=40)
            r.raise_for_status()
            return (r.json().get("translated_text") or text).strip()
        except Exception as e:  # noqa: BLE001
            print("[sarvam] translate failed:", e)
            return text
