"""Shared fixtures: a Brain that needs no network, a scripted language model and a scripted translator."""
import datetime
import os
import sys
import threading
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from brain.config import Settings  # noqa: E402
from brain.orchestrator import Brain  # noqa: E402

DATA = os.path.join(ROOT, "brain", "data")
NOW = datetime.datetime(2026, 11, 30, 8, 15)          # Hemanta (early winter), morning


class FakeLLM:
    """Stands in for AyurParam. `answer` is a string, or a function of the GenRequest. Records every request."""

    name = "fake"

    def __init__(self, answer="", delay=0.0, error=None):
        self.answer, self.delay, self.error = answer, delay, error
        self.requests = []

    def generate(self, req):
        self.requests.append(req)
        if self.delay:
            time.sleep(self.delay)
        if self.error:
            raise self.error
        return self.answer(req) if callable(self.answer) else self.answer


class FakeSarvam:
    """Translator without a network. `table` maps (text, src, tgt) to a translation; anything else is tagged so a
    test can see that it went through translation."""

    available = True

    def __init__(self, table=None, fail=False):
        self.table, self.fail, self.calls = table or {}, fail, []

    def translate(self, text, src, tgt):
        self.calls.append((text, src, tgt))
        if src == tgt or not text:
            return text
        if self.fail:
            return text
        return self.table.get((text, src, tgt)) or f"[{tgt}] {text}"

    def stt(self, wav, language_code="unknown"):
        return "", None

    def tts(self, text, lang="hi"):
        return b""


def make_settings(**kw):
    kw.setdefault("intake_first", False)        # most tests ask a question straight away; test_intake.py turns the gate on
    return Settings(data_dir=DATA, db_path=":memory:", llm_backend="extractive", sarvam_key="", **kw)


def make_brain(llm=None, sarvam=None, gemini=None, **kw):
    return Brain(make_settings(**kw), llm=llm, sarvam=sarvam, gemini=gemini)


@pytest.fixture(scope="session")
def shared_brain():
    """One read-only Brain for tests that only inspect data (building the index takes a moment)."""
    return make_brain()


@pytest.fixture
def brain():
    return make_brain()


@pytest.fixture
def talk():
    """talk(brain, device, 'utterance', ...) -> replies, one per utterance."""

    def _talk(b, dev, *utts, now=NOW, lang_hint=None):
        out = [b.chat(dev, u, lang_hint=lang_hint, now=now) for u in utts]
        return out if len(out) != 1 else out[0]

    return _talk


def onboard(b, talk, dev="d1", name="रमेश शर्मा", age="पैंतीस साल", diet="शाकाहारी", place="लखनऊ"):
    """Run the onboarding conversation; returns the last reply."""
    return talk(b, dev, "नमस्ते", f"मेरा नाम {name} है", age, diet, place, "हाँ")[-1]


def answer_ptest(b, dev, answer="yes", now=NOW, limit=90):
    """Answer every pending prakriti question with `answer` (a string, or a function(group id, question, index))."""
    last = None
    for _ in range(limit):
        sess = b.store.get_session(dev)
        if sess.get("mode") != "ptest":
            break
        pt = sess["ptest"]
        gid = pt["order"][pt["i"]]
        a = answer(gid, b.ptest.question(gid, "hi"), pt["i"]) if callable(answer) else answer
        last = b.chat(dev, a, now=now)
    return last
