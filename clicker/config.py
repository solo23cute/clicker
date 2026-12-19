"""Load and save the Clicker settings."""

import json
import os

# Each provider is an OpenAI-compatible chat endpoint.
PROVIDERS = {
    "free": {
        "label": "Clicker Free (no key, online)",
        "base_url": "https://text.pollinations.ai/openai",
        "model": "openai-fast",
        "needs_key": False,
        "key_url": "",
    },
    "gemini": {
        "label": "Google Gemini (free API key)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "model": "gemini-3.8-flash",
        "needs_key": True,
        "key_url": "https://aistudio.google.com/apikey",
    },
    "openrouter": {
        "label": "OpenRouter (free vision models)",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "qwen/qwen2.5-vl-72b-instruct:free",
        "needs_key": True,
        "key_url": "https://openrouter.ai/keys",
    },
    "ollama": {
        "label": "Ollama on this PC (free, offline)",
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5vl:7b",
        "needs_key": False,
        "key_url": "https://ollama.com/download",
    },
    "ollama_uncensored": {
        "label": "Ollama abliterated uncensored on this PC (free, with PC tools)",
        "base_url": "http://localhost:11434/v1",
        "model": "abliterant/qwen3.5-rana:9b",
        "needs_key": False,
        "key_url": "https://ollama.com/download",
    },
    "custom": {
        "label": "Other OpenAI-compatible API",
        "base_url": "",
        "model": "",
        "needs_key": True,
        "key_url": "",
    },
}

DEFAULT_IMAGE_ENDPOINT = "https://image.pollinations.ai/prompt"


def data_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Clicker")


def config_path():
    override = os.environ.get("CLICKER_CONFIG")
    if override:
        return override
    return os.path.join(data_dir(), "config.json")


def default_config(provider="free"):
    preset = PROVIDERS.get(provider) or PROVIDERS["free"]
    provider = provider if provider in PROVIDERS else "free"
    return {
        "provider": provider,
        "api_key": "",
        "base_url": preset["base_url"],
        "model": preset["model"],
        "hotkey": "ctrl+alt+space",
        "voice_hotkey": "ctrl+alt+v",
        "dictate_hotkey": "ctrl+alt+d",
        "pause_hotkey": "ctrl+alt+p",
        "persona": "jarvis",
        "ui_theme": "jarvis",
        "custom_instructions": "",
        "bridge_port": 32123,
        "phone_port": 8765,
        "phone_https_port": 8766,
        "phone_code": "",
        "phone_link_shown": False,
        "anywhere": True,
        "speak": True,
        "wake_word": False,
        "uncensored": False,
        "speech_rate": 1.0,
        "voice": "auto",
        "custom_voices": [],
        "accent": "clicker",
        "max_image_width": 1280,
        "max_tokens": 1200,
        "max_steps": 12,
        "allow_control": True,
        "allow_files": True,
        "allow_commands": True,
        "ask_commands": True,
        "show_pet": True,
        "image_endpoint": DEFAULT_IMAGE_ENDPOINT,
    }


def load_config():
    cfg = default_config()
    saved = {}
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            cfg.update({k: v for k, v in saved.items() if k in cfg})
        else:
            saved = {}
    except (OSError, ValueError):
        saved = {}
    # Older versions saved the friendly Clicker look; switch them to the Jarvis look once.
    if not saved.get("ui_theme"):
        cfg["ui_theme"] = "jarvis"
        if cfg.get("persona") in (None, "", "clicker"):
            cfg["persona"] = "jarvis"
    if not cfg.get("api_key"):
        env_key = (
            os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_AI_STUDIO_API_KEY")
            or os.environ.get("CLICKER_API_KEY")
            or ""
        )
        if env_key:
            cfg["api_key"] = env_key
    return cfg


def save_config(cfg):
    path = config_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return path


def provider_info(cfg):
    return PROVIDERS.get(cfg.get("provider"), PROVIDERS["custom"])
