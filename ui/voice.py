"""
🎙 Voice input for SuperAI - listen to the microphone and turn speech into text
(local, offline: faster-whisper + sounddevice). Supports Urdu and English.

If the libraries are not installed, available() returns False and the UI tells
the user to run Install_Voice.bat.
"""
import numpy as np


def available():
    try:
        import sounddevice  # noqa: F401
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def record(max_sec=15, silence_sec=1.2, sr=16000, start_thresh=0.012):
    """Record from the mic until ~silence_sec of quiet after speech (or max_sec). Returns float32 mono @ 16k."""
    import time
    import sounddevice as sd
    chunks = []
    started = False
    silent = 0.0
    block = int(sr * 0.1)   # 100 ms blocks
    with sd.InputStream(samplerate=sr, channels=1, dtype="float32", blocksize=block) as stream:
        t0 = time.time()
        while time.time() - t0 < max_sec:
            data, _ = stream.read(block)
            chunks.append(data.copy())
            amp = float(np.sqrt(np.mean(data ** 2)))
            if amp > start_thresh:
                started = True
                silent = 0.0
            elif started:
                silent += 0.1
            if started and silent >= silence_sec:
                break
    if not chunks:
        return np.zeros(0, dtype="float32"), sr
    return np.concatenate(chunks, axis=0).flatten().astype("float32"), sr


_model = None


def _get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        from core.config import config
        size = config.get("voice_model") or "small"      # tiny/base/small/medium/large-v3
        dev = (config.get("voice_device") or "cpu").lower()   # cpu is reliable (no CUDA needed)
        if dev == "cuda":
            try:
                _model = WhisperModel(size, device="cuda", compute_type="float16")
            except Exception:
                _model = WhisperModel(size, device="cpu", compute_type="int8")
        else:
            _model = WhisperModel(size, device="cpu", compute_type="int8")
    return _model


def listen(max_sec=15):
    """Record one utterance and return the recognised text (Urdu or English auto-detected)."""
    audio, sr = record(max_sec=max_sec)
    if audio.size < sr * 0.3:          # less than 0.3s of sound
        return ""
    model = _get_model()
    segments, _info = model.transcribe(audio, language=None, vad_filter=True,
                                       beam_size=1, condition_on_previous_text=False)
    return " ".join(seg.text for seg in segments).strip()
