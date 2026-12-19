"""Talk to an OpenAI-compatible vision API using only the standard library."""

import base64
import json
import urllib.error
import urllib.request

from .personas import persona_prompt
from .prompt import SYSTEM_PROMPT


class AIError(Exception):
    """An error the user can read."""


def _friendly_error(code, body):
    snippet = " ".join((body or "").split())[:220]
    if code in (401, 403):
        return (
            "The AI service refused the API key (error %d). "
            "Check the key in Settings. %s" % (code, snippet)
        )
    if code == 429:
        return (
            "The free usage limit is reached (error 429). "
            "Wait a few minutes, or pick another provider in Settings."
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
        raise AIError(_friendly_error(exc.code, body))
    except urllib.error.URLError as exc:
        raise AIError("Cannot reach the AI service. Check your internet connection. (%s)" % exc.reason)
    except TimeoutError:
        raise AIError("The AI service took too long to answer. Try again.")
    try:
        return json.loads(raw)
    except ValueError:
        raise AIError("The AI service sent a reply that is not valid JSON.")


def chat_url(base_url):
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise AIError("No API address is set. Open Settings and add one.")
    if base.endswith("/chat/completions"):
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


def chat(messages, cfg, tools=None, timeout=120):
    """Send messages to the model and return its raw message dict."""
    model = (cfg.get("model") or "").strip()
    if not model:
        raise AIError("No model is set. Open Settings and add one.")
    url = chat_url(cfg.get("base_url"))
    headers = {}
    key = (cfg.get("api_key") or "").strip()
    if key:
        headers["Authorization"] = "Bearer " + key
    payload = {"model": model, "messages": messages}
    max_tokens = int(cfg.get("max_tokens") or 1200)
    payload["max_tokens"] = max_tokens
    if tools:
        payload["tools"] = tools
    try:
        data = _post(url, payload, headers, timeout=timeout)
    except AIError as exc:
        text = str(exc).lower()
        if "error 400" in text and ("max_tokens" in text or "max_completion_tokens" in text):
            payload.pop("max_tokens", None)
            payload["max_completion_tokens"] = max_tokens
            data = _post(url, payload, headers, timeout=timeout)
        elif tools and "error 400" in text and ("tool" in text or "function" in text):
            raise AIError(
                "This model or provider does not accept tools. "
                "Pick Google Gemini in Settings, or use a model that supports tools."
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


def ask(question, image_jpeg, cfg, history=None):
    """Simple one-shot question without tools. Returns answer text."""
    message = chat(build_messages(question, image_jpeg, history), cfg, tools=None)
    text = _extract_text(message)
    if not text.strip():
        raise AIError("The AI service returned an empty answer. Try again.")
    return text


def can_transcribe(cfg):
    """True when voice input and the wake word have a Gemini key to use."""
    cfg = cfg or {}
    base = str(cfg.get("base_url") or "").strip()
    key = str(cfg.get("api_key") or "").strip()
    return "generativelanguage.googleapis.com" in base and bool(key)


def transcribe(wav_bytes, cfg):
    """Turn recorded speech into text. Works with Gemini's native API."""
    base = (cfg.get("base_url") or "").strip()
    if "generativelanguage.googleapis.com" not in base:
        raise AIError(
            "Voice input works with a Google Gemini key. "
            "Type your question instead, or pick Gemini in Settings."
        )
    key = (cfg.get("api_key") or "").strip()
    if not key:
        raise AIError("Add your free Gemini API key in Settings to use voice input.")
    model = (cfg.get("model") or "").strip()
    if not model:
        raise AIError("No model is set. Open Settings and add one.")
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
