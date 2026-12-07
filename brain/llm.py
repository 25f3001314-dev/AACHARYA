"""
Language-model backends. AyurParam (bharatgenai/AyurParam, 2.9B, IIT Bombay / BharatGen) is the core model.

  SpaceLLM         the AyurParam Hugging Face Space (Gradio API), the model the website already uses
  OpenAICompatLLM  any OpenAI-compatible server (llama.cpp, Ollama, vLLM) running our fine-tuned GGUF
  TransformersLLM  AyurParam inside this process (GPU recommended)
  ExtractiveLLM    no model: returns the best retrieved passage. Keeps the app alive on a free CPU host
                   and is the safe fallback when the model is unreachable

Notes on AyurParam from our own tests:
  - English and Devanagari Hindi work well; romanised Hinglish does not, so speech is converted to Devanagari first
  - fp16 on a T4 (no bfloat16); without a repetition penalty it can loop on long lists, so we set one
"""
import json
import re
from dataclasses import dataclass, field
from typing import List

from .prompt import build_user_message
from .textutil import sentences


@dataclass
class GenRequest:
    question: str
    context: str = ""                       # profile line + numbered sources, see prompt.join_context
    sources: List[str] = field(default_factory=list)
    lang: str = "hi"                        # "hi" or "en": the language of the answer
    max_new_tokens: int = 160

    @property
    def message(self) -> str:
        return build_user_message(self.question, self.context)


_RESP = re.compile(r"<actual_response>(.*?)(</actual_response>|$)", re.DOTALL)
_ANY_TAG = re.compile(r"<[^>]{1,30}>")
_LEAK = re.compile(r"\s0[A-Za-z]?\s*:|\s0\s+(?=[A-Zऀ-ॿ])|\b\d+\s+of\s+\d+\b")


def extract_response(raw: str) -> str:
    """Pull the answer out of AyurParam's raw text."""
    raw = raw or ""
    if "<assistant>" in raw:
        raw = raw.split("<assistant>", 1)[1]
    m = _RESP.search(raw)
    text = m.group(1) if m else raw
    return re.sub(r"\s+", " ", _ANY_TAG.sub(" ", text)).strip()


def strip_leaks(text: str) -> str:
    """Remove leaked training labels ('0 ...', '1 of 3') and markdown symbols."""
    text = _LEAK.split(text or "")[0]
    text = re.sub(r"[*#_`>\[\]]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class ExtractiveLLM:
    name = "extractive"

    def generate(self, req: GenRequest) -> str:
        if not req.sources:
            return ""
        return " ".join(sentences(req.sources[0])[:2])


class SpaceLLM:
    name = "ayurparam-space"

    def __init__(self, api_url: str, token: str = "", timeout: int = 120):
        self.url, self.token, self.timeout = api_url.rstrip("/"), token, timeout

    def generate(self, req: GenRequest) -> str:
        import requests

        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        r = requests.post(self.url, headers=headers, json={"data": [req.message, []]}, timeout=60)
        r.raise_for_status()
        event_id = r.json()["event_id"]
        r = requests.get(f"{self.url}/{event_id}", headers={k: v for k, v in headers.items() if k == "Authorization"},
                         timeout=self.timeout)
        r.raise_for_status()
        for block in re.split(r"\r?\n\r?\n", r.text):
            lines = block.splitlines()
            name = next((l[6:].strip() for l in lines if l.startswith("event:")), "")
            data = next((l[5:].strip() for l in lines if l.startswith("data:")), "")
            if name == "complete" and data:
                parsed = json.loads(data)
                return strip_leaks(parsed[0] if isinstance(parsed, list) else str(parsed))
            if name == "error":
                raise RuntimeError(f"AyurParam Space error: {data}")
        raise RuntimeError("AyurParam Space returned no answer")


class OpenAICompatLLM:
    name = "ayurparam-gguf"

    def __init__(self, base_url: str, model: str = "aacharya", key: str = "", timeout: int = 120, repeat_penalty: float = 1.0):
        self.base, self.model, self.key, self.timeout = base_url.rstrip("/"), model, key, timeout
        self.repeat_penalty = repeat_penalty

    def generate(self, req: GenRequest) -> str:
        import requests

        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": req.message}],
            "max_tokens": req.max_new_tokens,
            "temperature": 0.2,
            "repeat_penalty": self.repeat_penalty,   # llama.cpp name; sent explicitly because some servers default to 1.1
            "stream": False,
        }
        r = requests.post(f"{self.base}/chat/completions", headers=headers, json=body, timeout=self.timeout)
        r.raise_for_status()
        return strip_leaks(r.json()["choices"][0]["message"]["content"])


class TransformersLLM:
    name = "ayurparam-local"

    def __init__(self, model_name: str, hf_token: str = "", repeat_penalty: float = 1.0, no_repeat_ngram: int = 0):
        import torch
        self.repeat_penalty, self.no_repeat_ngram = repeat_penalty, no_repeat_ngram
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True, token=hf_token or None)
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        self.model = AutoModelForCausalLM.from_pretrained(model_name, trust_remote_code=True, torch_dtype=dtype,
                                                          device_map="auto", token=hf_token or None)
        self.model.eval()

    def generate(self, req: GenRequest) -> str:
        msgs = [{"role": "user", "content": req.message}]
        prompt = self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        ids = self.tok(prompt, return_tensors="pt", add_special_tokens=False).to(self.model.device)
        ids.pop("token_type_ids", None)
        with self.torch.no_grad():
            out = self.model.generate(**ids, max_new_tokens=req.max_new_tokens, do_sample=False, repetition_penalty=self.repeat_penalty,
                                      no_repeat_ngram_size=self.no_repeat_ngram, eos_token_id=[3, 256005], use_cache=False)
        raw = self.tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=False)
        return strip_leaks(extract_response(raw))


def make_llm(settings):
    """Pick the backend. 'auto' = our GGUF server if a URL is set, else the AyurParam Space, else extractive."""
    mode = settings.llm_backend
    if mode == "auto":
        mode = "openai" if settings.llm_url else ("space" if settings.space_api else "extractive")
    if mode == "openai":
        if not settings.llm_url:
            raise ValueError("AACHARYA_LLM=openai needs AACHARYA_LLM_URL")
        return OpenAICompatLLM(settings.llm_url, settings.llm_model, settings.llm_key, settings.llm_timeout,
                               settings.repeat_penalty)
    if mode == "space":
        return SpaceLLM(settings.space_api, settings.hf_token, settings.llm_timeout)
    if mode == "transformers":
        return TransformersLLM(settings.model_name, settings.hf_token, settings.repeat_penalty, settings.no_repeat_ngram)
    return ExtractiveLLM()
