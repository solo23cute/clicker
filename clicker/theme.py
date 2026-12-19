"""Color themes for the HUD: orb, progress bar, cards, ask bar, panel and phone page."""

import colorsys
import re

DEFAULT = "clicker"


def _pal(label, core, bright, ring, dark, edge, panel, gold="#f5c15c"):
    return {"label": label, "core": core, "bright": bright, "ring": ring,
            "dark": dark, "edge": edge, "panel": panel, "gold": gold}


PALETTES = {
    "clicker": _pal("Clicker signature (magenta glow)", "#ff5cf4", "#ffd1fb", "#a21caf",
                    "#16041a", "#45124f", "#270b33", "#ffe08a"),
    "cyan": _pal("Cyan (classic Jarvis)", "#22d3ee", "#a5f3fc", "#0e7490", "#04121f", "#0b2b3f", "#0b1f33"),
    "blue": _pal("Blue", "#60a5fa", "#bfdbfe", "#1d4ed8", "#050f24", "#12264a", "#0c1c3a"),
    "green": _pal("Green (arc reactor)", "#34d399", "#a7f3d0", "#047857", "#03150f", "#0b3326", "#0a261e", "#fde68a"),
    "purple": _pal("Purple", "#a78bfa", "#ddd6fe", "#6d28d9", "#0d0722", "#2a1a52", "#1a1036"),
    "pink": _pal("Pink", "#f472b6", "#fbcfe8", "#be185d", "#1a0714", "#4a1836", "#2a1022", "#fde68a"),
    "red": _pal("Red", "#f87171", "#fecaca", "#b91c1c", "#1a0707", "#4c1515", "#2a0f10", "#fde68a"),
    "orange": _pal("Orange", "#fb923c", "#fed7aa", "#c2410c", "#170b04", "#45200d", "#24140a", "#fde68a"),
    "gold": _pal("Gold", "#fbbf24", "#fef08a", "#b45309", "#141003", "#3f320c", "#221b08", "#fef08a"),
    "teal": _pal("Teal", "#2dd4bf", "#99f6e4", "#0f766e", "#031413", "#0d3431", "#0a2422"),
    "ice": _pal("Ice white", "#e2e8f0", "#ffffff", "#64748b", "#080c14", "#243044", "#111826"),
    "magenta": _pal("Magenta", "#e879f9", "#f5d0fe", "#a21caf", "#180520", "#4a1758", "#2a0d38", "#ffe08a"),
    "violet": _pal("Violet", "#8b5cf6", "#ede9fe", "#6d28d9", "#0c0620", "#2a1a52", "#1a1036"),
    "indigo": _pal("Indigo", "#6366f1", "#c7d2fe", "#4338ca", "#070b20", "#1c2452", "#11183a"),
    "sky": _pal("Sky", "#38bdf8", "#bae6fd", "#0369a1", "#04141f", "#0c3b55", "#082635"),
    "lime": _pal("Lime", "#a3e635", "#ecfccb", "#4d7c0f", "#0a1203", "#2b4010", "#17230a", "#fde68a"),
    "emerald": _pal("Emerald", "#10b981", "#a7f3d0", "#065f46", "#02140e", "#0a3a2a", "#06261c", "#fde68a"),
    "forest": _pal("Forest", "#4ade80", "#bbf7d0", "#166534", "#03140a", "#0e3b1f", "#082614"),
    "mint": _pal("Mint", "#5eead4", "#ccfbf1", "#0d9488", "#021513", "#0b3c35", "#072722"),
    "aqua": _pal("Aqua", "#06b6d4", "#cffafe", "#0e7490", "#03131c", "#0b3b4a", "#07232d"),
    "coral": _pal("Coral", "#ff7f6e", "#ffd6cf", "#c2412d", "#190806", "#4b1b14", "#2b100c", "#ffe08a"),
    "rose": _pal("Rose", "#fb7185", "#ffe4e6", "#be123c", "#1b060c", "#4c1224", "#2a0b15"),
    "crimson": _pal("Crimson", "#ef4444", "#fecaca", "#991b1b", "#170404", "#451010", "#260909"),
    "ember": _pal("Ember", "#f97316", "#fed7aa", "#9a3412", "#180a03", "#4a1e0a", "#261208", "#fde68a"),
    "amber": _pal("Amber", "#f59e0b", "#fde68a", "#92400e", "#150e02", "#402b09", "#211807", "#fef3c7"),
    "yellow": _pal("Yellow", "#facc15", "#fef9c3", "#a16207", "#141002", "#3d3108", "#1f1905"),
    "bronze": _pal("Bronze", "#d97706", "#fcd34d", "#78350f", "#140b03", "#3b220a", "#1d1206", "#fde68a"),
    "slate": _pal("Slate", "#94a3b8", "#e2e8f0", "#475569", "#080d14", "#1e293b", "#111827", "#f5c15c"),
    "silver": _pal("Silver", "#cbd5e1", "#f8fafc", "#64748b", "#0a0f17", "#273244", "#131b28"),
    "platinum": _pal("Platinum", "#a8b3c5", "#ffffff", "#566275", "#0b0e14", "#2a3342", "#151b26", "#ffe08a"),
    "rainbow": _pal("Rainbow (purple to pink)", "#c084fc", "#f0abfc", "#7c3aed", "#12061f", "#3d165c", "#200d35", "#fde68a"),
}

PALETTE_CHOICES = {key: info["label"] for key, info in PALETTES.items()}
PALETTE_LABELS = {info["label"]: key for key, info in PALETTES.items()}

_active = DEFAULT


def _hex_to_rgb(text):
    text = str(text or "").strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", text):
        text = "".join(ch * 2 for ch in text)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", text):
        return None
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def _mix(rgb, other, amount):
    return tuple(rgb[i] * (1.0 - amount) + other[i] * amount for i in range(3))


def custom_palette(hex_color):
    """Build a full dark palette from any user color like #ff8800."""
    rgb = _hex_to_rgb(hex_color)
    if rgb is None:
        return None
    try:
        h, l, s = colorsys.rgb_to_hls(*(v / 255.0 for v in rgb))
        bright = colorsys.hls_to_rgb(h, min(1.0, max(0.72, l + 0.38)), max(0.0, min(1.0, s * 0.65 + 0.2)))
        ring_light = max(0.20, l * 0.62)
        ring = colorsys.hls_to_rgb(h, ring_light, max(0.35, s))
        dark = _rgb_to_hex(_mix(rgb, (2, 8, 16), 0.92))
        edge = _rgb_to_hex(_mix(rgb, (2, 8, 16), 0.76))
        panel = _rgb_to_hex(_mix(rgb, (4, 12, 24), 0.86))
        core = _rgb_to_hex(rgb)
        bright_hex = _rgb_to_hex(tuple(v * 255.0 for v in bright))
        ring_hex = _rgb_to_hex(tuple(v * 255.0 for v in ring))
    except Exception:
        core = bright_hex = ring_hex = "#%02x%02x%02x" % rgb
        dark, edge, panel = "#0a0d14", "#1e2636", "#111827"
    return {"label": "Custom color " + core, "core": core, "bright": bright_hex, "ring": ring_hex,
            "dark": dark, "edge": edge, "panel": panel, "gold": "#ffe08a"}


def normalize_key(value):
    """Return a palette key or #rrggbb for a valid color, else ''."""
    text = str(value or "").strip().lower()
    if text in PALETTES:
        return text
    if text.startswith("#") and _hex_to_rgb(text) is not None:
        rgb = _hex_to_rgb(text)
        return "#%02x%02x%02x" % rgb
    return ""


def key_for(cfg):
    """Theme key (or #rrggbb custom color) for a config dict, falling back to Clicker signature."""
    raw = str((cfg or {}).get("accent") or DEFAULT).strip().lower()
    return normalize_key(raw) or DEFAULT


def set_accent(cfg_or_key):
    """Make a config dict or theme key the active theme. Return its palette."""
    global _active
    if isinstance(cfg_or_key, dict):
        _active = key_for(cfg_or_key)
    else:
        _active = normalize_key(cfg_or_key) or DEFAULT
    return palette(_active)


def active_key():
    return _active


def palette(cfg=None):
    """Palette dict for a config, a theme key or hex color, or the active theme."""
    key = ""
    if isinstance(cfg, dict):
        key = key_for(cfg)
    elif isinstance(cfg, str) and cfg.strip():
        key = normalize_key(cfg) or DEFAULT
    else:
        key = _active
    if key in PALETTES:
        return PALETTES[key]
    built = custom_palette(key)
    return built or PALETTES[DEFAULT]


def choices(cfg=None):
    """All theme choices plus the current custom hex color if one is set."""
    out = dict(PALETTE_CHOICES)
    key = key_for(cfg) if isinstance(cfg, dict) else (normalize_key(cfg) if isinstance(cfg, str) else "")
    if key.startswith("#"):
        out[key] = "Custom color " + key
    return out


def palette_label(cfg_or_key):
    key = key_for(cfg_or_key) if isinstance(cfg_or_key, dict) else (normalize_key(cfg_or_key) or DEFAULT)
    if key in PALETTE_CHOICES:
        return PALETTE_CHOICES[key]
    pal = custom_palette(key)
    return pal["label"] if pal else PALETTE_CHOICES[DEFAULT]
