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
        "note": "No key needed. Clicker Free uses free online AI services and tries another when one is busy. Voice input works offline on Windows with no key. For unlimited free chats with PC tools, pick Ollama on this PC.",
    },
    "freebuff": {
        "label": "Freebuff AI (free API key)",
        "base_url": "https://api.freebuff.page/v1",
        "model": "deepseek/deepseek-v4-flash-fast",
        "needs_key": True,
        "key_url": "https://freebuff.com/account/api",
        "key_hint": "Get a free Freebuff API key",
        "key_error": "Paste your free Freebuff API key first.",
        "note": "Freebuff AI is OpenAI-compatible and chats fast in text. Simple PC actions like playing games, opening apps, screenshots and music still run right away on the PC. For full PC tools and screen vision, use Ollama on this PC or Google Gemini.",
        "plain_chat": True,
    },
    "chatgpt": {
        "label": "ChatGPT account (Codex sign-in)",
        "base_url": "",
        "model": "gpt-6-luna",
        "needs_key": False,
        "key_url": "https://chatgpt.com/",
        "key_hint": "Sign in with your ChatGPT account through the official Codex CLI. No API key needed.",
        "note": "Uses the Codex CLI sign-in already on this PC. Counts toward your ChatGPT plan. Plain chat only; simple PC actions still run locally.",
        "plain_chat": True,
    },
    "gemini_cli": {
        "label": "Google Gemini account (Google sign-in)",
        "base_url": "",
        "model": "auto",
        "needs_key": False,
        "key_url": "https://antigravity.google/docs/cli",
        "key_hint": "Sign in with your Google account through the official Antigravity CLI (agy) or Gemini CLI. No API key needed.",
        "note": "Uses Google sign-in through the official Antigravity CLI (agy), or Gemini CLI when that is installed. Plain chat only; simple PC actions still run locally.",
        "plain_chat": True,
    },
    "openai": {
        "label": "ChatGPT / OpenAI (paid API key)",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4.1-mini",
        "needs_key": True,
        "key_url": "https://platform.openai.com/api-keys",
        "key_hint": "Get an OpenAI API key (paid; ChatGPT plans do not include API credit)",
        "key_error": "Paste your OpenAI API key first. ChatGPT plans do not include API credit.",
    },
    "anthropic": {
        "label": "Claude / Anthropic (paid API key)",
        "base_url": "https://api.anthropic.com/v1/",
        "model": "claude-sonnet-5-5",
        "needs_key": True,
        "key_url": "https://platform.claude.com/settings/keys",
        "key_hint": "Get an Anthropic API key (paid; Claude plans do not include API credit)",
        "key_error": "Paste your Anthropic API key first. Claude plans do not include API credit.",
        "note": "Claude uses Anthropic's OpenAI-compatible endpoint. PC tools work only if that endpoint supports them for your key.",
    },
    "deepseek": {
        "label": "DeepSeek (paid API key)",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-flash",
        "needs_key": True,
        "key_url": "https://platform.deepseek.com/api_keys",
        "key_hint": "Get a DeepSeek API key (paid)",
        "key_error": "Paste your DeepSeek API key first.",
        "note": "DeepSeek is OpenAI-compatible and can use PC tools when the model supports them.",
    },
    "gemini": {
        "label": "Google Gemini (free API key)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "model": "gemini-3.8-flash",
        "needs_key": True,
        "key_url": "https://aistudio.google.com/apikey",
        "key_hint": "Get a free Google Gemini API key",
        "key_error": "Paste your free Google Gemini API key first.",
    },
    "openrouter": {
        "label": "OpenRouter (free vision models)",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "qwen/qwen2.5-vl-72b-instruct:free",
        "needs_key": True,
        "key_url": "https://openrouter.ai/keys",
        "key_hint": "Get a free OpenRouter API key",
        "key_error": "Paste your OpenRouter API key first.",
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
        "label": "Any AI (OpenAI-compatible API)",
        "base_url": "",
        "model": "",
        "needs_key": False,
        "key_url": "",
        "key_hint": "Use any OpenAI-compatible API",
        "key_error": "Paste your API key if the service needs one.",
    },
}

DEFAULT_IMAGE_ENDPOINT = "https://image.pollinations.ai/prompt"
AVATAR_SHAPES = ("orb", "hexagon", "diamond", "star", "shield", "robot")


def avatar_shape(cfg=None):
    shape = str((cfg or {}).get("avatar") or "orb").strip().lower()
    return shape if shape in AVATAR_SHAPES else "orb"


def output_dir(kind, cfg=None):
    """Folder where Clicker saves games, designs, projects, models and pictures.

    When base_dir is set in Settings (or CLICKER_OUTPUT_DIR), each kind goes in a
    clear subfolder under it. Otherwise the classic Documents folders are used.
    """
    kind = str(kind or "games").strip().lower()
    env_names = {
        "games": ("CLICKER_GAMES_DIR",),
        "projects": ("CLICKER_PROJECTS_DIR",),
        "designs": ("CLICKER_DESIGNS_DIR", "CLICKER_ART_DIR"),
        "models": ("CLICKER_MODELS_DIR",),
        "pictures": ("CLICKER_PICTURES_DIR",),
        "screenshots": ("CLICKER_PICTURES_DIR",),
    }.get(kind, ())
    for env_name in env_names:
        override = (os.environ.get(env_name) or "").strip()
        if override:
            return os.path.abspath(os.path.expanduser(override))
    base = str((cfg or {}).get("base_dir") or os.environ.get("CLICKER_OUTPUT_DIR") or "").strip()
    if base:
        sub = {"games": "Games", "projects": "Projects", "designs": "Designs", "art": "Designs",
               "models": "Models", "pictures": "Pictures", "screenshots": "Pictures"}.get(kind, "Other")
        return os.path.join(os.path.abspath(os.path.expanduser(base)), sub)
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    if kind in ("pictures", "screenshots"):
        return os.path.join(home, "Pictures", "Clicker")
    folder = {"games": "ClickerGames", "projects": "ClickerProjects", "designs": "ClickerDesigns",
              "art": "ClickerDesigns", "models": "ClickerModels"}.get(kind, "Clicker")
    return os.path.join(home, "Documents", folder)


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
        "provider_profiles": {},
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
        "realtime_voice": False,
        "jarvis_live_listen": True,
        "stream_replies": True,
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
        "action_mode": "drive",
        "action_speed": "balanced",
        "model_speed": "default",
        "safety_gate": True,
        "show_pet": True,
        "avatar": "orb",
        "base_dir": "",
        "image_endpoint": DEFAULT_IMAGE_ENDPOINT,
        "ha_url": "",
        "ha_token": "",
    }


def use_free(cfg):
    """Switch a config to Clicker Free, the online provider that needs no key."""
    preset = PROVIDERS["free"]
    cfg["provider"] = "free"
    cfg["api_key"] = ""
    cfg["base_url"] = preset["base_url"]
    cfg["model"] = preset["model"]
    return cfg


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
    if not cfg.get("base_dir"):
        cfg["base_dir"] = (os.environ.get("CLICKER_OUTPUT_DIR") or "").strip()
    if not cfg.get("ha_url"):
        cfg["ha_url"] = (os.environ.get("HOME_ASSISTANT_URL") or os.environ.get("HASS_URL") or "").strip()
    if not cfg.get("ha_token"):
        cfg["ha_token"] = (os.environ.get("HOME_ASSISTANT_TOKEN") or os.environ.get("HASS_TOKEN") or "").strip()
    if not cfg.get("api_key"):
        env_names = {
            "freebuff": ("FREEBUFF_API_KEY",),
            "openai": ("OPENAI_API_KEY",),
            "anthropic": ("ANTHROPIC_API_KEY",),
            "deepseek": ("DEEPSEEK_API_KEY",),
            "gemini": ("GEMINI_API_KEY", "GOOGLE_AI_STUDIO_API_KEY"),
        }.get(cfg.get("provider"), ("GEMINI_API_KEY", "GOOGLE_AI_STUDIO_API_KEY"))
        for env_name in env_names + ("CLICKER_API_KEY",):
            env_key = os.environ.get(env_name, "")
            if env_key:
                cfg["api_key"] = env_key
                break
    provider = str(cfg.get("provider") or "free").strip().lower()
    preset = PROVIDERS.get(provider)
    if preset is None:
        use_free(cfg)
    else:
        cfg["provider"] = provider
        if not str(cfg.get("base_url") or "").strip() and preset.get("base_url"):
            cfg["base_url"] = preset["base_url"]
        if not str(cfg.get("model") or "").strip() and preset.get("model"):
            cfg["model"] = preset["model"]
        if preset.get("needs_key") and not str(cfg.get("api_key") or "").strip():
            # A key is never required: without one, Clicker uses its free online provider.
            use_free(cfg)
        elif provider == "custom" and not (str(cfg.get("base_url") or "").strip()
                                           and str(cfg.get("model") or "").strip()):
            use_free(cfg)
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
