"""
Gemini client (Google Generative Language API, REST). Optional: without GEMINI_API_KEY nothing here does anything.

Only plain text goes in and out. The key stays on this server, in the x-goog-api-key header (never in the URL, so it cannot
appear in a log line). Every failure (network, quota, a blocked reply, a wrong model name) returns "" and opens a short
circuit breaker, so a sick Gemini can never slow down or break an answer; the caller falls back to what it already has.
"""
import threading
import time

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class Gemini:
    name = "gemini"

    def __init__(self, settings, http=None):
        self.s = settings
        self._http = http
        self.down_until = 0.0
        self.last_error = ""
        self.calls = 0
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return bool(self.s.gemini_key)

    @property
    def http(self):
        if self._http is None:
            import requests
            self._http = requests
        return self._http

    @property
    def is_up(self) -> bool:
        return self.available and time.monotonic() >= self.down_until

    def generate(self, system: str, user: str, max_tokens: int = 400, temperature: float = 0.2, json_mode: bool = False) -> str:
        """The model's text, or '' if Gemini is off, cooling down, or anything went wrong."""
        if not self.is_up:
            return ""
        cfg = {"temperature": temperature, "maxOutputTokens": max_tokens}
        if json_mode:
            cfg["responseMimeType"] = "application/json"
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": cfg}
        with self._lock:
            self.calls += 1
        try:
            r = self.http.post(GEMINI_URL.format(model=self.s.gemini_model), json=body, timeout=self.s.gemini_timeout,
                               headers={"x-goog-api-key": self.s.gemini_key, "Content-Type": "application/json"})
            r.raise_for_status()
            return self._text(r.json())
        except Exception as e:  # noqa: BLE001 - network, quota, bad model name, bad JSON
            status = getattr(getattr(e, "response", None), "status_code", "")
            self._trip(f"{type(e).__name__} {status}".strip())
            return ""

    @staticmethod
    def _text(j: dict) -> str:
        for cand in (j.get("candidates") or [])[:1]:
            parts = (cand.get("content") or {}).get("parts") or []
            return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        return ""                                          # blocked or empty: promptFeedback has the reason

    def _trip(self, why: str):
        with self._lock:
            self.down_until = time.monotonic() + self.s.gemini_cooldown
            self.last_error = why
        print(f"[gemini] {why}; not used for {self.s.gemini_cooldown:.0f}s")
