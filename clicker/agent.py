"""The agent loop: look at the screen, talk, call tools, check the screen again."""

import base64
import json
import time
from datetime import datetime

from . import ai, memory, streamer
from .config import PROVIDERS
from .personas import persona_prompt
from .prompt import SYSTEM_PROMPT, speech_text, split_response
from .tools import execute_tool, tool_schemas


class Cancelled(Exception):
    """The user stopped the task."""


def _user_message(text, jpeg):
    if not jpeg:
        return {"role": "user", "content": text}
    b64 = base64.b64encode(jpeg).decode("ascii")
    return {
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}},
            {"type": "text", "text": text},
        ],
    }


def _content_text(message):
    content = message.get("content")
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict)).strip()
    if isinstance(content, str):
        return content.strip()
    return ""


def _replay_assistant(message, calls, step):
    replay_calls = []
    for index, call in enumerate(calls):
        fn = call.get("function") or {}
        arguments = fn.get("arguments")
        if not isinstance(arguments, str):
            arguments = json.dumps(arguments or {})
        replay_calls.append({
            "id": call.get("id") or ("call_%d_%d" % (step, index)),
            "type": call.get("type") or "function",
            "function": {"name": fn.get("name") or "", "arguments": arguments},
        })
    replay = {
        "role": "assistant",
        "content": message.get("content") or "",
        "tool_calls": replay_calls,
    }
    for extra in ("reasoning_content", "extra_content"):
        if message.get(extra) is not None:
            replay[extra] = message[extra]
    return replay, replay_calls


def run(task, cfg, history, hooks):
    """Run one user request to the end. Return the final answer text."""
    now = datetime.now()
    store = getattr(hooks, "store", None) or memory.get_store()
    system = SYSTEM_PROMPT + persona_prompt(cfg, store=store) + "\nCurrent local date and time: %s, %s.\n" % (
        now.strftime("%A %d %B %Y"), now.strftime("%H:%M")
    )
    extra = (cfg.get("custom_instructions") or "").strip()
    if extra:
        system += "\nUser preferences and custom instructions:\n" + extra[:1200] + "\n"
    try:
        skills = store.list_skills()
    except Exception:
        skills = []
    if skills:
        skill_lines = []
        budget = 1600
        for item in skills:
            line = "- %s: %s" % (item.get("name", ""), (item.get("steps", "") or "")[:450])
            if len(line) > budget:
                break
            skill_lines.append(line)
            budget -= len(line)
        if skill_lines:
            system += "\nSaved skills you can follow when they fit the task:\n" + "\n".join(skill_lines) + "\n"
    try:
        streamer_text = streamer.profile_prompt()
    except Exception:
        streamer_text = ""
    if streamer_text:
        system += "\n" + streamer_text + "\n"
    messages = [{"role": "system", "content": system}]
    for item in history or []:
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content:
            messages.append({"role": role, "content": content})
    provider = str(cfg.get("provider") or "").lower()
    plain_only = provider == "free" or bool(PROVIDERS.get(provider, {}).get("plain_chat"))
    jpeg = None
    if not plain_only:
        jpeg, _size = hooks.capture()
    messages.append(_user_message(task, jpeg))
    tools = tool_schemas() if (cfg.get("allow_controls_enabled", True) and not plain_only) else None
    max_steps = max(1, int(cfg.get("max_steps") or 12))
    last_text = ""

    def is_paused():
        paused = getattr(hooks, "paused", None)
        return bool(paused()) if callable(paused) else False

    def checkpoint():
        while is_paused():
            if hooks.cancelled():
                raise Cancelled()
            time.sleep(0.15)
        if hooks.cancelled():
            raise Cancelled()

    stream_cb = getattr(hooks, "on_text", None)
    for step in range(max_steps):
        checkpoint()
        hooks.status("Thinking\u2026" if step == 0 else "Working\u2026")
        if stream_cb:
            try:
                stream_cb("")
            except Exception:
                pass
        message = ai.chat(messages, cfg, tools=tools, on_text=stream_cb)
        calls = message.get("tool_calls") or []
        text = _content_text(message)
        if text:
            last_text = text
        if not calls:
            checkpoint()
            return text or last_text or "I am done."

        # Talk about the next action, then do it.
        if text:
            spoken = speech_text(split_response(text)[0]) or speech_text(text)
            hooks.narrate(spoken)
        replay, replay_calls = _replay_assistant(message, calls, step)
        messages.append(replay)
        hooks.hide_ui()

        for index, call in enumerate(replay_calls):
            checkpoint()
            fn = call["function"]
            name = fn["name"]
            try:
                args = json.loads(fn["arguments"]) if fn["arguments"] else {}
            except ValueError:
                args = None
            if not isinstance(args, dict):
                result = "Bad arguments: the tool arguments were not a valid JSON object."
            else:
                print("Clicker tool: %s %s" % (name, json.dumps(args)[:300]))
                hooks.status("Working: %s" % name.replace("_", " "))
                result = execute_tool(name, args, cfg, hooks)
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "content": str(result)[:6000],
            })

        checkpoint()
        jpeg, _size = hooks.capture()
        messages.append(_user_message(
            "This is a new screenshot of the screen after your last actions. "
            "Continue the task. If it is finished, give your final answer and do not call tools.",
            jpeg,
        ))

    return last_text or "I stopped because the task took too many steps."
