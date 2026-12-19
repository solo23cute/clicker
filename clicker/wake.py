"""Wake word listener: waits for "Hey Clicker" from the microphone."""

import io
import re
import threading
import time
import wave

WAKE_SAMPLE_RATE = 16000
WAKE_RMS = 450.0          # microphone level (int16) that counts as speech
WAKE_SILENCE = 0.7        # quiet seconds that end one spoken phrase
WAKE_MIN_SPEECH = 0.2     # speech seconds needed before a wake check
WAKE_MAX_PHRASE = 5.0     # longest phrase sent for a wake check

_WAKE_RE = re.compile(r"\b(?:hey|hi|hello|ok|okay|yo|hay)[\s,]+(?:hey[\s,]+)?(?:clicker|jarvis)\b", re.IGNORECASE)


def match_wake(text):
    """Return (True, rest) when the text has a wake phrase like "Hey Clicker"."""
    raw = text or ""
    m = _WAKE_RE.search(raw)
    if not m:
        return False, ""
    rest = raw[m.end():].lstrip(" ,.:;!-")
    return True, rest.strip()


def _wav_bytes(chunks):
    import numpy as np

    data = np.concatenate(chunks, axis=0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(WAKE_SAMPLE_RATE)
        wav.writeframes(data.tobytes())
    return buf.getvalue()


class WakeListener:
    """Listen to the microphone and call on_wake(rest) when it hears "Hey Clicker".

    transcribe(wav_bytes) -> text
    should_pause() -> True while Clicker is busy, recording, speaking or in Settings
    on_wake(rest) -> called with the words said after the wake phrase (may be empty)
    """

    def __init__(self, transcribe, should_pause, on_wake):
        self.transcribe = transcribe
        self.should_pause = should_pause
        self.on_wake = on_wake
        self.error = None
        self._thread = None
        self._stop = threading.Event()
        self._lock = threading.Lock()

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self.error = None
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self, timeout=0.8):
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)

    def running(self):
        thread = self._thread
        return thread is not None and thread.is_alive()

    def _run(self):
        try:
            import numpy as np
            import sounddevice as sd
        except Exception as exc:
            self.error = str(exc)
            return
        block = int(WAKE_SAMPLE_RATE * 0.15)
        while not self._stop.is_set():
            if self.should_pause():
                time.sleep(0.15)
                continue
            chunks = []
            speech = 0.0
            quiet_for = 0.0
            total = 0.0
            try:
                with sd.InputStream(samplerate=WAKE_SAMPLE_RATE, channels=1, dtype="int16") as stream:
                    while not self._stop.is_set() and not self.should_pause():
                        data, _ = stream.read(block)
                        arr = np.asarray(data, dtype=np.int16).reshape(-1, 1)
                        try:
                            rms = float(np.sqrt(np.mean(np.square(arr.astype(np.float32)))))
                        except Exception:
                            rms = 0.0
                        dur = len(arr) / float(WAKE_SAMPLE_RATE)
                        total += dur
                        if rms >= WAKE_RMS:
                            chunks.append(arr.copy())
                            speech += dur
                            quiet_for = 0.0
                        elif chunks:
                            chunks.append(arr.copy())
                            quiet_for += dur
                        if speech >= WAKE_MIN_SPEECH and quiet_for >= WAKE_SILENCE:
                            break
                        if total >= WAKE_MAX_PHRASE and speech >= WAKE_MIN_SPEECH:
                            break
            except Exception as exc:
                self.error = str(exc)
                if self._stop.wait(1.2):
                    break
                continue
            if self._stop.is_set() or self.should_pause():
                continue
            if speech < WAKE_MIN_SPEECH or not chunks:
                continue
            try:
                wav = _wav_bytes(chunks)
                text = self.transcribe(wav)
            except Exception as exc:
                self.error = str(exc)
                continue
            if self._stop.is_set():
                break
            hit, rest = match_wake(text)
            if hit:
                try:
                    self.on_wake(rest)
                except Exception:
                    pass
