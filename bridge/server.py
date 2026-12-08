"""
Aacharya bridge server.

The keychain records a short voice question and POSTs it here as a WAV file. This server does the work the ESP32
cannot, and hands the thinking to the Aacharya brain (the `brain` package: agents, retrieval, safety):

    voice (WAV) -> Sarvam speech-to-text -> brain.chat() -> Sarvam text-to-speech -> WAV back to the keychain

If nothing was heard, the brain is told ("on_silence"): it asks again once, then waits politely.
API keys stay on this server, never on the device.

Routes (all under /<AACHARYA_TOKEN>/ if that variable is set):
    GET    /           status
    POST   /ask        WAV in, WAV out. Headers in: X-Device-Id. Headers out: X-Aacharya-Next (listen|idle),
                       X-Aacharya-Lang, X-Aacharya-Kind, Text (URL-encoded reply text)
    GET    /last       the last answer of this device again (the "hear it again" touch)
    POST   /chat       {"text": "...", "device_id": "...", "lang": "hi"} -> the reply as JSON, with agent trace and
                       citations (for the web demo and for testing without a keychain)
    POST   /tts        {"text": "...", "lang": "hi"} -> WAV (Sarvam Bulbul) for the web page to play; 503 without SARVAM_API_KEY
    POST   /stt        a WAV (16 kHz mono) in -> {"text", "lang"} (Sarvam speech-to-text) for the web page's microphone
    GET    /history    the last turns of this device (what was asked and answered), oldest first
    POST   /reset      forget the running conversation, keep the profile and the history
    GET    /profile    what is stored for this device
    DELETE /profile    erase it: profile, conversation state and history
    GET    /app        the web demo page

Run (from the repository root):  uvicorn bridge.server:app --host 0.0.0.0 --port 8000
"""
import os
import re
import sys
import threading
import time
import urllib.parse
from collections import OrderedDict, defaultdict, deque
from contextlib import asynccontextmanager

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response  # noqa: E402
from fastapi.concurrency import run_in_threadpool  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402

from brain import __version__  # noqa: E402
from brain.config import Settings  # noqa: E402
from brain.orchestrator import Brain  # noqa: E402
from brain.textutil import CODES  # noqa: E402

_DEVICE_OK = re.compile(r"[^A-Za-z0-9_.:\-]")
MAX_LAST = 200                      # answers kept for "hear it again"
RATE_PER_MIN = 40                   # requests a device may make per minute


def device_id_from(value) -> str:
    d = _DEVICE_OK.sub("", (value or "")).strip()[:64]
    return d or "anonymous"


class Limiter:
    def __init__(self, per_minute=RATE_PER_MIN):
        self.per_minute, self.hits, self.lock = per_minute, defaultdict(deque), threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.per_minute:
                return False
            q.append(now)
            if len(self.hits) > 5000:                      # forget devices that have been quiet
                for k in [k for k, v in self.hits.items() if not v or now - v[-1] > 60]:
                    self.hits.pop(k, None)
            return True


def create_app(brain=None, settings=None) -> FastAPI:
    if settings is None and brain is None:
        settings = Settings()
        if not os.environ.get("AACHARYA_LLM_DEADLINE"):
            # The keychain waits at most 60 s for the whole round trip (speech-to-text + model + text-to-speech).
            settings.llm_deadline = min(settings.llm_deadline, 28.0)

    @asynccontextmanager
    async def lifespan(_app):
        await run_in_threadpool(get_brain)                  # load the corpus and build the index now, not on the first question
        yield

    app = FastAPI(title="Aacharya bridge", version=__version__, lifespan=lifespan)
    app.state.brain = brain
    app.state.settings = settings or brain.settings
    app.state.last = OrderedDict()                          # device -> (wav, headers)
    app.state.limiter = Limiter()
    app.state.lock = threading.Lock()
    router = APIRouter()

    def get_brain() -> Brain:
        with app.state.lock:
            if app.state.brain is None:
                app.state.brain = Brain(app.state.settings)
            return app.state.brain

    def remember(dev: str, wav: bytes, headers: dict):
        with app.state.lock:
            app.state.last[dev] = (wav, headers)
            app.state.last.move_to_end(dev)
            while len(app.state.last) > MAX_LAST:
                app.state.last.popitem(last=False)

    def check_rate(dev: str):
        if not app.state.limiter.allow(dev):
            raise HTTPException(429, "too many requests")

    @router.get("/")
    def status():
        b = get_brain()
        return {"ok": True, "name": "Aacharya bridge", **b.status(), "sarvam_key_set": b.sarvam.available}

    @router.post("/ask")
    async def ask(request: Request):
        dev = device_id_from(request.headers.get("x-device-id"))
        check_rate(dev)
        wav_in = await request.body()
        if len(wav_in) > app.state.settings.max_audio_bytes:
            raise HTTPException(413, "audio too long")
        if not wav_in.startswith(b"RIFF"):
            raise HTTPException(400, "expected a WAV file")
        return await run_in_threadpool(_ask, dev, wav_in)

    def _ask(dev: str, wav_in: bytes) -> Response:
        b = get_brain()
        if not b.sarvam.available:
            raise HTTPException(503, "SARVAM_API_KEY is not set on the bridge")
        text, lang = b.sarvam.stt(wav_in, "unknown")
        reply = b.chat(dev, text, lang_hint=lang) if text else b.on_silence(dev)
        wav_out = b.sarvam.tts(reply.text, reply.lang)
        if not wav_out:
            raise HTTPException(502, "text-to-speech failed")
        headers = {"X-Aacharya-Next": reply.next, "X-Aacharya-Lang": reply.lang, "X-Aacharya-Kind": reply.kind,
                   "Text": urllib.parse.quote(reply.text[:700])}
        remember(dev, wav_out, headers)
        print(f"[ask] dev={dev[-4:]} kind={reply.kind} lang={reply.lang} next={reply.next} heard={'yes' if text else 'no'}")
        return Response(content=wav_out, media_type="audio/wav", headers=headers)

    @router.get("/last")
    def last(request: Request):
        dev = device_id_from(request.headers.get("x-device-id"))
        check_rate(dev)
        with app.state.lock:
            item = app.state.last.get(dev)
        if not item:
            raise HTTPException(404, "nothing to repeat yet")
        wav, headers = item
        return Response(content=wav, media_type="audio/wav", headers={**headers, "X-Aacharya-Next": "idle"})

    @router.post("/chat")
    async def chat(request: Request):
        try:
            data = await request.json()
        except Exception:
            raise HTTPException(400, "send JSON")
        if not isinstance(data, dict):
            raise HTTPException(400, "send a JSON object")
        text = str(data.get("text") or "")[:600]
        dev = device_id_from(data.get("device_id") or request.headers.get("x-device-id"))
        check_rate(dev)
        hint = data.get("lang") if data.get("lang") in ("hi", "en", "ta", "te") else None
        b = get_brain()
        reply = await run_in_threadpool(b.chat, dev, text, hint)
        return {"text": reply.text, "lang": reply.lang, "next": reply.next, "kind": reply.kind, "mode": reply.mode,
                "name": reply.name, "citations": reply.citations, "trace": reply.trace, "user_lang": reply.user_lang,
                "user_text": reply.user_text}

    @router.post("/tts")
    async def tts(request: Request):
        try:
            data = await request.json()
        except Exception:
            raise HTTPException(400, "send JSON")
        if not isinstance(data, dict):
            raise HTTPException(400, "send a JSON object")
        dev = device_id_from(data.get("device_id") or request.headers.get("x-device-id"))
        check_rate(dev)
        text = str(data.get("text") or "").strip()[:1200]
        lang = data.get("lang") if data.get("lang") in ("hi", "en", "ta", "te") else "hi"
        if not text:
            raise HTTPException(400, "no text")
        b = get_brain()
        if not b.sarvam.available:
            raise HTTPException(503, "SARVAM_API_KEY is not set on the bridge")
        wav = await run_in_threadpool(b.sarvam.tts, text, lang)
        if not wav:
            raise HTTPException(502, "text-to-speech failed")
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @router.post("/stt")
    async def stt(request: Request):
        dev = device_id_from(request.headers.get("x-device-id") or request.query_params.get("device_id"))
        check_rate(dev)
        wav_in = await request.body()
        if len(wav_in) > app.state.settings.max_audio_bytes:
            raise HTTPException(413, "audio too long")
        if not wav_in.startswith(b"RIFF"):
            raise HTTPException(400, "expected a WAV file")
        b = get_brain()
        if not b.sarvam.available:
            raise HTTPException(503, "SARVAM_API_KEY is not set on the bridge")
        hint = request.query_params.get("lang")
        code = CODES.get(hint, "unknown") if hint in ("hi", "en", "ta", "te") else "unknown"
        text, lang = await run_in_threadpool(b.sarvam.stt, wav_in, code)
        return {"text": text, "lang": lang}

    @router.get("/history")
    def history(request: Request):
        dev = device_id_from(request.headers.get("x-device-id") or request.query_params.get("device_id"))
        try:
            limit = int(request.query_params.get("limit", "30"))
        except ValueError:
            limit = 30
        return {"turns": get_brain().store.history(dev, limit)}

    @router.post("/reset")
    async def reset(request: Request):
        dev = device_id_from(request.headers.get("x-device-id") or request.query_params.get("device_id"))
        check_rate(dev)
        await run_in_threadpool(get_brain().reset, dev)
        return {"reset": True}

    @router.get("/profile")
    def profile(request: Request):
        dev = device_id_from(request.headers.get("x-device-id") or request.query_params.get("device_id"))
        return get_brain().get_profile(dev)

    @router.delete("/profile")
    def delete_profile(request: Request):
        dev = device_id_from(request.headers.get("x-device-id") or request.query_params.get("device_id"))
        get_brain().delete_profile(dev)
        with app.state.lock:
            app.state.last.pop(dev, None)
        return {"deleted": True}

    @router.get("/app")
    def web_app():
        page = os.path.join(ROOT, "web", "index.html")
        if not os.path.exists(page):
            raise HTTPException(404, "web/index.html is missing")
        return FileResponse(page, media_type="text/html")

    token = (app.state.settings.token or "").strip("/")
    app.include_router(router, prefix=f"/{token}" if token else "")
    if token:                                               # the root says only that something is here
        @app.get("/")
        def root():
            return JSONResponse({"ok": True})

    return app


app = create_app()
