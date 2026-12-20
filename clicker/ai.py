"""Talk to an OpenAI-compatible vision API using only the standard library."""

import base64
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request

from .config import PROVIDERS
from .personas import persona_prompt
from .prompt import SYSTEM_PROMPT


class AIError(Exception):
    """An error the user can read."""


# Extra free online chat services used when Clicker Free is busy. No key is needed.
FREE_FALLBACKS = (
    ("https://ai-gateway.kilo.ai/api/v1", ("upstage/solar-mini-4-5-free", "kilo-auto/free")),
    ("https://oai.endpoints.kepler.ai.cloud.ovh.net/v1", ("gpt-oss-20b", "Qwen3.5-9B")),
)


def _friendly_error(code, body, url=""):
    snippet = " ".join((body or "").split())[:220]
    if code in (401, 403):
        return (
            "The AI service refused the API key (error %d). "
            "Check the key in Settings. %s" % (code, snippet)
        )
    if code == 402 and "free_limit" in (body or "").lower():
        return (
            "Clicker Free is taking a short pause: the free online service allows one reply every 45 seconds "
            "on this network. Wait about a minute and try again, or pick Ollama on this PC in Settings "
            "for unlimited free chats and PC tools with no key."
        )
    if code == 429:
        lower_url = str(url or "").lower()
        if "freebuff" in lower_url:
            return (
                "Freebuff AI is rate-limited right now (error 429). "
                "Wait a moment, try another Freebuff model in Settings, or pick another provider."
            )
        if "pollinations" in lower_url:
            return (
                "The free online service is busy or rate-limited right now (error 429). "
                "Wait a few minutes, or pick Ollama on this PC in Settings for free offline use with no limit."
            )
        if "api.openai.com" in lower_url:
            return (
                "OpenAI says the rate limit or quota is reached (error 429). "
                "Wait a moment, check your OpenAI API billing and limits, or pick another provider in Settings."
            )
        return (
            "The AI service is busy or rate-limited right now (error 429). "
            "Wait a moment, or pick another provider in Settings."
        )
    return "The AI service returned error %d: %s" % (code, snippet)


def _post(url, payload, headers, timeout=120):
    data = json.dumps(payload).encode("utf-8")
    all_headers = {"Content-Type": "application/json"}
    all_headers.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=all_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        raise AIError(_friendly_error(exc.code, body, url))
    except urllib.error.URLError as exc:
        raise AIError("Cannot reach the AI service. Check your internet connection. (%s)" % exc.reason)
    except TimeoutError:
        raise AIError("The AI service took too long to answer. Try again.")
    try:
        return json.loads(raw)
    except ValueError:
        raise AIError("The AI service sent a reply that is not valid JSON.")


def _post_stream(url, payload, headers, timeout=120, on_text=None):
    """POST with stream: true and collect text and tool calls as they arrive."""
    data = json.dumps(payload).encode("utf-8")
    all_headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    all_headers.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=all_headers, method="POST")
    text_parts = []
    tool_map = {}
    saw_event = False
    raw_lines = []
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                if not line.startswith("data:"):
                    raw_lines.append(line)
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    break
                if not chunk:
                    continue
                try:
                    obj = json.loads(chunk)
                except ValueError:
                    continue
                if isinstance(obj, dict) and obj.get("error"):
                    err = obj.get("error")
                    if isinstance(err, dict):
                        raise AIError(_friendly_error(400, str(err.get("message") or err), url))
                    raise AIError(_friendly_error(400, str(err), url))
                saw_event = True
                for choice in (obj.get("choices") or []) if isinstance(obj, dict) else []:
                    if not isinstance(choice, dict):
                        continue
                    whole = choice.get("message")
                    if isinstance(whole, dict):
                        if whole.get("content"):
                            text_parts.append(str(whole.get("content")))
                        if whole.get("tool_calls"):
                            for tc in whole.get("tool_calls") or []:
                                fn = tc.get("function") or {}
                                tool_map.setdefault(len(tool_map), {
                                    "id": tc.get("id") or "call_stream_%d" % len(tool_map),
                                    "type": tc.get("type") or "function",
                                    "function": {"name": fn.get("name") or "", "arguments": str(fn.get("arguments") or "")},
                                })
                        if on_text:
                            try:
                                on_text("".join(text_parts))
                            except Exception:
                                pass
                        continue
                    delta = choice.get("delta") or {}
                    if not isinstance(delta, dict):
                        continue
                    piece = delta.get("content")
                    if isinstance(piece, list):
                        piece = "".join(p.get("text", "") for p in piece if isinstance(p, dict))
                    if piece:
                        text_parts.append(str(piece))
                        if on_text:
                            try:
                                on_text("".join(text_parts))
                            except Exception:
                                pass
                    for tc in delta.get("tool_calls") or []:
                        if not isinstance(tc, dict):
                            continue
                        index = int(tc.get("index") or 0)
                        slot = tool_map.setdefault(index, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                        if tc.get("id"):
                            slot["id"] = tc.get("id")
                        if tc.get("type"):
                            slot["type"] = tc.get("type")
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            slot["function"]["name"] += str(fn.get("name"))
                        if fn.get("arguments"):
                            slot["function"]["arguments"] += str(fn.get("arguments"))
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        raise AIError(_friendly_error(exc.code, body, url))
    except urllib.error.URLError as exc:
        raise AIError("Cannot reach the AI service. Check your internet connection. (%s)" % exc.reason)
    except TimeoutError:
        raise AIError("The AI service took too long to answer. Try again.")
    if not saw_event:
        raw = "".join(raw_lines)
        try:
            whole = json.loads(raw) if raw else {}
        except ValueError:
            raise AIError("The AI service sent a reply that is not valid JSON.")
        try:
            message = whole["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise AIError("The AI service sent an answer in an unexpected shape.")
        if not isinstance(message, dict):
            raise AIError("The AI service sent an answer in an unexpected shape.")
        if on_text and message.get("content"):
            try:
                on_text(str(message.get("content")))
            except Exception:
                pass
        return {"choices": [{"message": message}]}
    message = {"role": "assistant", "content": "".join(text_parts)}
    if tool_map:
        message["tool_calls"] = [tool_map[k] for k in sorted(tool_map)]
        for i, call in enumerate(message["tool_calls"]):
            if not call.get("id"):
                call["id"] = "call_stream_%d" % i
            if not call["function"].get("name"):
                call["function"]["name"] = "unknown_tool"
    return {"choices": [{"message": message}]}


def chat_url(base_url):
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise AIError("No API address is set. Open Settings and add one.")
    if base.endswith("/chat/completions"):
        return base
    if "text.pollinations.ai" in base.lower() and base.lower().endswith("/openai"):
        # Pollinations' free OpenAI-compatible URL is complete by itself.
        return base
    return base + "/chat/completions"


def build_messages(question, image_jpeg, history=None, cfg=None, store=None):
    messages = [{"role": "system", "content": SYSTEM_PROMPT + (persona_prompt(cfg, store=store) if cfg else "")}]
    for item in history or []:
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content:
            messages.append({"role": role, "content": content})
    if image_jpeg:
        b64 = base64.b64encode(image_jpeg).decode("ascii")
        content = [
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}},
            {"type": "text", "text": question},
        ]
        messages.append({"role": "user", "content": content})
    else:
        messages.append({"role": "user", "content": question})
    return messages


def _extract_text(message):
    content = message.get("content")
    if isinstance(content, list):
        text = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    elif isinstance(content, str):
        text = content
    else:
        text = ""
    return text


def chat(messages, cfg, tools=None, timeout=120, on_text=None):
    """Send messages to the model and return its raw message dict."""
    provider = str(cfg.get("provider") or "").lower()
    model = (cfg.get("model") or "").strip()
    if provider in ("chatgpt", "gemini_cli"):
        from . import ai_accounts
        if not model:
            model = ai_accounts.default_model(provider)
        try:
            return ai_accounts.chat_via_provider(provider, messages, model, cfg, timeout=timeout, on_text=on_text)
        except Exception as exc:
            raise AIError(str(exc))
    if not model:
        raise AIError("No model is set. Open Settings and add one.")
    url = chat_url(cfg.get("base_url"))
    free_online = (provider == "free"
                   or "pollinations" in str(cfg.get("base_url") or "").lower())
    plain_chat = free_online or bool(PROVIDERS.get(provider, {}).get("plain_chat"))
    headers = {}
    key = (cfg.get("api_key") or "").strip()
    if key:
        headers["Authorization"] = "Bearer " + key
    clean_messages = messages
    if plain_chat:
        # Pollinations free chat is text-only and has a 16,000 character prompt limit.
        clean_messages = []
        for item in messages:
            role = item.get("role")
            content = item.get("content")
            if isinstance(content, list):
                words = [part.get("text", "") for part in content if isinstance(part, dict) and part.get("text")]
                content = " ".join(words).strip() or "Help me with the task in my message."
            text_value = str(content or "")
            if role == "system":
                # Plain-chat services reject long PC-control prompts and cannot call tools.
                # A short friendly system message is enough for chat.
                text_value = ("You are Clicker, a friendly, honest AI assistant. "
                              "Answer in simple, clear language and keep answers short unless asked for detail.")
            else:
                text_value = text_value[:1200]
            clean_messages.append({"role": role, "content": text_value})
        systems = [m for m in clean_messages if m.get("role") == "system"]
        others = [m for m in clean_messages if m.get("role") != "system"][-5:]
        clean_messages = systems + others
    payload = {"model": model, "messages": clean_messages}
    max_tokens = int(cfg.get("max_tokens") or 1200)
    payload["max_tokens"] = max_tokens
    if tools and not plain_chat:
        payload["tools"] = tools
    streaming = bool(on_text) and bool(cfg.get("stream_replies", True))

    def send(pl, target_url=None):
        use_url = target_url or url
        if streaming:
            try:
                return _post_stream(use_url, dict(pl, stream=True), headers, timeout, on_text)
            except AIError as exc:
                msg = str(exc).lower()
                if ("error 400" in msg or "error 404" in msg or "error 405" in msg or "error 422" in msg
                        or "error 501" in msg or "not valid json" in msg or "stream" in msg):
                    data_plain = _post(use_url, pl, headers, timeout=timeout)
                    if on_text:
                        try:
                            note = data_plain["choices"][0]["message"]
                            if isinstance(note, dict) and note.get("content"):
                                on_text(str(note.get("content")))
                        except Exception:
                            pass
                    return data_plain
                raise
        return _post(use_url, pl, headers, timeout=timeout)

    def ask_primary():
        try:
            data = send(payload)
        except AIError as exc:
            text = str(exc).lower()
            if "error 400" in text and "max_tokens" in text:
                payload.pop("max_tokens", None)
                payload["max_completion_tokens"] = max_tokens
                data = send(payload)
            elif free_online and "invalid model" in text:
                # The free service sometimes renames its one anonymous model; try the other name once.
                payload["model"] = "openai" if payload.get("model") != "openai" else "openai-fast"
                data = send(payload)
            elif plain_chat and "error 400" in text:
                # Last try for plain chat: drop tools and token limits.
                payload.pop("tools", None)
                payload.pop("max_tokens", None)
                data = send(payload)
            elif plain_chat and ("error 413" in text or "payload_too_large" in text):
                # Retry with a short system prompt and only the latest messages.
                short = []
                for item in clean_messages:
                    if item.get("role") == "system":
                        short.append({"role": "system", "content": "You are Clicker, a helpful, honest, friendly AI assistant. Answer briefly in simple language. The user chat follows."})
                    else:
                        short.append({"role": item.get("role"), "content": str(item.get("content") or "")[:900]})
                payload["messages"] = short[:1] + short[1:][-4:]
                payload.pop("tools", None)
                payload.pop("max_tokens", None)
                data = send(payload)
            elif tools and "error 400" in text and ("tool" in text or "function" in text):
                raise AIError(
                    "This model or provider does not accept tools. "
                    "Pick Clicker Free or Freebuff AI for plain chat, Ollama on this PC for free tools, or Google Gemini in Settings."
                )
            else:
                raise
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise AIError("The AI service sent an answer in an unexpected shape.")
        if not isinstance(message, dict):
            raise AIError("The AI service sent an answer in an unexpected shape.")
        return message

    if not free_online:
        return ask_primary()

    try:
        return ask_primary()
    except AIError as primary_error:
        fallback_errors = [str(primary_error)]
        for base_url, models in FREE_FALLBACKS:
            for fb_model in models:
                fb_payload = {"model": fb_model, "messages": clean_messages, "max_tokens": max_tokens}
                try:
                    fb_data = send(fb_payload, chat_url(base_url))
                    fb_msg = fb_data["choices"][0]["message"]
                    if isinstance(fb_msg, dict) and _extract_text(fb_msg).strip():
                        return fb_msg
                    fallback_errors.append("%s returned an empty answer" % fb_model)
                except (AIError, KeyError, IndexError, TypeError) as exc:
                    fallback_errors.append("%s: %s" % (fb_model, str(exc)[:120]))
        joined = " ".join(fallback_errors).lower()
        if "free_limit" in joined or "45 seconds" in joined or "rate" in joined:
            raise AIError(
                "The free online AI services are busy right now. Wait about a minute and try again, "
                "or pick Ollama on this PC in Settings for free offline chats and PC tools with no key."
            )
        raise AIError(
            "The free online AI services did not answer. Check your internet connection, or pick Ollama "
            "on this PC in Settings for free offline chats and PC tools with no key. (%s)" % fallback_errors[-1][:160]
        )


def ask(question, image_jpeg, cfg, history=None):
    """Simple one-shot question without tools. Returns answer text."""
    message = chat(build_messages(question, image_jpeg, history), cfg, tools=None)
    text = _extract_text(message)
    if not text.strip():
        raise AIError("The AI service returned an empty answer. Try again.")
    return text


_LOCAL_WHISPER_CACHE = {}


def _has_faster_whisper():
    try:
        return importlib.util.find_spec("faster_whisper") is not None
    except Exception:
        return False


def _whisper_cli():
    return shutil.which("whisper") or ""


def _windows_speech_available():
    """True when Windows built-in speech recognition can run here (no key needed)."""
    if os.name != "nt":
        return False
    return bool(shutil.which("powershell.exe") or shutil.which("powershell"))


def _transcribe_windows(wav_bytes, cfg=None):
    """Turn speech into text with Windows built-in speech recognition, offline and free."""
    ps = shutil.which("powershell.exe") or shutil.which("powershell")
    if os.name != "nt" or not ps:
        raise AIError("Windows Speech is not available on this PC.")
    out_dir = tempfile.mkdtemp(prefix="clicker_stt_win_")
    try:
        wav_path = os.path.join(out_dir, "speech.wav")
        with open(wav_path, "wb") as f:
            f.write(wav_bytes)
        script_path = os.path.join(out_dir, "listen.ps1")
        script = (
            "param([string]$Wav)\n"
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
            "Add-Type -AssemblyName System.Speech\n"
            "$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine\n"
            "$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))\n"
            "$rec.SetInputToWaveFile($Wav)\n"
            "$result = $rec.Recognize()\n"
            "if ($result -and $result.Text) { [Console]::Out.WriteLine($result.Text) }\n"
            "$rec.Dispose()\n"
        )
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script)
        kwargs = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "timeout": 45}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000
        proc = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script_path, wav_path], **kwargs)
        stdout = proc.stdout.decode("utf-8", "replace").strip()
        stderr = proc.stderr.decode("utf-8", "replace").strip()
        if proc.returncode != 0:
            raise AIError("Windows Speech could not listen: %s" % (stderr or ("error %d" % proc.returncode))[:160])
        text = " ".join(stdout.split())
        if not text:
            raise AIError("I could not understand the recording. Please try again.")
        return text
    except AIError:
        raise
    except subprocess.TimeoutExpired:
        raise AIError("Windows Speech took too long to listen. Try again.")
    except Exception as exc:
        raise AIError("Windows Speech failed: %s" % str(exc)[:160])
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def local_stt_available(cfg=None):
    """True when offline speech-to-text can run here (faster-whisper, Whisper CLI or Windows Speech)."""
    return bool(_has_faster_whisper() or _whisper_cli() or _windows_speech_available())


def transcribe_local(wav_bytes, cfg=None):
    """Turn speech into text offline with faster-whisper or the OpenAI Whisper command."""
    cfg = cfg or {}
    model_name = str(cfg.get("local_stt_model") or os.environ.get("CLICKER_WHISPER_MODEL") or "base").strip() or "base"
    out_dir = ""
    path = ""
    try:
        fd, path = tempfile.mkstemp(prefix="clicker_stt_", suffix=".wav")
        with os.fdopen(fd, "wb") as f:
            f.write(wav_bytes)
        text = ""
        if _has_faster_whisper():
            from faster_whisper import WhisperModel
            model = _LOCAL_WHISPER_CACHE.get(model_name)
            if model is None:
                model = WhisperModel(model_name, device="cpu", compute_type="int8")
                _LOCAL_WHISPER_CACHE[model_name] = model
            segments, _info = model.transcribe(path)
            text = "".join(getattr(seg, "text", "") for seg in segments).strip()
        elif _whisper_cli():
            out_dir = tempfile.mkdtemp(prefix="clicker_stt_out_")
            cmd = [_whisper_cli(), path, "--model", model_name, "--output_format", "txt", "--output_dir", out_dir]
            kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "timeout": 300}
            if os.name == "nt":
                kwargs["creationflags"] = 0x08000000
            subprocess.run(cmd, **kwargs)
            txt_path = os.path.join(out_dir, os.path.splitext(os.path.basename(path))[0] + ".txt")
            if os.path.isfile(txt_path):
                with open(txt_path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read().strip()
        elif _windows_speech_available():
            return _transcribe_windows(wav_bytes, cfg)
        else:
            raise AIError("Local speech-to-text is not installed. Install faster-whisper (pip install faster-whisper) or OpenAI Whisper, or add a Google Gemini key in Settings.")
        if not text:
            raise AIError("I could not understand the recording. Please try again.")
        return text
    except AIError:
        raise
    except Exception as exc:
        raise AIError("Local speech-to-text failed: %s" % str(exc)[:160])
    finally:
        for target in (path,):
            try:
                if target and os.path.isfile(target):
                    os.remove(target)
            except OSError:
                pass
        if out_dir:
            shutil.rmtree(out_dir, ignore_errors=True)


def can_transcribe(cfg):
    """True when voice input and the wake word can work via Windows Speech, offline Whisper or a Gemini key."""
    cfg = cfg or {}
    base = str(cfg.get("base_url") or "").strip()
    key = str(cfg.get("api_key") or "").strip()
    gemini = "generativelanguage.googleapis.com" in base and bool(key)
    return gemini or local_stt_available(cfg)


def _transcribe_gemini(wav_bytes, base, key, model):
    if "/v1beta" in base:
        native = base[: base.index("/v1beta")] + "/v1beta"
    else:
        native = "https://generativelanguage.googleapis.com/v1beta"
    url = "%s/models/%s:generateContent" % (native, model)
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "inline_data": {
                            "mime_type": "audio/wav",
                            "data": base64.b64encode(wav_bytes).decode("ascii"),
                        }
                    },
                    {
                        "text": (
                            "Transcribe this recording to plain text in the language "
                            "that is spoken. Reply with only the transcription and "
                            "nothing else."
                        )
                    },
                ]
            }
        ]
    }
    data = _post(url, payload, {"x-goog-api-key": key})
    try:
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
    except (KeyError, IndexError, TypeError):
        text = ""
    if not text:
        raise AIError("I could not understand the recording. Please try again.")
    return text


def transcribe(wav_bytes, cfg):
    """Turn recorded speech into text with Gemini, or offline with local Whisper when installed."""
    base = (cfg.get("base_url") or "").strip()
    key = (cfg.get("api_key") or "").strip()
    model = (cfg.get("model") or "").strip()
    if "generativelanguage.googleapis.com" in base and key and model:
        try:
            return _transcribe_gemini(wav_bytes, base, key, model)
        except AIError:
            if local_stt_available(cfg):
                return transcribe_local(wav_bytes, cfg)
            raise
    if local_stt_available(cfg):
        return transcribe_local(wav_bytes, cfg)
    if "generativelanguage.googleapis.com" not in base:
        raise AIError(
            "Voice input works on Windows with built-in Windows Speech (no key), offline with local Whisper, "
            "or with a Google Gemini key. Type your question instead, or install faster-whisper."
        )
    if not key:
        raise AIError("Add your free Gemini API key in Settings to use voice input, or install faster-whisper for offline voice input.")
    raise AIError("No model is set. Open Settings and add one.")
