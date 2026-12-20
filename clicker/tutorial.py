"""First-run welcome chat: asks the user's name and plans, and saves them to memory."""

import re
from datetime import datetime

MAX_NAME = 60
MAX_PLANS = 400

_NAME_PATTERNS = (
    re.compile(r"\b(?:my name is|i am called|i'm called|call me|you can call me)\s+([A-Za-z][A-Za-z' -]{0,40}?)(?=\s+(?:and|but|from)\b|[,.;!?]|$)", re.I),
    re.compile(r"\b(?:i'm|i am|this is)\s+([A-Za-z][A-Za-z' -]{0,40}?)(?=\s+(?:and|but|from)\b|[,.;!?]|$)", re.I),
)
_NAME_BAD = {"i", "im", "i'm", "it's", "its", "good", "fine", "ok", "okay", "here", "ready", "sorry", "not", "just", "a", "an", "the", "tired", "happy", "sad", "busy", "back"}


def extract_name(text):
    """Get a short name from an answer like 'My name is Alex'."""
    raw = " ".join(str(text or "").split())
    if not raw:
        return ""
    for pattern in _NAME_PATTERNS:
        found = pattern.search(raw)
        if found:
            candidate = found.group(1).strip(" .,!?:;\"'")
            words = candidate.split()
            if words and words[0].lower() not in _NAME_BAD:
                return " ".join(words[:4])[:MAX_NAME]
    first = raw.split(",")[0].strip(" .,!?:;\"'")
    words = first.split()
    if words and words[0].lower() in _NAME_BAD:
        return ""
    return " ".join(words[:4])[:MAX_NAME]


def first_step(store, force=False):
    """Return 'name', 'plans', 'done', or None when the welcome chat is complete."""
    if force:
        return "name"
    profile = store.profile()
    if profile.get("tutorial_done"):
        return None
    if not str(profile.get("name") or "").strip():
        return "name"
    if not str(profile.get("plans") or "").strip():
        return "plans"
    return "done"


def tutorial_pending(store):
    """True when the user has not finished the welcome chat."""
    try:
        return not bool(store.profile().get("tutorial_done"))
    except Exception:
        return False


def reset(store):
    """Clear the welcome answers so the chat starts again from the name question."""
    store.set_profile(name="", plans="", tutorial_done=False)


def save_answer(store, step, text):
    """Save one welcome answer in the profile and as a remembered fact."""
    answer = " ".join(str(text or "").split())
    if not answer:
        return ""
    if step == "name":
        name = extract_name(answer) or answer[:MAX_NAME]
        store.set_profile(name=name)
        store.add_fact("User's name is %s." % name)
        return name
    if step == "plans":
        plans = answer[:MAX_PLANS]
        store.set_profile(plans=plans)
        store.add_fact("User's plans: %s" % plans[:240])
        return plans
    return ""


def finish(store):
    store.set_profile(tutorial_done=True, tutorial_at=datetime.now().replace(microsecond=0).isoformat())


def question(step, name="", speaker="Clicker", wake_ready=True):
    """Words spoken for each step of the welcome chat."""
    who = str(name or "").strip() or "friend"
    if step == "name":
        return "Hi! I am %s. Before we start, who am I talking to? Tell me your name." % speaker
    if step == "plans":
        return ("Nice to meet you, %s! What are you planning or working on these days? "
                "Tell me about your projects and plans." % who)
    if wake_ready:
        listen = ("I will keep listening in the background. Say \"Hey Clicker\" or \"Hey Jarvis\" "
                  "whenever you need help with a project, a program, or anything at all.")
    else:
        listen = ("Install offline Whisper or add a free Gemini key in Settings, then turn on the wake word, "
                  "and I will listen in the background. For now, ask me anything by typing or clicking Talk.")
    return "Thanks, %s! I am ready. %s" % (who, listen)
