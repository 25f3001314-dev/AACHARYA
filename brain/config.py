"""Settings, all from environment variables so the same code runs on a laptop, Render, Hugging Face Spaces or Docker."""
import os


def _bool(v, default=False):
    return default if v is None else str(v).strip().lower() in ("1", "true", "yes", "on")


class Settings:
    def __init__(self, **override):
        env = os.environ.get
        here = os.path.dirname(os.path.abspath(__file__))

        # data and storage
        self.data_dir = env("AACHARYA_DATA", os.path.join(here, "data"))
        self.db_path = env("AACHARYA_DB", "aacharya.db")
        self.log_turns = _bool(env("AACHARYA_LOG_TURNS"), False)  # store transcripts? off by default (privacy)

        # language model: auto | space | openai | transformers | extractive
        #   space        the AyurParam Hugging Face Space (Gradio API)
        #   openai       any OpenAI-compatible server, e.g. llama.cpp / Ollama running our fine-tuned GGUF
        #   transformers AyurParam inside this process (needs a GPU)
        #   extractive   no model at all: answer with the best retrieved passage (keeps the app alive on a free CPU)
        self.llm_backend = env("AACHARYA_LLM", "auto")
        self.space_api = env("AYURPARAM_API", "https://25f3001314-ayurparam-api.hf.space/gradio_api/call/chat")
        self.llm_url = env("AACHARYA_LLM_URL", "")            # e.g. http://localhost:8080/v1
        self.llm_model = env("AACHARYA_LLM_MODEL", "aacharya")
        self.llm_key = env("AACHARYA_LLM_KEY", "")
        self.model_name = env("AYURPARAM_MODEL", "bharatgenai/AyurParam")
        self.hf_token = env("HF_TOKEN", "")
        self.llm_timeout = int(env("AACHARYA_LLM_TIMEOUT", "120"))
        # Repetition penalties push the model away from words already in its prompt, and the sources are in its prompt:
        # with 1.15-1.2 the tuned model wrote 114 for 112 and garbled copied Hindi (see docs/REPORT.md). Off by default.
        self.repeat_penalty = float(env("AACHARYA_REPEAT_PENALTY", "1.0"))
        self.no_repeat_ngram = int(env("AACHARYA_NO_REPEAT_NGRAM", "0"))
        self.llm_deadline = float(env("AACHARYA_LLM_DEADLINE", "40"))     # seconds a person waits for the model before the passage is spoken instead
        self.llm_cooldown = float(env("AACHARYA_LLM_COOLDOWN", "60"))     # after a model failure, do not call it again for this long

        # Sarvam (speech and translation)
        self.sarvam_key = env("SARVAM_API_KEY", "")
        self.stt_model = env("SARVAM_STT_MODEL", "saaras:v4")
        self.tts_model = env("SARVAM_TTS_MODEL", "bulbul:v3")
        self.tts_speaker = env("SARVAM_TTS_SPEAKER", "priya")
        self.tts_pace = float(env("SARVAM_TTS_PACE", "0.9"))
        self.translate_model = env("SARVAM_TRANSLATE_MODEL", "mayura:v1")

        # the person and the place
        self.default_lang = env("AACHARYA_LANG", "hi")
        self.tz_offset_min = int(env("AACHARYA_TZ_OFFSET_MIN", "330"))   # minutes east of UTC; 330 = India (IST)
        self.default_place = env("AACHARYA_PLACE", "")        # e.g. "Lucknow, Uttar Pradesh"

        # retrieval and verification. Deliberately looser than the strict phase-2 values, so that the
        # assistant answers more often; the safety rules (emergencies, doses) are not affected by these.
        self.top_k = int(env("AACHARYA_TOP_K", "2"))
        self.min_coverage = float(env("AACHARYA_MIN_COVERAGE", "0.20"))      # below this: no usable source
        self.strong_coverage = float(env("AACHARYA_STRONG_COVERAGE", "0.34"))  # above this: confident, cited answer
        self.min_grounding = float(env("AACHARYA_MIN_GROUNDING", "0.30"))
        self.max_unknown = float(env("AACHARYA_MAX_UNKNOWN", "0.25"))      # share of words not found in sources or our own text before an answer is called garbled
        self.dense_model = env("AACHARYA_DENSE_MODEL", "")

        # Which classical-source passages may be spoken: "all" or "reviewed" (only passages marked reviewed)
        self.corpus_mode = env("AACHARYA_CORPUS_MODE", "all")

        # server
        self.token = env("AACHARYA_TOKEN", "")                 # if set, all routes live under /<token>/
        self.max_audio_bytes = int(env("AACHARYA_MAX_AUDIO", str(2_000_000)))
        self.same_turn_silence_limit = 2

        for k, v in override.items():
            if not hasattr(self, k):
                raise AttributeError(k)
            setattr(self, k, v)
