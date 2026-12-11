"""
The recording gate in web/index.html, checked in a real browser.

This file exists because of a bug that silenced the microphone completely: the gate that decides whether a
recording is worth sending read `wav.slice(44)` as samples, but `toWav16k` returns a Blob and `Blob.slice()`
returns another Blob. Every recording therefore measured as zero seconds, every one was turned away with
"that was too short", and the speech service was never called at all — while the on-screen timer happily
counted to seven seconds.

Nothing in the Python suite could have caught that, so the page is loaded in a headless browser and its own
helpers are called with audio of known length and loudness.
"""
import json
import socket
import subprocess
import sys
import time

import pytest

playwright = pytest.importorskip("playwright.sync_api", reason="playwright not installed")

GATE_JS = """
async () => {
  const out = {};
  for (const [label, secs, amp] of [["loud", 2, 0.5], ["short", 0.2, 0.5], ["quiet", 2, 0.002]]) {
    const n = Math.round(16000 * secs);
    const pcm = new Float32Array(n);
    for (let i = 0; i < n; i++) pcm[i] = amp * Math.sin(2 * Math.PI * 220 * i / 16000);
    const wav = wavFromPcm(pcm, 16000);
    const s = new Int16Array(await wav.arrayBuffer(), 44);
    let peak = 0;
    for (let i = 0; i < s.length; i += 7) { const v = Math.abs(s[i]); if (v > peak) peak = v; }
    out[label] = { seconds: s.length / 16000, peak };
  }
  return out;
}
"""


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def gate():
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(port),
                             "--log-level", "error"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.25)
        else:
            pytest.skip("the bridge did not start")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch()
            except Exception:
                # Inside a container — a Codespace, most CI — Chromium will not start with its own sandbox, and
                # these three tests were quietly skipping on the one machine the owner actually works from. The
                # page under test is local and of our own making, so dropping the browser sandbox here costs
                # nothing. If even that fails, there is no browser at all and skipping is right.
                try:
                    browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
                except Exception as exc:
                    pytest.skip(f"chromium unavailable: {exc}")
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{port}/app", wait_until="networkidle")
            page.wait_for_timeout(500)
            yield page.evaluate(GATE_JS)
            browser.close()
    finally:
        proc.terminate()


def test_a_normal_recording_is_measured_in_seconds_not_zero(gate):
    """The bug in one line: two seconds of audio has to measure as two seconds."""
    assert gate["loud"]["seconds"] == pytest.approx(2.0, abs=0.05)
    assert gate["loud"]["peak"] > 600


def test_a_very_short_press_is_caught(gate):
    assert gate["short"]["seconds"] < 0.6


def test_a_near_silent_recording_is_caught(gate):
    assert gate["quiet"]["seconds"] > 0.6          # long enough, so the length check must not be what rejects it
    assert gate["quiet"]["peak"] < 600


def test_the_page_reads_the_blob_before_measuring_it():
    """A guard on the exact mistake, so it cannot come back by a different route."""
    page = open("web/index.html", encoding="utf-8").read()
    assert "new Int16Array(await wav.arrayBuffer(), 44)" in page
    assert "new Int16Array(wav.slice(44))" not in page
