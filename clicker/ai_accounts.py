"""Sign in to ChatGPT and Gemini accounts and switch models for PC and phone.

Clicker does not store the account passwords or reuse another app's code.
ChatGPT uses the official Codex CLI sign-in that is already on the PC.
Gemini uses the official Gemini CLI Google sign-in, or a Google AI Studio key.
Both accounts stay signed in when you switch between them.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from .config import PROVIDERS, config_path, save_config

CHATGPT_PROVIDER = "chatgpt"
GEMINI_CLI_PROVIDER = "gemini_cli"
GEMINI_API_PROVIDER = "gemini"
DEFAULT_CHATGPT_MODEL = "gpt-6-luna"
DEFAULT_GEMINI_CLI_MODEL = "auto"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_CLI_MODELS = [
    {"id": "auto", "label": "Gemini auto (picks a good model)", "note": "Best for phone and everyday use."},
    {"id": "flash", "label": "Gemini Flash (fast, best for phone)", "note": "Quick answers."},
    {"id": "pro", "label": "Gemini Pro (stronger, best for PC)", "note": "Deeper answers; slower."},
]
FALLBACK_GEMINI_API_MODELS = ["gemini-3.8-flash", "gemini-3.1-flash", "gemini-3.8-pro"]
ANTIGRAVITY_FALLBACK_MODELS = [
    {"id": "gemini-helium-high", "label": "Gemini Helium (High)", "note": "Strong model for PC."},
    {"id": "gemini-helium-medium", "label": "Gemini Helium (Medium)", "note": "Balanced model."},
    {"id": "gemini-helium-low", "label": "Gemini Helium (Low)", "note": "Fast model for phone."},
]
FALLBACK_CHATGPT_MODELS = [
    {"id": "gpt-6-luna", "label": "GPT-6-Luna", "note": "Fast and affordable model for easier tasks."},
    {"id": "gpt-5.6-luna", "label": "GPT-5.6-Luna", "note": "Legacy fast model for simpler tasks."},
]


def _no_window():
    return 0x08000000 if os.name == "nt" else 0


def _cmd_prefix(path):
    path = str(path or "")
    if os.name == "nt" and path.lower().endswith((".cmd", ".bat")):
        return [os.environ.get("COMSPEC", "cmd.exe"), "/c", path]
    return [path]


def _codex_home():
    return os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def _gemini_home():
    return os.environ.get("CLICKER_GEMINI_HOME") or os.path.join(os.path.expanduser("~"), ".gemini")


def _clicker_tools():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Clicker", "tools")


def _version_key(path):
    nums = [int(n) for n in re.findall(r"\d+", path)]
    return tuple(nums) if nums else (0,)


def find_codex():
    """Return the path to a Codex CLI binary, or an empty string."""
    override = (os.environ.get("CLICKER_CODEX_BIN") or "").strip()
    if override and os.path.isfile(override):
        return override
    which = shutil.which("codex")
    if which:
        return which
    candidates = []
    appdata = os.environ.get("APPDATA") or ""
    localappdata = os.environ.get("LOCALAPPDATA") or ""
    for base in (os.path.join(appdata, "Opensky", "connector"),
                 os.path.join(localappdata, "Programs", "Opensky", "connector"),
                 os.path.join(_clicker_tools(), "codex")):
        if not os.path.isdir(base):
            continue
        direct = os.path.join(base, "codex.exe")
        if os.path.isfile(direct):
            candidates.append(direct)
        try:
            for name in os.listdir(base):
                folder = os.path.join(base, name)
                for exe in ("codex.exe", "codex.cmd"):
                    path = os.path.join(folder, exe)
                    if os.path.isfile(path):
                        candidates.append(path)
        except OSError:
            pass
    for path in (
        os.path.join(os.path.expanduser("~"), ".local", "bin", "codex.exe"),
        os.path.join(os.path.expanduser("~"), ".local", "bin", "codex"),
    ):
        if os.path.isfile(path):
            candidates.append(path)
    candidates.sort(key=_version_key, reverse=True)
    return candidates[0] if candidates else ""


def _bootstrap_gemini_cli_wrapper():
    """Find a Gemini CLI installed in Clicker's tools folder (if any)."""
    tools = os.path.join(_clicker_tools(), "gemini")
    candidates = [
        os.path.join(tools, "gemini.cmd"),
        os.path.join(tools, "node_modules", ".bin", "gemini.cmd"),
        os.path.join(tools, "node_modules", "@google", "gemini-cli", "dist", "index.js"),
    ]
    return next((p for p in candidates if os.path.isfile(p)), "")


def find_gemini_cli():
    """Return the path to the official Gemini CLI, or an empty string."""
    override = (os.environ.get("CLICKER_GEMINI_BIN") or "").strip()
    if override and os.path.isfile(override):
        return override
    which = shutil.which("gemini")
    if which:
        return which
    appdata = os.environ.get("APPDATA") or ""
    for path in (
        os.path.join(appdata, "npm", "gemini.cmd"),
        _bootstrap_gemini_cli_wrapper(),
        os.path.join(os.path.expanduser("~"), ".local", "bin", "gemini"),
    ):
        if path and os.path.isfile(path):
            return path
    return ""


def _agy_bin_from(folder):
    for name in ("agy.exe", "agy"):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return path
    return ""


def find_antigravity():
    """Return the path to Google's official Antigravity CLI (agy), or an empty string."""
    override = (os.environ.get("CLICKER_AGY_BIN") or "").strip()
    if override and os.path.isfile(override):
        return override
    which = shutil.which("agy")
    if which:
        return which
    localappdata = os.environ.get("LOCALAPPDATA") or ""
    candidates = []
    if localappdata:
        candidates.append(_agy_bin_from(os.path.join(localappdata, "agy", "bin")))
    candidates.append(_agy_bin_from(os.path.join(os.path.expanduser("~"), "AppData", "Local", "agy", "bin")))
    candidates.append(_agy_bin_from(os.path.join(os.path.expanduser("~"), ".local", "bin")))
    for path in candidates:
        if path:
            return path
    return ""


def _run_short(cmd, timeout=12):
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, stdin=subprocess.DEVNULL, creationflags=_no_window())
        return proc.returncode, (proc.stdout or ""), (proc.stderr or "")
    except Exception:
        return -1, "", ""


def antigravity_status():
    """Check Google Antigravity CLI (agy) sign-in without showing tokens."""
    agy = find_antigravity()
    if not agy:
        return {"installed": False, "binary": "", "signed_in": False, "email": "", "detail": ""}
    rc, out, err = _run_short(_cmd_prefix(agy) + ["login", "--status"], timeout=12)
    text = (out + "\n" + err).strip()
    match = re.search(r"Signed in as\s+([^\s(]+)", text, re.I)
    email = match.group(1) if match else ""
    mode = ""
    paren = re.search(r"Signed in as\s+\S+\s*\(([^)]+)\)", text, re.I)
    if paren:
        mode = paren.group(1).strip()
    signed_in = rc == 0 and "signed in as" in text.lower()
    detail = ""
    if signed_in:
        detail = "Signed in with Google" + ((" as %s" % email) if email else "") + ((" (%s)." % mode) if mode else ".")
    return {"installed": True, "binary": agy, "signed_in": signed_in, "email": email,
            "mode": mode, "detail": detail}


def antigravity_models():
    """Return Gemini models from Google Antigravity CLI."""
    agy = find_antigravity()
    rows = []
    if agy:
        rc, out, err = _run_short(_cmd_prefix(agy) + ["models"], timeout=20)
        for raw in (out + "\n" + err).splitlines():
            line = raw.strip()
            if not line or "\t" not in line:
                continue
            name, label = line.split("\t", 1)
            name = name.strip()
            label = label.strip() or name
            if not re.match(r"^[a-z0-9][a-z0-9._-]+$", name):
                continue
            rows.append({"id": name, "label": label, "note": "Google Antigravity model."})
    return rows or [dict(m) for m in ANTIGRAVITY_FALLBACK_MODELS]


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def codex_auth():
    """Read the Codex login state. Never returns token strings."""
    path = os.path.join(_codex_home(), "auth.json")
    data = _read_json(path)
    tokens = data.get("tokens") if isinstance(data.get("tokens"), dict) else {}
    mode = str(data.get("auth_mode") or "").lower()
    signed_in = bool(tokens.get("access_token") or tokens.get("id_token"))
    if not signed_in and data.get("OPENAI_API_KEY"):
        return {"signed_in": True, "kind": "api_key", "detail": "Codex is signed in with an OpenAI API key.",
                "email": "", "plan": "", "auth_path": path}
    email = ""
    plan = ""
    id_token = tokens.get("id_token")
    if isinstance(id_token, str) and id_token.count(".") >= 2:
        try:
            payload = id_token.split(".")[1]
            payload += "=" * (-len(payload) % 4)
            claims = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
            email = str(claims.get("email") or "")
            plan = str(claims.get("plan_type") or claims.get("https://api.openai.com/auth") or "")
        except Exception:
            pass
    if signed_in:
        detail = "Signed in with ChatGPT" + ((" as %s" % email) if email else "") + "."
        return {"signed_in": True, "kind": mode or "chatgpt", "detail": detail,
                "email": email, "plan": plan, "auth_path": path}
    return {"signed_in": False, "kind": "", "detail": "Not signed in to ChatGPT yet.", "email": "",
            "plan": "", "auth_path": path}


def _codex_login_status_fast(codex_path):
    if not codex_path:
        return ""
    try:
        proc = subprocess.run(_cmd_prefix(codex_path) + ["login", "status"], capture_output=True, text=True,
                              timeout=12, stdin=subprocess.DEVNULL, creationflags=_no_window())
        return ((proc.stdout or "") + " " + (proc.stderr or "")).strip().lower()
    except Exception:
        return ""


def codex_status():
    codex = find_codex()
    auth = codex_auth()
    if codex and not auth.get("signed_in"):
        text = _codex_login_status_fast(codex)
        if "logged in" in text and "not logged in" not in text:
            auth = dict(auth, signed_in=True, kind="chatgpt", detail="Signed in with ChatGPT.")
    return {"installed": bool(codex), "binary": codex, "signed_in": bool(auth.get("signed_in")),
            "kind": auth.get("kind", ""), "detail": auth.get("detail", ""), "email": auth.get("email", ""),
            "plan": auth.get("plan", "")}


def codex_models():
    """Return ChatGPT models from Codex's model cache, with simple notes."""
    cache = _read_json(os.path.join(_codex_home(), "models_cache.json"))
    rows = []
    for item in cache.get("models") or []:
        if not isinstance(item, dict):
            continue
        slug = str(item.get("slug") or item.get("id") or "").strip()
        if not slug:
            continue
        visibility = str(item.get("visibility") or "list").lower()
        if visibility == "hide":
            continue
        rows.append({
            "id": slug,
            "label": str(item.get("display_name") or slug),
            "note": str(item.get("description") or ""),
            "priority": int(item.get("priority") or 999),
        })
    if not rows:
        rows = [dict(item, priority=i + 1) for i, item in enumerate(FALLBACK_CHATGPT_MODELS)]
    rows.sort(key=lambda r: (r.get("priority", 999), r.get("id", "")))
    return [{"id": r["id"], "label": r["label"], "note": r["note"]} for r in rows]


def _gemini_cli_creds():
    homes = [_gemini_home(), os.path.join(os.path.expanduser("~"), ".config", "gemini")]
    for home in homes:
        data = _read_json(os.path.join(home, "oauth_creds.json"))
        if data.get("access_token") or data.get("refresh_token"):
            return True, os.path.join(home, "oauth_creds.json")
    return False, ""


def gemini_status(cfg=None):
    cfg = cfg or {}
    agy = antigravity_status()
    gemini = find_gemini_cli()
    signed_in_cli, creds_path = _gemini_cli_creds()
    backend = ""
    signed_in = False
    if agy.get("signed_in"):
        signed_in = True
        backend = "antigravity"
    elif signed_in_cli:
        signed_in = True
        backend = "gemini_cli"
    key = str(_profile(cfg, GEMINI_API_PROVIDER).get("api_key") or "").strip()
    if not key:
        env_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_AI_STUDIO_API_KEY") or ""
        key = env_key.strip()
    detail = []
    if backend == "antigravity":
        detail.append(agy.get("detail") or "Signed in with Google (Antigravity CLI).")
    elif backend == "gemini_cli":
        detail.append("Signed in with a Google account (Gemini CLI).")
    elif agy.get("installed"):
        detail.append("Antigravity CLI (agy) is installed but not signed in yet.")
    elif gemini:
        detail.append("Gemini CLI is installed but not signed in yet.")
    else:
        detail.append("Antigravity CLI (agy) is not installed on this PC.")
    if key:
        detail.append("Gemini API key is saved.")
    return {"installed": bool(agy.get("installed") or gemini), "binary": agy.get("binary") or gemini,
            "signed_in": bool(signed_in), "backend": backend, "agy_installed": bool(agy.get("installed")),
            "email": agy.get("email", ""), "creds_path": creds_path, "has_key": bool(key),
            "detail": " ".join(detail)}


def _profile(cfg, provider):
    profiles = cfg.get("provider_profiles") if isinstance(cfg, dict) else None
    if isinstance(profiles, dict) and isinstance(profiles.get(provider), dict):
        return profiles[provider]
    if isinstance(cfg, dict) and str(cfg.get("provider") or "") == provider:
        return {"api_key": cfg.get("api_key", ""), "base_url": cfg.get("base_url", ""),
                "model": cfg.get("model", "")}
    return {}


def gemini_api_models(api_key, timeout=8):
    key = str(api_key or "").strip()
    if not key:
        return []
    url = GEMINI_API_BASE + "/models?key=" + urllib.parse.quote(key, safe="")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Clicker"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        return []
    rows = []
    for item in data.get("models") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").split("/")[-1]
        methods = item.get("supportedGenerationMethods") or item.get("supportedActions") or []
        if not name or not any("generateContent" in str(m) for m in methods):
            continue
        low_name = (name + " " + str(item.get("displayName") or "")).lower()
        if any(word in low_name for word in ("tts", "text-to-speech", "audio", "embedding", "imagen", "image", "veo", "live", "aqa")):
            continue
        rows.append({"id": name, "label": str(item.get("displayName") or name), "note": str(item.get("description") or "")})
    return rows


def gemini_account_models(cfg=None):
    """Models for the Gemini account sign-in (Antigravity CLI or Gemini CLI)."""
    gem = gemini_status(cfg)
    if gem.get("backend") == "antigravity":
        return antigravity_models()
    if gem.get("installed") or gem.get("signed_in"):
        return [dict(m) for m in GEMINI_CLI_MODELS]
    return []


def _gemini_api_models(cfg=None):
    cfg = cfg or {}
    key = str(_profile(cfg, GEMINI_API_PROVIDER).get("api_key") or "").strip()
    if not key:
        key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_AI_STUDIO_API_KEY") or "").strip()
    if not key:
        return []
    live = gemini_api_models(key)
    if live:
        return live
    return [{"id": m, "label": m, "note": "Gemini API model."} for m in FALLBACK_GEMINI_API_MODELS]


def gemini_models(cfg=None):
    return _gemini_api_models(cfg) or gemini_account_models(cfg)


def _pick_recommended(models, surface):
    if not models:
        return ""
    rows = list(models)
    if surface == "phone":
        for m in rows:
            text = (str(m.get("id", "")) + " " + str(m.get("label", "")) + " " + str(m.get("note", ""))).lower()
            if "auto" in text or "flash" in text or "fast" in text or "affordable" in text or "low" in text:
                return m["id"]
        for m in rows:
            text = (str(m.get("id", "")) + " " + str(m.get("label", ""))).lower()
            if "medium" in text:
                return m["id"]
        return rows[0]["id"]
    for m in rows:
        text = (str(m.get("id", "")) + " " + str(m.get("label", "")) + " " + str(m.get("note", ""))).lower()
        if "pro" in text or "terra" in text or "high" in text or "reasoning" in text:
            return m["id"]
    return rows[0]["id"]


def default_model(provider):
    if provider == CHATGPT_PROVIDER:
        models = codex_models()
        return models[0]["id"] if models else DEFAULT_CHATGPT_MODEL
    if provider == GEMINI_CLI_PROVIDER:
        models = gemini_account_models()
        return models[0]["id"] if models else DEFAULT_GEMINI_CLI_MODEL
    return PROVIDERS.get(provider, {}).get("model", "")


def model_catalog(cfg=None):
    """Return signed-in accounts, models and good picks for phone and PC."""
    cfg = cfg or {}
    cg = codex_status()
    gm = gemini_status(cfg)
    cg_models = codex_models()
    gm_account_models = gemini_account_models(cfg)
    gm_api_models = _gemini_api_models(cfg)
    accounts = [
        {
            "provider": CHATGPT_PROVIDER,
            "name": "ChatGPT account (Codex sign-in)",
            "connected": bool(cg.get("signed_in")),
            "status": cg.get("detail", ""),
            "binary": cg.get("binary", ""),
            "models": cg_models,
            "phone_model": _pick_recommended(cg_models, "phone"),
            "pc_model": _pick_recommended(cg_models, "pc"),
            "help": "Uses the official Codex CLI sign-in on this PC. No API key needed.",
        },
        {
            "provider": GEMINI_CLI_PROVIDER,
            "name": "Google Gemini account (Google sign-in)",
            "connected": bool(gm.get("signed_in")),
            "status": gm.get("detail", ""),
            "binary": gm.get("binary", ""),
            "models": gm_account_models,
            "phone_model": _pick_recommended(gm_account_models, "phone"),
            "pc_model": _pick_recommended(gm_account_models, "pc"),
            "help": "Uses the official Google Antigravity CLI (agy) sign-in on this PC, or Gemini CLI if that is installed. No API key needed.",
        },
        {
            "provider": GEMINI_API_PROVIDER,
            "name": "Google Gemini API key",
            "connected": bool(gm.get("has_key")),
            "status": "Gemini API key is saved." if gm.get("has_key") else "Paste a free key from aistudio.google.com/apikey.",
            "binary": "",
            "models": gm_api_models if gm.get("has_key") else [],
            "phone_model": _pick_recommended(gm_api_models, "phone") if gm.get("has_key") else "",
            "pc_model": _pick_recommended(gm_api_models, "pc") if gm.get("has_key") else "",
            "help": "Works without installing a Google CLI. Add a key below and press Save Gemini key.",
        },
    ]
    current_provider = str(cfg.get("provider") or "free")
    current_model = str(cfg.get("model") or "")
    return {
        "ok": True,
        "current": {"provider": current_provider, "model": current_model,
                    "label": (PROVIDERS.get(current_provider) or {}).get("label", current_provider)},
        "accounts": accounts,
        "recommended": {
            CHATGPT_PROVIDER: {"phone": _pick_recommended(cg_models, "phone"), "pc": _pick_recommended(cg_models, "pc")},
            GEMINI_CLI_PROVIDER: {"phone": _pick_recommended(gm_account_models, "phone"),
                                  "pc": _pick_recommended(gm_account_models, "pc")},
            GEMINI_API_PROVIDER: {"phone": _pick_recommended(gm_api_models, "phone") if gm.get("has_key") else "",
                                  "pc": _pick_recommended(gm_api_models, "pc") if gm.get("has_key") else ""},
        },
    }


def start_login(provider):
    """Open the official sign-in window for ChatGPT or Gemini on this PC."""
    provider = str(provider or "").strip().lower()
    if provider == CHATGPT_PROVIDER:
        codex = find_codex()
        if not codex:
            return {"ok": False, "message": "Codex CLI was not found on this PC. Install Codex CLI or OpenSky, then try again."}
        try:
            subprocess.Popen(_cmd_prefix(codex) + ["login"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=_no_window())
        except Exception as exc:
            return {"ok": False, "message": "Could not start ChatGPT sign-in: %s" % exc}
        return {"ok": True, "message": "Opened ChatGPT sign-in in your browser. Finish signing in, then press Check accounts."}
    if provider == GEMINI_CLI_PROVIDER:
        agy = find_antigravity()
        if agy:
            try:
                subprocess.Popen(_cmd_prefix(agy) + ["login"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, creationflags=_no_window())
            except Exception as exc:
                return {"ok": False, "message": "Could not start Google sign-in: %s" % exc}
            return {"ok": True, "message": "Opened Google sign-in in your browser (Antigravity CLI). Finish signing in, then press Check accounts."}
        gemini = find_gemini_cli()
        if not gemini:
            return {"ok": False, "message": "Google sign-in needs the official Antigravity CLI (agy) or Gemini CLI. Install Antigravity CLI from antigravity.google/docs/cli, then press Sign in with Google again. You can also use a Gemini API key below."}
        prefix = _cmd_prefix(gemini)
        flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
        try:
            subprocess.Popen(prefix, cwd=os.path.expanduser("~"), creationflags=flags)
        except Exception as exc:
            return {"ok": False, "message": "Could not open Gemini sign-in: %s" % exc}
        return {"ok": True, "message": "Opened Gemini CLI in a new window. Pick Sign in with Google there and finish signing in. Then press Check accounts."}
    return {"ok": False, "message": "Unknown account type."}


def save_gemini_key(cfg, api_key):
    """Verify and save a Google AI Studio key without losing other providers."""
    key = str(api_key or "").strip()
    if not key:
        return {"ok": False, "message": "Paste a Google Gemini API key first."}
    models = gemini_api_models(key, timeout=10)
    if not models:
        return {"ok": False, "message": "Google did not accept that key, or this PC could not reach Google. Check the key and try again."}
    profiles = dict(cfg.get("provider_profiles") or {})
    old = dict(profiles.get(GEMINI_API_PROVIDER) or {})
    old.update({"api_key": key, "base_url": PROVIDERS[GEMINI_API_PROVIDER]["base_url"],
                "model": old.get("model") or _pick_recommended(models, "pc") or PROVIDERS[GEMINI_API_PROVIDER]["model"]})
    profiles[GEMINI_API_PROVIDER] = old
    cfg["provider_profiles"] = profiles
    if str(cfg.get("provider") or "") == GEMINI_API_PROVIDER:
        cfg["api_key"] = key
    save_config(cfg)
    return {"ok": True, "message": "Gemini API key saved. %d Gemini models found." % len(models), "models": models}


def remember_profile(cfg, provider=None, api_key=None, base_url=None, model=None):
    """Keep the current provider's key and model so switching back restores it."""
    profiles = dict(cfg.get("provider_profiles") or {})
    original_provider = str(cfg.get("provider") or "").strip().lower()
    provider = str(provider or original_provider or "").strip().lower()
    if provider == original_provider and api_key is None and base_url is None and model is None:
        api_key = cfg.get("api_key", "")
        base_url = cfg.get("base_url", "")
        model = cfg.get("model", "")
    if provider:
        row = dict(profiles.get(provider) or {})
        if api_key is not None:
            row["api_key"] = str(api_key or "")
        if base_url is not None:
            row["base_url"] = str(base_url or "")
        if model is not None:
            row["model"] = str(model or "")
        profiles[provider] = row
    cfg["provider_profiles"] = profiles
    return profiles


def switch_model(cfg, provider, model="", surface="pc"):
    """Switch the provider and model for both PC and phone, keeping both sign-ins."""
    provider = str(provider or "").strip().lower()
    if provider not in PROVIDERS:
        return {"ok": False, "message": "Unknown AI provider."}
    if provider == CHATGPT_PROVIDER:
        st = codex_status()
        if not st.get("signed_in"):
            return {"ok": False, "message": "ChatGPT is not signed in yet. Press Sign in with ChatGPT first."}
    elif provider == GEMINI_CLI_PROVIDER:
        st = gemini_status(cfg)
        if not st.get("signed_in"):
            return {"ok": False, "message": "Gemini is not signed in with a Google account yet. Press Sign in with Google first, or use a Gemini API key."}
    elif provider == GEMINI_API_PROVIDER:
        st = gemini_status(cfg)
        if not st.get("has_key"):
            return {"ok": False, "message": "Add a Google Gemini API key first."}
    profiles = remember_profile(cfg)
    preset = PROVIDERS[provider]
    saved = dict(profiles.get(provider) or {})
    models = []
    if provider == CHATGPT_PROVIDER:
        models = codex_models()
    elif provider == GEMINI_CLI_PROVIDER:
        models = gemini_account_models(cfg)
    elif provider == GEMINI_API_PROVIDER:
        models = _gemini_api_models(cfg)
    valid_ids = [m["id"] for m in models] if models else []
    model = str(model or "").strip()
    if model and valid_ids and model not in valid_ids:
        return {"ok": False, "message": "That model is not in the list for %s." % preset["label"]}
    if not model:
        model = saved.get("model") or _pick_recommended(models, surface) or preset.get("model", "")
    if provider in (CHATGPT_PROVIDER, GEMINI_CLI_PROVIDER):
        base_url = ""
        api_key = ""
    else:
        base_url = saved.get("base_url") or preset.get("base_url", "")
        api_key = saved.get("api_key", "")
        if provider == GEMINI_API_PROVIDER and not api_key:
            api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_AI_STUDIO_API_KEY") or ""
    cfg["provider"] = provider
    cfg["model"] = model
    cfg["base_url"] = base_url
    cfg["api_key"] = api_key
    remember_profile(cfg, provider, api_key=api_key, base_url=base_url, model=model)
    try:
        save_config(cfg)
    except OSError as exc:
        return {"ok": False, "message": "Could not save the model choice: %s" % exc}
    label = preset.get("label", provider)
    return {"ok": True, "provider": provider, "model": model, "label": label,
            "message": "Now using %s with model %s on your PC and phone." % (label, model)}


def _message_text(message):
    content = message.get("content")
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                if part.get("text"):
                    parts.append(str(part["text"]))
                elif isinstance(part.get("image_url"), dict) and part["image_url"].get("url"):
                    parts.append({"image": part["image_url"]["url"]})
        text = "\n".join(str(p) for p in parts if isinstance(p, str))
        images = [p["image"] for p in parts if isinstance(p, dict)]
        return text, images
    return str(content or ""), []


def _prompt_from_messages(messages):
    chunks = []
    images = []
    for item in messages or []:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "user")
        text, imgs = _message_text(item)
        images.extend(imgs)
        if role == "system":
            chunks.append("System instructions:\n" + text)
        elif role == "assistant":
            chunks.append("Assistant:\n" + text)
        else:
            chunks.append("User:\n" + text)
    chunks.append("Answer the latest user message directly. Do not use tools or change files.")
    return "\n\n".join(chunks), images


def _save_images(images, folder):
    paths = []
    for data_url in images:
        if not isinstance(data_url, str) or ";base64," not in data_url:
            continue
        try:
            raw = base64.b64decode(data_url.split(";base64,", 1)[1])
            path = os.path.join(folder, "screen_%d.jpg" % (len(paths) + 1))
            with open(path, "wb") as f:
                f.write(raw)
            paths.append(path)
        except Exception:
            pass
    return paths


def _friendly_cli_error(provider, text):
    low = str(text or "").lower()
    if provider == CHATGPT_PROVIDER:
        if "not logged in" in low or "log in" in low or "sign in" in low or "401" in low or "unauthorized" in low:
            return "ChatGPT is not signed in. Open Settings > AI Accounts and press Sign in with ChatGPT."
        return "ChatGPT (Codex) could not answer: %s" % (" ".join(str(text or "").split())[:220] or "unknown error")
    if "not logged in" in low or "login" in low or "sign in" in low or "authentication" in low or "oauth" in low:
        return "Gemini is not signed in. Open Settings > AI Accounts and press Sign in with Google."
    return "Gemini could not answer: %s" % (" ".join(str(text or "").split())[:220] or "unknown error")


def _run_codex_exec(codex, model, prompt, image_paths, timeout):
    folder = tempfile.mkdtemp(prefix="clicker_codex_")
    cmd = _cmd_prefix(codex) + [
        "exec", "--json", "--skip-git-repo-check", "--ephemeral", "-s", "read-only",
        "-c", 'web_search="disabled"', "-c", 'approval_policy="never"',
        "-C", folder, "-m", model,
    ]
    for path in image_paths:
        cmd += ["-i", path]
    cmd += ["-"]
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, cwd=folder, creationflags=_no_window())
    except subprocess.TimeoutExpired:
        raise RuntimeError("ChatGPT took too long to answer. Try again or pick a faster model.")
    except Exception as exc:
        raise RuntimeError("Could not start ChatGPT (Codex): %s" % exc)
    finally:
        try:
            shutil.rmtree(folder, ignore_errors=True)
        except Exception:
            pass
    out = proc.stdout or ""
    err = proc.stderr or ""
    text = ""
    failure = ""
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "item.completed":
            item = event.get("item") or {}
            if isinstance(item, dict) and item.get("type") == "agent_message":
                value = item.get("text") or item.get("content") or ""
                if isinstance(value, str) and value.strip():
                    text = value.strip()
            elif isinstance(item, dict) and item.get("type") == "error":
                if str(item.get("severity") or "").lower() != "warning":
                    failure = failure or str(item.get("message") or "")
        elif kind in ("turn.failed", "error"):
            message = event.get("message") or (event.get("error") or {}).get("message") if isinstance(event.get("error"), dict) else event.get("message")
            if message:
                failure = str(message)
    if text:
        return text
    if proc.returncode != 0 or failure:
        raise RuntimeError(_friendly_cli_error(CHATGPT_PROVIDER, failure or err or "exit code %s" % proc.returncode))
    raise RuntimeError(_friendly_cli_error(CHATGPT_PROVIDER, err or "The reply was empty."))


def _run_antigravity(agy, model, prompt, timeout):
    folder = tempfile.mkdtemp(prefix="clicker_agy_")
    # Send the prompt on stdin as stream-json. Windows limits command-line arguments
    # to about 32 KB, and Clicker's full instructions can be longer than that.
    cmd = _cmd_prefix(agy) + ["--input-format", "stream-json", "--output-format", "stream-json", "--print=",
                              "--disable-slash-commands"]
    model = str(model or "").strip()
    if model and model.lower() != "auto":
        cmd += ["--model", model]
    user_event = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
    try:
        proc = subprocess.run(cmd, input=user_event, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, cwd=folder, creationflags=_no_window())
    except subprocess.TimeoutExpired:
        raise RuntimeError("Gemini took too long to answer. Try again or pick a faster model.")
    except Exception as exc:
        raise RuntimeError("Could not start Antigravity CLI (agy): %s" % exc)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    deltas = []
    result = None
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("event")
        if kind == "result" and isinstance(event.get("result"), dict):
            result = event["result"]
        elif kind == "step_update":
            update = event.get("step_update") or {}
            if update.get("step_type") == "agent_response" and update.get("text_delta"):
                deltas.append(str(update["text_delta"]))
    if isinstance(result, dict):
        status = str(result.get("status") or "").upper()
        response = result.get("response") or "".join(deltas)
        if status in ("SUCCESS", "") and isinstance(response, str) and response.strip():
            return response.strip()
        failure = result.get("error") or result.get("message") or response or (err or out)
        raise RuntimeError(_friendly_cli_error(GEMINI_CLI_PROVIDER, str(failure)))
    joined = "".join(deltas).strip()
    if joined:
        return joined
    if proc.returncode != 0:
        raise RuntimeError(_friendly_cli_error(GEMINI_CLI_PROVIDER, err or out or "exit code %s" % proc.returncode))
    if out:
        return out
    raise RuntimeError(_friendly_cli_error(GEMINI_CLI_PROVIDER, err or "The reply was empty."))


def _run_gemini_cli(gemini, model, prompt, timeout):
    folder = tempfile.mkdtemp(prefix="clicker_gemini_")
    cmd = _cmd_prefix(gemini) + ["-p", prompt, "-m", model or "auto", "--output-format", "json", "--skip-trust"]
    env = os.environ.copy()
    env["GEMINI_CLI_TRUST_WORKSPACE"] = "true"
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, cwd=folder, stdin=subprocess.DEVNULL, env=env,
                              creationflags=_no_window())
    except subprocess.TimeoutExpired:
        raise RuntimeError("Gemini took too long to answer. Try again or pick a faster model.")
    except Exception as exc:
        raise RuntimeError("Could not start Gemini CLI: %s" % exc)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode != 0 and not out:
        raise RuntimeError(_friendly_cli_error(GEMINI_CLI_PROVIDER, err or out or "exit code %s" % proc.returncode))
    try:
        data = json.loads(out)
    except ValueError:
        data = None
    if isinstance(data, dict):
        response = data.get("response") or data.get("text") or data.get("content")
        if isinstance(response, str) and response.strip():
            return response.strip()
        if isinstance(response, list):
            joined = "\n".join(str(p.get("text", "")) for p in response if isinstance(p, dict))
            if joined.strip():
                return joined.strip()
        error = data.get("error")
        if error:
            raise RuntimeError(_friendly_cli_error(GEMINI_CLI_PROVIDER, str(error)))
    if out:
        return out
    raise RuntimeError(_friendly_cli_error(GEMINI_CLI_PROVIDER, err or "The reply was empty."))


def chat_via_provider(provider, messages, model, cfg=None, timeout=120, on_text=None):
    """Answer a chat through the signed-in ChatGPT or Gemini CLI account."""
    provider = str(provider or "").strip().lower()
    prompt, images = _prompt_from_messages(messages)
    if provider == CHATGPT_PROVIDER:
        codex = find_codex()
        if not codex:
            raise RuntimeError("ChatGPT needs Codex CLI on this PC. Install Codex CLI, or pick another provider.")
        st = codex_status()
        if not st.get("signed_in"):
            raise RuntimeError("ChatGPT is not signed in. Open Settings > AI Accounts and press Sign in with ChatGPT.")
        model = str(model or "").strip() or default_model(CHATGPT_PROVIDER)
        temp_folder = tempfile.mkdtemp(prefix="clicker_codex_img_")
        try:
            paths = _save_images(images, temp_folder) if images else []
            text = _run_codex_exec(codex, model, prompt, paths, timeout)
        finally:
            shutil.rmtree(temp_folder, ignore_errors=True)
    elif provider == GEMINI_CLI_PROVIDER:
        st = gemini_status(cfg)
        if st.get("backend") == "antigravity":
            agy = find_antigravity()
            model = str(model or "").strip() or default_model(GEMINI_CLI_PROVIDER)
            text = _run_antigravity(agy, model, prompt, timeout)
        else:
            gemini = find_gemini_cli()
            if not st.get("signed_in"):
                if not (st.get("agy_installed") or gemini):
                    raise RuntimeError("Gemini account sign-in needs the official Antigravity CLI (agy) on this PC. Install it from antigravity.google/docs/cli, use a Gemini API key, or pick another provider.")
                raise RuntimeError("Gemini is not signed in with a Google account. Open Settings > AI Accounts and press Sign in with Google, or use a Gemini API key.")
            if not gemini:
                raise RuntimeError("Gemini CLI is not installed on this PC. Use a Gemini API key, or pick another provider.")
            model = str(model or "").strip() or DEFAULT_GEMINI_CLI_MODEL
            text = _run_gemini_cli(gemini, model, prompt, timeout)
    else:
        raise RuntimeError("That account provider is not supported for chat.")
    if on_text:
        try:
            on_text(text)
        except Exception:
            pass
    return {"role": "assistant", "content": text}


def account_summary(cfg=None):
    """Short status line for settings screens and the phone page."""
    cat = model_catalog(cfg)
    parts = []
    for acc in cat.get("accounts", []):
        if acc["provider"] == GEMINI_API_PROVIDER:
            continue
        parts.append("%s: %s" % (acc["name"].split(" (")[0], "signed in" if acc["connected"] else "not signed in"))
    if any(a["provider"] == GEMINI_API_PROVIDER and a["connected"] for a in cat.get("accounts", [])):
        parts.append("Gemini API key: saved")
    cur = cat.get("current", {})
    parts.append("Now using: %s (%s)" % (cur.get("label") or cur.get("provider") or "free", cur.get("model") or "default"))
    return " | ".join(parts)
