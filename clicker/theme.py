"""Color themes for the Jarvis-style HUD: orb, progress bar, cards, ask bar, panel and phone page."""

DEFAULT = "cyan"

PALETTES = {
    "cyan": {
        "label": "Cyan (classic Jarvis)",
        "core": "#22d3ee", "bright": "#a5f3fc", "ring": "#0e7490",
        "dark": "#04121f", "edge": "#0b2b3f", "panel": "#0b1f33", "gold": "#f5c15c",
    },
    "blue": {
        "label": "Blue",
        "core": "#60a5fa", "bright": "#bfdbfe", "ring": "#1d4ed8",
        "dark": "#050f24", "edge": "#12264a", "panel": "#0c1c3a", "gold": "#f5c15c",
    },
    "green": {
        "label": "Green (arc reactor)",
        "core": "#34d399", "bright": "#a7f3d0", "ring": "#047857",
        "dark": "#03150f", "edge": "#0b3326", "panel": "#0a261e", "gold": "#fde68a",
    },
    "purple": {
        "label": "Purple",
        "core": "#a78bfa", "bright": "#ddd6fe", "ring": "#6d28d9",
        "dark": "#0d0722", "edge": "#2a1a52", "panel": "#1a1036", "gold": "#f5c15c",
    },
    "pink": {
        "label": "Pink",
        "core": "#f472b6", "bright": "#fbcfe8", "ring": "#be185d",
        "dark": "#1a0714", "edge": "#4a1836", "panel": "#2a1022", "gold": "#fde68a",
    },
    "red": {
        "label": "Red",
        "core": "#f87171", "bright": "#fecaca", "ring": "#b91c1c",
        "dark": "#1a0707", "edge": "#4c1515", "panel": "#2a0f10", "gold": "#fde68a",
    },
    "orange": {
        "label": "Orange",
        "core": "#fb923c", "bright": "#fed7aa", "ring": "#c2410c",
        "dark": "#170b04", "edge": "#45200d", "panel": "#24140a", "gold": "#fde68a",
    },
    "gold": {
        "label": "Gold",
        "core": "#fbbf24", "bright": "#fef08a", "ring": "#b45309",
        "dark": "#141003", "edge": "#3f320c", "panel": "#221b08", "gold": "#fef08a",
    },
    "teal": {
        "label": "Teal",
        "core": "#2dd4bf", "bright": "#99f6e4", "ring": "#0f766e",
        "dark": "#031413", "edge": "#0d3431", "panel": "#0a2422", "gold": "#f5c15c",
    },
    "ice": {
        "label": "Ice white",
        "core": "#e2e8f0", "bright": "#ffffff", "ring": "#64748b",
        "dark": "#080c14", "edge": "#243044", "panel": "#111826", "gold": "#f5c15c",
    },
}

PALETTE_CHOICES = {key: info["label"] for key, info in PALETTES.items()}
PALETTE_LABELS = {info["label"]: key for key, info in PALETTES.items()}

_active = DEFAULT


def key_for(cfg):
    """Theme key for a config dict, falling back to cyan."""
    key = str((cfg or {}).get("accent") or DEFAULT).strip().lower()
    return key if key in PALETTES else DEFAULT


def set_accent(cfg_or_key):
    """Make a config dict or theme key the active theme. Return its palette."""
    global _active
    if isinstance(cfg_or_key, dict):
        _active = key_for(cfg_or_key)
    else:
        key = str(cfg_or_key or DEFAULT).strip().lower()
        _active = key if key in PALETTES else DEFAULT
    return PALETTES[_active]


def active_key():
    return _active


def palette(cfg=None):
    """Palette dict for a config, a theme key, or the active theme when nothing is given."""
    if isinstance(cfg, dict):
        return PALETTES[key_for(cfg)]
    if isinstance(cfg, str) and cfg.strip():
        key = cfg.strip().lower()
        if key in PALETTES:
            return PALETTES[key]
        return PALETTES[DEFAULT]
    return PALETTES[_active]
