"""WAV helpers: the keychain plays 16 kHz, 16-bit, mono PCM and records the same."""
import array
import io
import math
import wave

SAMPLE_RATE = 16000


def to_device_wav(wav_bytes: bytes, rate_out: int = SAMPLE_RATE) -> bytes:
    """Convert whatever the TTS returns into plain 16 kHz, 16-bit, mono PCM WAV."""
    with wave.open(io.BytesIO(wav_bytes)) as w:
        ch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        frames = w.readframes(w.getnframes())
    if width != 2:
        raise RuntimeError(f"Unsupported sample width: {width * 8} bit")
    samples = array.array("h", frames)
    if ch == 2:  # stereo -> mono
        samples = array.array("h", ((samples[i] + samples[i + 1]) // 2 for i in range(0, len(samples) - 1, 2)))
    if rate != rate_out and len(samples) > 1:  # linear resample
        n_out = int(len(samples) * rate_out / rate)
        step = rate / rate_out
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
    return pcm_to_wav(samples.tobytes(), rate_out)


def pcm_to_wav(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def wav_pcm(wav_bytes: bytes) -> bytes:
    with wave.open(io.BytesIO(wav_bytes)) as w:
        return w.readframes(w.getnframes())


def concat_wavs(parts, rate: int = SAMPLE_RATE) -> bytes:
    return pcm_to_wav(b"".join(wav_pcm(p) for p in parts), rate)


def wav_stats(wav_bytes: bytes):
    """(seconds, rms 0..1). A recording with almost no energy is silence: no need to pay for speech-to-text."""
    try:
        with wave.open(io.BytesIO(wav_bytes)) as w:
            n, rate, width = w.getnframes(), w.getframerate(), w.getsampwidth()
            frames = w.readframes(n)
    except Exception:
        return 0.0, 0.0
    if width != 2 or not frames:
        return 0.0, 0.0
    s = array.array("h", frames[: len(frames) // 2 * 2])
    rms = math.sqrt(sum(v * v for v in s) / max(1, len(s))) / 32768.0
    return n / float(rate or SAMPLE_RATE), rms


def silence_wav(ms: int = 300, rate: int = SAMPLE_RATE) -> bytes:
    return pcm_to_wav(bytes(2 * int(rate * ms / 1000)), rate)
