"""Microphone recording and speech output with British neural voices and Windows speech fallback."""

import base64
import io
import os
import subprocess
import threading
import time
import wave

CREATE_NO_WINDOW = 0x08000000
SAMPLE_RATE = 16000
SPEECH_RMS = 450.0  # microphone level (int16) that counts as speech, not room noise


def synthesize_edge_mp3(text, voice_id, rate=1.0, pitch=0, timeout=30):
    """Make MP3 bytes with a free Microsoft Edge neural voice. Needs internet and edge-tts."""
    import asyncio
    import edge_tts

    text = str(text or "").strip()[:1200]
    if not text:
        raise ValueError("No text to speak.")
    try:
        rate = float(rate)
    except (TypeError, ValueError):
        rate = 1.0
    percent = max(-40, min(60, int(round((rate - 1.0) * 50))))
    try:
        pitch = int(round(float(pitch)))
    except (TypeError, ValueError):
        pitch = 0
    pitch_hz = max(-20, min(20, pitch))

    async def synth():
        talk = edge_tts.Communicate(text, voice_id, rate="%+d%%" % percent, pitch="%+dHz" % pitch_hz)
        chunks = []
        async for part in talk.stream():
            if part.get("type") == "audio" and part.get("data"):
                chunks.append(part["data"])
        return b"".join(chunks)

    try:
        audio = asyncio.run(asyncio.wait_for(synth(), timeout))
    except Exception as exc:
        raise RuntimeError("Voice service could not make audio: %s" % exc)
    if len(audio) < 300:
        raise RuntimeError("Voice service returned no audio.")
    return audio


class Recorder:
    """Record from the default microphone on demand."""

    def __init__(self):
        self.stream = None
        self.chunks = []
        self.recording = False
        self.started_at = 0.0
        self.last_loud_at = 0.0
        self.loud_seconds = 0.0

    def start(self):
        import sounddevice as sd

        self.chunks = []
        self.recording = True
        self.started_at = time.time()
        self.last_loud_at = 0.0
        self.loud_seconds = 0.0

        def on_audio(indata, frames, time_info, status):
            if not self.recording:
                return
            self.chunks.append(indata.copy())
            try:
                import numpy as np

                rms = float(np.sqrt(np.mean(np.square(indata.astype(np.float32)))))
            except Exception:
                rms = 0.0
            if rms >= SPEECH_RMS:
                self.last_loud_at = time.time()
                self.loud_seconds += float(frames) / float(SAMPLE_RATE)

        stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="int16", callback=on_audio
        )
        stream.start()
        self.stream = stream

    def stop(self):
        """Stop and return WAV bytes."""
        import numpy as np

        self.recording = False
        self._close()
        if not self.chunks:
            raise RuntimeError("No sound was recorded.")
        data = np.concatenate(self.chunks, axis=0)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(data.tobytes())
        return buf.getvalue()

    def cancel(self):
        self.recording = False
        self.chunks = []
        self._close()

    def _close(self):
        stream = self.stream
        self.stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass


class Speaker:
    """Read text out loud.

    First tries a free British neural voice (Microsoft Edge voices through the
    free `edge-tts` package, needs internet). If that fails, falls back to the
    built-in Windows voice, preferring British names when they are installed.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._proc = None
        self._gen = 0
        self._mci_alias = None
        self._mci_file = None

    def speak(self, text, rate=1.0, prefer=None, edge_voice=None, on_done=None, pitch=0):
        text = (text or "").strip()
        if not text:
            return
        if len(text) > 1500:
            text = text[:1497].rstrip() + "..."
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._stop_locked()
        worker = threading.Thread(
            target=self._run, args=(gen, text, rate, prefer, edge_voice, on_done, pitch), daemon=True
        )
        worker.start()

    def stop(self):
        with self._lock:
            self._gen += 1
            self._stop_locked()

    def is_active(self):
        """True while a voice is playing."""
        with self._lock:
            if self._mci_alias is not None:
                return True
            proc = self._proc
        if proc is not None:
            try:
                return proc.poll() is None
            except Exception:
                return False
        return False

    # --- internals ---

    def _stale(self, gen):
        with self._lock:
            return gen != self._gen

    def _run(self, gen, text, rate, prefer, edge_voice, on_done=None, pitch=0):
        if edge_voice and (self._speak_edge(gen, text, rate, edge_voice, on_done, pitch) if pitch
                           else self._speak_edge(gen, text, rate, edge_voice, on_done)):
            return
        if not self._stale(gen):
            self._speak_windows(gen, text, rate, prefer, on_done)

    def _call_done(self, gen, on_done):
        """Tell the caller that this speech finished. Skip it if speech was stopped or replaced."""
        if on_done is None or self._stale(gen):
            return
        try:
            on_done()
        except Exception:
            pass

    def _speak_edge(self, gen, text, rate, edge_voice, on_done=None, pitch=0):
        try:
            import tempfile
            import uuid
        except Exception:
            return False
        path = os.path.join(tempfile.gettempdir(), "clicker_voice_%s.mp3" % uuid.uuid4().hex[:10])
        try:
            audio = synthesize_edge_mp3(text, edge_voice, rate, pitch, timeout=25)
            with open(path, "wb") as f:
                f.write(audio)
        except Exception:
            self._remove(path)
            return False
        if self._stale(gen) or not os.path.isfile(path) or os.path.getsize(path) < 300:
            self._remove(path)
            return False
        return self._play_mp3(gen, path, on_done)

    def _play_mp3(self, gen, path, on_done=None):
        """Open, play, wait for the end and close the MP3 on this same worker thread.

        Windows MCI aliases belong to the thread that opened them. Status and stop
        commands from another thread fail with error 263, so the whole playback
        stays here and stop() only marks the generation as stale.
        """
        alias = "clicker_voice_%d" % gen
        if self._mci('open "%s" type mpegvideo alias %s' % (path, alias)) is None:
            self._remove(path)
            return False
        with self._lock:
            if gen != self._gen:
                self._mci("close %s" % alias)
                self._remove(path)
                return False
            self._mci_alias = alias
            self._mci_file = path
        if self._mci("play %s" % alias) is None:
            self._mci("close %s" % alias)
            with self._lock:
                if self._mci_alias == alias:
                    self._mci_alias = None
                    self._mci_file = None
            self._remove(path)
            return False
        try:
            length = int(self._mci("status %s length" % alias) or 0)
        except (TypeError, ValueError):
            length = 0
        started = time.time()
        deadline = started + (length / 1000.0 + 1.5 if length > 0 else 30.0)
        while not self._stale(gen) and time.time() < deadline:
            try:
                mode = (self._mci("status %s mode" % alias) or "").strip().lower()
            except Exception:
                mode = ""
            if mode in ("stopped", "not ready"):
                break
            time.sleep(0.05)
        self._mci("stop %s" % alias)
        self._mci("close %s" % alias)
        with self._lock:
            if self._mci_alias == alias:
                self._mci_alias = None
                self._mci_file = None
        self._remove(path)
        self._call_done(gen, on_done)
        return True

    @staticmethod
    def _mci(command):
        """Run one Windows MCI command. Return the text answer, or None on error."""
        try:
            import ctypes

            buf = ctypes.create_unicode_buffer(256)
            err = ctypes.windll.winmm.mciSendStringW(command, buf, 255, 0)
        except Exception:
            return None
        if err:
            return None
        return buf.value

    @staticmethod
    def _remove(path):
        try:
            if path and os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass

    def _speak_windows(self, gen, text, rate, prefer, on_done=None):
        try:
            rate_num = int(round((float(rate) - 1.0) * 5))
        except (TypeError, ValueError):
            rate_num = 0
        rate_num = max(-5, min(5, rate_num))
        b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
        pick = ""
        names = ["".join(ch for ch in str(n) if ch.isalnum() or ch == " ") for n in (prefer or ()) if str(n).strip()]
        if names:
            quoted = ",".join("'%s'" % n for n in names)
            pick = (
                "$wanted=@(%s); $pick=''; foreach($n in $wanted){ foreach($v in $s.GetInstalledVoices()){ "
                "if($v.VoiceInfo.Name -match $n){ $pick=$v.VoiceInfo.Name; break } }; if($pick){ break } }; "
                "if($pick){ $s.SelectVoice($pick) }; " % quoted
            )
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$t=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('%s')); "
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "%s$s.Rate=%d; $s.Speak($t)" % (b64, pick, rate_num)
        )
        with self._lock:
            if gen != self._gen:
                return
            self._kill_locked()
            try:
                proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                    creationflags=CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                proc = None
            self._proc = proc
        if proc is None:
            self._call_done(gen, on_done)
        else:
            threading.Thread(target=self._wait_windows, args=(gen, proc, on_done), daemon=True).start()

    def _wait_windows(self, gen, proc, on_done=None):
        try:
            proc.wait()
        except Exception:
            pass
        self._call_done(gen, on_done)

    def _kill_locked(self):
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
            except Exception:
                pass

    def _stop_locked(self):
        self._kill_locked()
        # MCI aliases are closed by the worker thread that owns them when it sees
        # the new generation. Calling MCI stop/close from this thread would fail.
        self._mci_alias = None
        self._mci_file = None
