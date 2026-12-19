"""Real-time voice mode: keep listening, start clear actions before the user finishes, and stop on "stop"."""

import io
import re
import threading
import time
import wave

SAMPLE_RATE = 16000
SPEECH_RMS = 450.0
BLOCK_SECONDS = 0.10
PARTIAL_EVERY = 0.40
PARTIAL_START = 0.26
MIN_SPEECH = 0.16
SILENCE_END = 0.48
MAX_UTTERANCE = 12.0

_STOP_RE = re.compile(
    r"^(?:(?:clicker|jarvis|hey|ok|okay)[\s,]+)*"
    r"(?:stop|stopped|halt|cancel|abort|wait|hold on|quiet|shut up|be quiet|never mind|nevermind)"
    r"(?:[\s,]+(?:it|now|please|talking|speaking|listening|everything|all|this|the task|the action))*"
    r"[\s.!?]*$",
    re.IGNORECASE,
)
_STOP_ANY_RE = re.compile(
    r"\b(?:clicker|jarvis)[\s,]+(?:please[\s,]+)?(?:stop|cancel|abort|halt)\b"
    r"|\b(?:stop|cancel|abort)[\s,]+(?:clicker|jarvis)\b"
    r"|\bstop[\s,]+(?:it|that|now|please|the task|the action)\b",
    re.IGNORECASE,
)
_EARLY_PREFIX = r"(?:(?:hey|ok|okay)[\s,]+)?(?:clicker|jarvis)[\s,]+|(?:please|can you|could you|would you|will you|i want you to|i need you to)[\s,]+"
_EARLY_VERBS = (
    "open", "launch", "click", "double click", "right click", "type", "press", "scroll",
    "go to", "navigate", "close", "minimize", "maximize", "take a screenshot", "call", "dial",
    "take screenshot", "show numbers", "lock the", "lock my", "play music", "play song",
    "pause music", "pause the music", "mute", "unmute", "volume up", "volume down",
    "next tab", "previous tab", "new tab", "close tab", "refresh page", "zoom in", "zoom out",
)
_FILLER_END = {
    "a", "an", "the", "to", "and", "or", "with", "my", "your", "our", "for", "in", "on", "at",
    "of", "from", "into", "then", "please", "could", "can", "would", "will", "should", "me",
    "it", "this", "that", "these", "those", "is", "are", "was", "were", "be", "by", "about",
}
_TRAILING_EMPTY = {"now", "please", "thanks", "thank you", "okay", "ok", "clicker", "jarvis"}
_LEADING_CONJ = ("and then ", "and ", "then ", "also ", "plus ")


def normalize_text(text):
    """Lowercase, keep letters and digits, and trim extra spaces."""
    raw = str(text or "").strip().lower()
    raw = raw.replace("real time", "real-time")
    raw = re.sub(r"[^a-z0-9'\- ]+", " ", raw)
    return " ".join(raw.split())


def is_stop_command(text):
    """True when the words are a stop, cancel or quiet command."""
    clean = normalize_text(text)
    if not clean:
        return False
    return bool(_STOP_RE.match(clean) or _STOP_ANY_RE.search(clean))


def is_mode_off_command(text):
    clean = normalize_text(text)
    return clean in ("stop listening", "stop voice mode", "turn off voice mode", "turn off real-time voice",
                     "stop real-time voice", "voice mode off", "real-time voice off")


def is_mode_on_command(text):
    clean = normalize_text(text)
    return clean in ("voice mode on", "real-time voice on", "real-time voice", "live voice",
                     "start real-time voice", "start voice mode", "live voice mode")


def _strip_prefix(text):
    clean = normalize_text(text)
    clean = re.sub(r"^(?:%s)" % _EARLY_PREFIX, "", clean).strip()
    return clean


def is_actionable_partial(text):
    """True when a partial sentence already sounds like a clear action Clicker can start."""
    clean = _strip_prefix(text)
    if not clean or is_stop_command(clean):
        return False
    words = clean.split()
    if len(words) < 2:
        return False
    if words[-1] in _FILLER_END:
        return False
    return any(clean == verb or clean.startswith(verb + " ") for verb in _EARLY_VERBS)


def meaningful_remainder(text):
    clean = normalize_text(text)
    for lead in _LEADING_CONJ:
        if clean.startswith(lead):
            clean = clean[len(lead):].strip()
            break
    clean = " ".join(w for w in clean.split() if w not in _TRAILING_EMPTY).strip()
    if not clean or clean in _TRAILING_EMPTY:
        return ""
    return clean


def looks_like_echo(text, spoken):
    """True when heard words mostly match words Jarvis is speaking right now."""
    heard = [w for w in normalize_text(text).split() if len(w) > 1]
    if len(heard) < 3:
        return False
    said = set(w for w in normalize_text(spoken).split() if len(w) > 1)
    if not said:
        return False
    hits = sum(1 for w in heard if w in said)
    return (hits / float(len(heard))) >= 0.6


class PartialCommandTracker:
    """Turn a stream of partial and final transcripts into early, final, continue or stop actions.

    - A clear action partial that repeats unchanged starts acting at once.
    - "stop" fires immediately, even from the first partial.
    - The final transcript is not sent twice. Words after the early part become a continuation.
    """

    def __init__(self, repeats_needed=2):
        self.repeats_needed = max(1, int(repeats_needed))
        self.last_partial = ""
        self.stable_count = 0
        self.early_sent = ""
        self.stop_sent = False
        self.finished = False

    def consider_partial(self, text):
        """Return (kind, payload): kind is 'ignore', 'stop' or 'early'."""
        clean = normalize_text(text)
        if not clean:
            return "ignore", None
        if is_stop_command(clean):
            if self.stop_sent:
                return "ignore", None
            self.stop_sent = True
            return "stop", clean
        if self.early_sent:
            return "ignore", None
        if is_actionable_partial(clean):
            if clean == self.last_partial:
                self.stable_count += 1
            else:
                self.last_partial = clean
                self.stable_count = 1
            if self.stable_count >= self.repeats_needed:
                self.early_sent = clean
                return "early", _strip_prefix(clean)
            return "ignore", None
        self.last_partial = clean
        self.stable_count = 1
        return "ignore", None

    def finish(self, text):
        """Return (kind, payload): 'ignore', 'stop', 'continue' or 'command'."""
        clean = normalize_text(text)
        if self.stop_sent:
            return "ignore", None
        if is_stop_command(clean):
            self.stop_sent = True
            return "stop", clean
        if not clean:
            return "ignore", None
        if not self.early_sent:
            return "command", clean
        early_words = self.early_sent.split()
        full_words = clean.split()
        common = 0
        for a, b in zip(early_words, full_words):
            if a != b:
                break
            common += 1
        if common >= min(2, len(early_words)) and len(full_words) > common:
            rest = meaningful_remainder(" ".join(full_words[common:]))
            if rest:
                return "continue", rest
        if clean == self.early_sent or clean.startswith(self.early_sent):
            return "ignore", None
        return "ignore", None


def wav_bytes(chunks):
    """Join int16 numpy chunks into one WAV file for the existing speech-to-text tools."""
    import numpy as np

    data = np.concatenate(chunks, axis=0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(data.tobytes())
    return buf.getvalue()


class RealtimeVoiceMode:
    """Continuous microphone listener for talk-over voice use.

    transcribe(wav_bytes) -> text uses the app's existing voice tools.
    on_command(text, early=False, continuation=False) starts work.
    on_stop(text='') cancels speech and the running task.
    status(text) shows short state updates.
    echo_check(text) -> True ignores words that are only Jarvis speaker echo.
    stream_factory / block_duration / thresholds can be replaced in tests.
    """

    def __init__(self, transcribe, on_command, on_stop, status=None, echo_check=None,
                 stream_factory=None, block_duration=BLOCK_SECONDS, partial_every=PARTIAL_EVERY,
                 partial_start=PARTIAL_START, silence_end=SILENCE_END, min_speech=MIN_SPEECH,
                 max_utterance=MAX_UTTERANCE, speech_rms=SPEECH_RMS):
        self.transcribe = transcribe
        self.on_command = on_command
        self.on_stop = on_stop
        self.status_cb = status
        self.echo_check = echo_check
        self.stream_factory = stream_factory
        self.block_duration = float(block_duration)
        self.partial_every = float(partial_every)
        self.partial_start = float(partial_start)
        self.silence_end = float(silence_end)
        self.min_speech = float(min_speech)
        self.max_utterance = float(max_utterance)
        self.speech_rms = float(speech_rms)
        self.error = None
        self._thread = None
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._busy_transcribe = False
        self._utterance_id = 0
        self._last_partial_at = 0.0
        self._spoken = ""

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self.error = None
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self, timeout=1.0):
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)

    def running(self):
        thread = self._thread
        return thread is not None and thread.is_alive()

    def set_spoken(self, text):
        """Remember what Jarvis is saying so microphone echo can be ignored."""
        self._spoken = str(text or "")

    def _emit_status(self, text):
        if self.status_cb is None:
            return
        try:
            self.status_cb(text)
        except Exception:
            pass

    def _run(self):
        try:
            import numpy as np
        except Exception as exc:
            self.error = "Voice needs numpy. Install it with: pip install numpy (%s)" % exc
            self._emit_status(self.error)
            return
        block = max(1, int(SAMPLE_RATE * self.block_duration))
        stream = None
        try:
            if self.stream_factory is not None:
                stream = self.stream_factory()
            else:
                import sounddevice as sd
                stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16")
            stream.start()
        except Exception as exc:
            self.error = "Cannot open the microphone for real-time voice: %s" % exc
            self._emit_status(self.error)
            return
        self._emit_status("Real-time voice is on. Talk over me. Say stop to stop.")
        try:
            while not self._stop.is_set():
                try:
                    result = stream.read(block)
                    data = result[0] if isinstance(result, tuple) else result
                    arr = np.asarray(data, dtype=np.int16).reshape(-1, 1)
                except Exception as exc:
                    self.error = str(exc)
                    if self._stop.wait(1.2):
                        break
                    continue
                self.feed_block(arr)
        finally:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
            self._emit_status("Real-time voice is off.")

    def feed_block(self, arr, now=None):
        """Process one block of int16 audio. Used by the mic loop and by tests."""
        import numpy as np

        now = time.time() if now is None else float(now)
        dur = float(len(arr)) / float(SAMPLE_RATE)
        try:
            rms = float(np.sqrt(np.mean(np.square(arr.astype(np.float32)))))
        except Exception:
            rms = 0.0
        loud = rms >= self.speech_rms
        with self._lock:
            if not hasattr(self, "_pre_roll"):
                self._pre_roll = []
            if not hasattr(self, "_chunks"):
                self._chunks = []
                self._in_speech = False
                self._speech_secs = 0.0
                self._quiet_secs = 0.0
                self._utt_start = 0.0
                self._next_partial = 0.0
                self._tracker = None
            if not self._in_speech:
                self._pre_roll.append(arr.copy())
                self._pre_roll = self._pre_roll[-4:]
                if not loud:
                    return
                self._in_speech = True
                self._chunks = list(self._pre_roll)
                self._pre_roll = []
                self._utterance_id += 1
                self._speech_secs = max(dur, 0.01)
                self._quiet_secs = 0.0
                self._utt_start = now
                self._next_partial = now + self.partial_start
                self._last_partial_at = 0.0
                self._tracker = PartialCommandTracker()
                self._emit_status("Listening...")
                return
            self._chunks.append(arr.copy())
            if loud:
                self._speech_secs += dur
                self._quiet_secs = 0.0
            else:
                self._quiet_secs += dur
            elapsed = now - self._utt_start
            if (now >= self._next_partial and self._speech_secs >= 0.30
                    and not self._busy_transcribe and now - self._last_partial_at >= self.partial_every - 0.01):
                chunks = list(self._chunks)
                utt = self._utterance_id
                self._next_partial = now + self.partial_every
                self._last_partial_at = now
                self._busy_transcribe = True
                self._start_transcribe(chunks, utt, final=False)
            if (self._speech_secs >= self.min_speech and self._quiet_secs >= self.silence_end) or elapsed >= self.max_utterance:
                if self._speech_secs >= self.min_speech:
                    chunks = list(self._chunks)
                    utt = self._utterance_id
                    tracker = self._tracker
                    self._in_speech = False
                    self._chunks = []
                    self._pre_roll = []
                    self._start_transcribe(chunks, utt, final=True, tracker=tracker)
                else:
                    self._in_speech = False
                    self._chunks = []
                    self._pre_roll = []

    def _start_transcribe(self, chunks, utt, final=False, tracker=None):
        try:
            wav = wav_bytes(chunks)
        except Exception:
            self._busy_transcribe = False
            return
        if self._stop.is_set():
            self._busy_transcribe = False
            return
        worker = threading.Thread(target=self._transcribe_worker,
                                  args=(wav, utt, final, tracker or self._tracker), daemon=True)
        worker.start()

    def _hidden_echo(self, text):
        if is_stop_command(text):
            return False
        check = self.echo_check
        if check is None:
            return False
        try:
            return bool(check(text))
        except Exception:
            return False

    def _transcribe_worker(self, wav, utt, final, tracker):
        try:
            text = self.transcribe(wav)
        except Exception as exc:
            with self._lock:
                self._busy_transcribe = False
            if not self._stop.is_set():
                self.error = str(exc)
                if final:
                    self._emit_status("Voice error: %s" % str(exc)[:120])
            return
        text = str(text or "").strip()
        with self._lock:
            self._busy_transcribe = False
        if self._stop.is_set() or not text:
            return
        if self._hidden_echo(text):
            return
        if not final:
            with self._lock:
                if utt != self._utterance_id and self._in_speech:
                    return
                if tracker is None or tracker is not self._tracker or tracker.finished:
                    return
                kind, payload = tracker.consider_partial(text)
            if kind == "stop":
                try:
                    self.on_stop(payload or text)
                except Exception:
                    pass
            elif kind == "early":
                try:
                    self.on_command(payload, early=True, continuation=False)
                except Exception:
                    pass
            return
        with self._lock:
            if tracker is None or tracker.finished:
                return
            tracker.finished = True
            kind, payload = tracker.finish(text)
        if kind == "stop":
            try:
                self.on_stop(payload or text)
            except Exception:
                pass
        elif kind == "command":
            try:
                self.on_command(payload, early=False, continuation=False)
            except Exception:
                pass
        elif kind == "continue":
            try:
                self.on_command(payload, early=False, continuation=True)
            except Exception:
                pass
