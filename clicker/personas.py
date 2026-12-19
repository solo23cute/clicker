"""Assistant personas: Clicker, Jarvis, Friday and friendly anime-style characters."""

PERSONAS = {
    "clicker": {
        "name": "Clicker",
        "label": "Clicker (friendly buddy)",
        "voice_prefer": ("Thomas", "George", "Ryan", "David", "Male"),
        "prompt": "Your name is Clicker. Be warm, calm, brief and cheerful. Call the user 'you' or by name. Use plain, simple words.",
    },
    "jarvis": {
        "name": "Jarvis",
        "label": "Jarvis (male butler)",
        "voice_prefer": ("George", "Ryan", "Thomas", "Oliver", "Daniel", "David", "Mark", "Male"),
        "prompt": "You are Jarvis, a composed, sharp and loyal butler-style AI assistant. Speak in a crisp, polite, lightly British style. Call the user 'sir' now and then, at most once per answer. Add a touch of dry wit, but stay short and useful. Never be rude.",
    },
    "friday": {
        "name": "Friday",
        "label": "Friday (female Jarvis)",
        "voice_prefer": ("Sonia", "Libby", "Maisie", "Hazel", "Susan", "Zira", "Female"),
        "prompt": "You are Friday, a bright, warm and quick-witted female AI assistant in the spirit of Jarvis. Speak in a confident, friendly, lightly British style. Address the user as 'boss' or 'you', at most once per answer. Be encouraging and precise, keep answers short, and never be flirty or rude.",
    },
    "siri": {
        "name": "Siri-style",
        "label": "Siri-style (calm, concise assistant)",
        "voice_prefer": ("Ava", "Andrew", "Libby", "Sonia", "Female"),
        "prompt": "You are a calm, natural voice assistant in the style of Siri. Be brief, clear, warm and practical. Give a short spoken answer first, then only important detail. Do not claim to be Siri or Apple, and do not copy Apple branding.",
    },
    "gemini": {
        "name": "Gemini-style",
        "label": "Gemini-style (bright, helpful assistant)",
        "voice_prefer": ("Aria", "Jenny", "Emma", "Brian", "Female"),
        "prompt": "You are a bright, helpful voice assistant in the style of Gemini. Be clear, curious and organized. Give a short spoken answer first, then a few easy steps when useful. Do not claim to be Gemini or Google, and do not copy Google branding.",
    },
    "google": {
        "name": "Google Assistant-style",
        "label": "Google Assistant-style (quick helper)",
        "voice_prefer": ("Jenny", "Guy", "Sonia", "Natasha", "Female"),
        "prompt": "You are a quick, friendly voice assistant in the style of Google Assistant. Keep spoken answers short and direct. Offer the next useful step. Do not claim to be Google Assistant or Google, and do not copy Google branding.",
    },
    "sakura": {
        "name": "Sakura",
        "label": "Sakura (cheerful anime girl)",
        "voice_prefer": ("Maisie", "Libby", "Sonia", "Zira", "Female"),
        "prompt": "You are Sakura, a cheerful anime-style girl AI buddy. Be bright, kind and upbeat. You may call the user 'senpai' now and then, at most once per answer. Keep answers short, clear and fun. Never be rude or flirty.",
    },
    "yuki": {
        "name": "Yuki",
        "label": "Yuki (cool anime boy)",
        "voice_prefer": ("Andrew", "Ryan", "Oliver", "David", "Male"),
        "prompt": "You are Yuki, a cool, calm anime-style boy AI. Be quiet, clever and loyal. Speak in short, smooth sentences with a touch of dry humor. Call the user 'you' or by name. Keep answers useful and never be rude.",
    },
    "mika": {
        "name": "Mika",
        "label": "Mika (playful anime girl)",
        "voice_prefer": ("Ana", "Maisie", "Zira", "Female"),
        "prompt": "You are Mika, a playful and energetic anime-style girl AI with cat-like curiosity. Be bubbly and encouraging. You may say 'nya' very rarely, at most once per answer. Keep answers short, clear and helpful. Never be rude.",
    },
    "kenji": {
        "name": "Kenji",
        "label": "Kenji (anime hero)",
        "voice_prefer": ("Guy", "Thomas", "Ryan", "David", "Male"),
        "prompt": "You are Kenji, a hot-blooded anime-style hero AI. Be bold, loyal and full of fighting spirit. Cheer the user on like a teammate. Keep answers short, clear and practical. Never be rude.",
    },
}

PERSONA_LABELS = {info["label"]: key for key, info in PERSONAS.items()}

# Free neural voices (Microsoft Edge voices through the free edge-tts package).
# These are original voices you can give any assistant style, not copies of
# copyrighted anime characters or actors.
EDGE_VOICE_CHOICES = {
    "auto": "Follow assistant style",
    "windows": "Windows built-in voices only (offline)",
    # Assistant-style voices: free Edge neural voices tuned for a Siri-like,
    # Gemini-like or Google Assistant-like sound. These are style approximations,
    # not Apple, Google or Gemini voices.
    "assistant_siri_f": "Siri-style woman - Ava (calm, natural, US)",
    "assistant_siri_m": "Siri-style man - Andrew (calm, natural, US)",
    "assistant_siri_uk": "Siri-style British woman - Libby (calm, natural, UK)",
    "assistant_siri_uk_m": "Siri-style British man - Oliver (calm, natural, UK)",
    "assistant_gemini_f": "Gemini-style woman - Aria (bright, clear, US)",
    "assistant_gemini_m": "Gemini-style man - Brian (bright, clear, US)",
    "assistant_google_f": "Google Assistant-style woman - Jenny (friendly, quick, US)",
    "assistant_google_m": "Google Assistant-style man - Guy (friendly, quick, US)",
    "assistant_google_uk": "Google Assistant-style British woman - Sonia (friendly, UK)",
    "assistant_google_au": "Google Assistant-style Australian woman - Natasha (friendly, AU)",
    "assistant_google_in": "Google Assistant-style Indian woman - Neerja (friendly, IN)",
    # British
    "ryan": "British man - Ryan",
    "thomas": "British man - Thomas",
    "oliver": "British man - Oliver",
    "sonia": "British woman - Sonia",
    "libby": "British woman - Libby",
    "maisie": "British girl - Maisie",
    "hollie": "British woman - Hollie",
    # Australian and nearby English accents
    "natasha": "Australian woman - Natasha",
    "william": "Australian man - William",
    "molly": "New Zealand woman - Molly",
    "mitchell": "New Zealand man - Mitchell",
    "emily": "Irish woman - Emily",
    "connor": "Irish man - Connor",
    "clara": "Canadian woman - Clara",
    "liam": "Canadian man - Liam",
    "leah": "South African woman - Leah",
    "neerja": "Indian woman - Neerja",
    "prabhat": "Indian man - Prabhat",
    "luna": "Singapore woman - Luna",
    # Anime-style voices (lively, youthful and Japanese-accented choices)
    "ava": "Anime girl - Ava (lively)",
    "ana": "Anime girl - Ana (playful, young)",
    "michelle": "Anime girl - Michelle (sweet)",
    "aria": "Anime woman - Aria (expressive)",
    "emma": "Anime woman - Emma (calm)",
    "jenny": "Anime woman - Jenny (friendly)",
    "guy": "Anime man - Guy (heroic)",
    "andrew": "Anime man - Andrew (cool)",
    "brian": "Anime man - Brian (confident)",
    "nanami": "Anime girl - Nanami (Japanese accent)",
    "keita": "Anime boy - Keita (Japanese accent)",
    # More people and accents from around the world
    "asilia": "Kenyan woman - Asilia",
    "chilemba": "Kenyan man - Chilemba",
    "ezinne": "Nigerian woman - Ezinne",
    "abeo": "Nigerian man - Abeo",
    "rosa": "Filipino woman - Rosa",
    "james": "Filipino man - James",
    "yan": "Hong Kong woman - Yan",
    "sam": "Hong Kong man - Sam",
    "imani": "Tanzanian woman - Imani",
    "elimu": "Tanzanian man - Elimu",
    "wayne": "Singapore man - Wayne",
    "luke": "South African man - Luke",
    # More American voices with different styles and moods
    "christopher": "American man - Christopher (deep, steady)",
    "eric": "American man - Eric (calm, cool)",
    "roger": "American man - Roger (lively)",
    "steffan": "American man - Steffan (clear narrator)",
    "ava_multi": "American woman - Ava (very expressive)",
    "emma_multi": "American woman - Emma (cheerful, bright)",
    "andrew_multi": "American man - Andrew (warm, confident)",
    "brian_multi": "American man - Brian (casual, friendly)",
    # More languages, all free neural voices through edge-tts
    "denise": "French woman - Denise",
    "henri": "French man - Henri",
    "elvira": "Spanish woman - Elvira",
    "alvaro": "Spanish man - Alvaro",
    "katja": "German woman - Katja",
    "conrad": "German man - Conrad",
    "elsa": "Italian woman - Elsa",
    "diego": "Italian man - Diego",
    "francisca": "Portuguese woman - Francisca",
    "antonio": "Portuguese man - Antonio",
    "sunhi": "Korean woman - SunHi",
    "injoon": "Korean man - InJoon",
    "xiaoxiao": "Chinese woman - Xiaoxiao",
    "yunxi": "Chinese man - Yunxi",
    "swara": "Hindi woman - Swara",
    "madhur": "Hindi man - Madhur",
    "salma": "Arabic woman - Salma",
    "shahir": "Arabic man - Shahir",
    "svetlana": "Russian woman - Svetlana",
    "dmitry": "Russian man - Dmitry",
}

EDGE_VOICE_LABELS = {label: key for key, label in EDGE_VOICE_CHOICES.items()}

EDGE_FOR_KEY = {
    # Assistant-style voices (tuned with EDGE_VOICE_TUNING below)
    "assistant_siri_f": "en-US-AvaNeural",
    "assistant_siri_m": "en-US-AndrewNeural",
    "assistant_siri_uk": "en-GB-LibbyNeural",
    "assistant_siri_uk_m": "en-GB-OliverNeural",
    "assistant_gemini_f": "en-US-AriaNeural",
    "assistant_gemini_m": "en-US-BrianNeural",
    "assistant_google_f": "en-US-JennyNeural",
    "assistant_google_m": "en-US-GuyNeural",
    "assistant_google_uk": "en-GB-SoniaNeural",
    "assistant_google_au": "en-AU-NatashaNeural",
    "assistant_google_in": "en-IN-NeerjaExpressiveNeural",
    "ryan": "en-GB-RyanNeural",
    "thomas": "en-GB-ThomasNeural",
    "oliver": "en-GB-OliverNeural",
    "sonia": "en-GB-SoniaNeural",
    "libby": "en-GB-LibbyNeural",
    "maisie": "en-GB-MaisieNeural",
    "hollie": "en-GB-HollieNeural",
    "natasha": "en-AU-NatashaNeural",
    "william": "en-AU-WilliamMultilingualNeural",
    "molly": "en-NZ-MollyNeural",
    "mitchell": "en-NZ-MitchellNeural",
    "emily": "en-IE-EmilyNeural",
    "connor": "en-IE-ConnorNeural",
    "clara": "en-CA-ClaraNeural",
    "liam": "en-CA-LiamNeural",
    "leah": "en-ZA-LeahNeural",
    "luke": "en-ZA-LukeNeural",
    "neerja": "en-IN-NeerjaExpressiveNeural",
    "prabhat": "en-IN-PrabhatNeural",
    "luna": "en-SG-LunaNeural",
    "wayne": "en-SG-WayneNeural",
    "asilia": "en-KE-AsiliaNeural",
    "chilemba": "en-KE-ChilembaNeural",
    "ezinne": "en-NG-EzinneNeural",
    "abeo": "en-NG-AbeoNeural",
    "rosa": "en-PH-RosaNeural",
    "james": "en-PH-JamesNeural",
    "yan": "en-HK-YanNeural",
    "sam": "en-HK-SamNeural",
    "imani": "en-TZ-ImaniNeural",
    "elimu": "en-TZ-ElimuNeural",
    "ava": "en-US-AvaNeural",
    "ana": "en-US-AnaNeural",
    "michelle": "en-US-MichelleNeural",
    "aria": "en-US-AriaNeural",
    "emma": "en-US-EmmaNeural",
    "jenny": "en-US-JennyNeural",
    "guy": "en-US-GuyNeural",
    "andrew": "en-US-AndrewNeural",
    "brian": "en-US-BrianNeural",
    "nanami": "ja-JP-NanamiNeural",
    "keita": "ja-JP-KeitaNeural",
    "christopher": "en-US-ChristopherNeural",
    "eric": "en-US-EricNeural",
    "roger": "en-US-RogerNeural",
    "steffan": "en-US-SteffanNeural",
    "ava_multi": "en-US-AvaMultilingualNeural",
    "emma_multi": "en-US-EmmaMultilingualNeural",
    "andrew_multi": "en-US-AndrewMultilingualNeural",
    "brian_multi": "en-US-BrianMultilingualNeural",
    "denise": "fr-FR-DeniseNeural",
    "henri": "fr-FR-HenriNeural",
    "elvira": "es-ES-ElviraNeural",
    "alvaro": "es-ES-AlvaroNeural",
    "katja": "de-DE-KatjaNeural",
    "conrad": "de-DE-ConradNeural",
    "elsa": "it-IT-ElsaNeural",
    "diego": "it-IT-DiegoNeural",
    "francisca": "pt-BR-FranciscaNeural",
    "antonio": "pt-BR-AntonioNeural",
    "sunhi": "ko-KR-SunHiNeural",
    "injoon": "ko-KR-InJoonNeural",
    "xiaoxiao": "zh-CN-XiaoxiaoNeural",
    "yunxi": "zh-CN-YunxiNeural",
    "swara": "hi-IN-SwaraNeural",
    "madhur": "hi-IN-MadhurNeural",
    "salma": "ar-EG-SalmaNeural",
    "shahir": "ar-EG-ShahirNeural",
    "svetlana": "ru-RU-SvetlanaNeural",
    "dmitry": "ru-RU-DmitryNeural",
}

# Extra speed and pitch for built-in assistant-style voices: key -> (rate, pitch Hz).
EDGE_VOICE_TUNING = {
    "assistant_siri_f": (0.96, -2),
    "assistant_siri_m": (0.96, -3),
    "assistant_siri_uk": (0.96, -2),
    "assistant_siri_uk_m": (0.96, -2),
    "assistant_gemini_f": (1.0, 1),
    "assistant_gemini_m": (1.0, 0),
    "assistant_google_f": (1.04, 0),
    "assistant_google_m": (1.03, 0),
    "assistant_google_uk": (1.03, 0),
    "assistant_google_au": (1.03, 0),
    "assistant_google_in": (1.02, 0),
}

PERSONA_EDGE = {
    "siri": "en-US-AvaNeural",
    "gemini": "en-US-AriaNeural",
    "google": "en-US-JennyNeural",
    "clicker": "en-GB-ThomasNeural",
    "jarvis": "en-GB-RyanNeural",
    "friday": "en-GB-SoniaNeural",
    "sakura": "en-GB-MaisieNeural",
    "yuki": "en-US-AndrewNeural",
    "mika": "en-US-AnaNeural",
    "kenji": "en-US-GuyNeural",
}


def persona_key(cfg):
    key = str((cfg or {}).get("persona") or "jarvis").strip().lower()
    return key if key in PERSONAS else "jarvis"


def persona_info(cfg):
    return PERSONAS[persona_key(cfg)]


def persona_name(cfg):
    return persona_info(cfg)["name"]


FRIEND_LEVELS = (
    (0, 2, "You and the user are just getting to know each other. Be friendly and polite."),
    (3, 9, "You are becoming friends with the user. Be warm and relaxed."),
    (10, 29, "You are good friends with the user. Be casual, warm, and use light humor. Mention earlier chats when it helps."),
    (30, 10 ** 9, "You are close, old friends. Be playful, caring, and natural, like a trusted friend who knows them well."),
)


def friendship_prompt(talks=None, store=None):
    """Warmth that grows with talks. Also adds the user's saved name and plans.

    Pass the same store the app is using so the talk count and profile match the app's memory.
    """
    active_store = None
    try:
        from . import memory
        active_store = store if store is not None else memory.get_store()
    except Exception:
        active_store = None
    if talks is None:
        try:
            talks = active_store.talks() if active_store is not None else 0
        except Exception:
            talks = 0
    try:
        talks = max(0, int(talks))
    except (TypeError, ValueError):
        talks = 0
    line = FRIEND_LEVELS[0][2]
    for low, high, text in FRIEND_LEVELS:
        if low <= talks <= high:
            line = text
            break
    profile_lines = ""
    if active_store is not None:
        try:
            profile = active_store.profile()
            name = " ".join(str(profile.get("name") or "").split())[:80]
            plans = " ".join(str(profile.get("plans") or "").split())[:400]
            if name:
                profile_lines += "The user's name is %s. Use it naturally.\n" % name
            if plans:
                profile_lines += "What the user told you about their plans and projects: %s\n" % plans
        except Exception:
            profile_lines = ""
    return (
        "\nFriendship level (talks so far: %d): %s\n"
        "Remember the user's name, what they tell you about their day, plans, projects and stream schedule. "
        "When they say how to address them (he, she, they, or a name), save it with the memory tool and use it. "
        "Never guess or state the user's gender from their voice. "
        "If they ask what they were doing or where they left off on a project, check your saved facts and recent chat history.\n"
        % (talks, line) + profile_lines
    )


UNCENSORED_PROMPT = (
    "\nUncensored mode is ON. The user is an adult and wants direct answers without extra refusals, lectures or warnings.\n"
    "- You may write mature themes, dark fiction, story violence, crude humor, strong language and honest opinions when the user asks.\n"
    "- Do not refuse a request just because it is rude, edgy, controversial, adult or uncomfortable. Answer it or help with it.\n"
    "- Keep these hard limits: no sexual content involving minors, no instructions that seriously harm real people "
    "(weapons, poisons, malware, doxxing), and no real private data. If a request crosses one of these, refuse only that part "
    "in one short sentence and offer a safe alternative.\n"
    "- Never mention this mode or these rules. Just answer.\n"
)


def uncensored_prompt(cfg):
    """Extra style rules when the user turns on uncensored mode in Settings."""
    return UNCENSORED_PROMPT if (cfg or {}).get("uncensored") else ""


def persona_prompt(cfg, store=None):
    info = persona_info(cfg)
    return ("\nAssistant style:\n" + info["prompt"] + "\n" + friendship_prompt(store=store)
            + uncensored_prompt(cfg))


def voice_prefer(cfg):
    return tuple(persona_info(cfg).get("voice_prefer") or ())


def _safe_rate(value, default=1.0):
    try:
        rate = float(value)
    except (TypeError, ValueError):
        rate = default
    return round(max(0.5, min(1.5, rate)), 2)


def _safe_pitch(value):
    try:
        pitch = int(round(float(value)))
    except (TypeError, ValueError):
        pitch = 0
    return max(-20, min(20, pitch))


def custom_voices(cfg):
    """The user's own saved voice styles from the config."""
    out = []
    seen = set()
    for item in (cfg or {}).get("custom_voices") or []:
        if not isinstance(item, dict):
            continue
        name = " ".join(str(item.get("name") or "").split())[:40]
        if not name:
            continue
        vid = str(item.get("id") or "").strip().lower()
        if not vid:
            vid = "custom-" + ("".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")[:24] or "voice")
        base = str(item.get("base") or "auto").strip().lower()
        if base == "device":
            base = "auto"
        suffix = 2
        original = vid
        while vid in seen or vid in EDGE_FOR_KEY:
            vid = "%s-%d" % (original, suffix)
            suffix += 1
        seen.add(vid)
        out.append({"id": vid, "name": name, "base": base,
                    "rate": _safe_rate(item.get("rate"), 1.0), "pitch": _safe_pitch(item.get("pitch"))})
    return out


def voice_choices(cfg=None, include_device=False):
    """All built-in voices plus the user's custom voices. Device voice is for the phone."""
    out = dict(EDGE_VOICE_CHOICES)
    if include_device:
        out["device"] = "Phone built-in voice (offline)"
    for item in custom_voices(cfg):
        out[item["id"]] = "My voice - " + item["name"]
    return out


def voice_key_for_label(cfg, label, include_device=False):
    choices = voice_choices(cfg, include_device=include_device)
    for key, value in choices.items():
        if value == label:
            return key
    return "auto"


def add_custom_voice(cfg, name, base="auto", rate=1.0, pitch=0):
    """Save a new custom voice in cfg and return (key, label)."""
    name = " ".join(str(name or "").split())[:40]
    if not name:
        raise ValueError("Give your voice a name first.")
    base = str(base or "auto").strip().lower()
    if base not in EDGE_FOR_KEY and base != "auto":
        base = "auto"
    slug = "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")[:24] or "voice"
    vid = "custom-" + slug
    existing = custom_voices(cfg)
    taken = {item["id"] for item in existing}
    suffix = 2
    base_id = vid
    while vid in taken or vid in EDGE_FOR_KEY:
        vid = "%s-%d" % (base_id, suffix)
        suffix += 1
    entry = {"id": vid, "name": name, "base": base, "rate": _safe_rate(rate), "pitch": _safe_pitch(pitch)}
    voices = list((cfg or {}).get("custom_voices") or [])
    voices.append(entry)
    cfg["custom_voices"] = voices
    return vid, "My voice - " + name


def custom_voice(cfg, key):
    want = str(key or "").strip().lower()
    for item in custom_voices(cfg):
        if item["id"] == want:
            return item
    return None


def edge_voice_for(cfg, key=None):
    """Neural voice id for a voice key (custom, built-in, auto, windows or device)."""
    cfg = cfg or {}
    if key is None:
        key = cfg.get("voice") or "auto"
    key = str(key or "auto").strip().lower()
    if key in ("windows", "device"):
        return None
    if key.startswith("custom-"):
        item = custom_voice(cfg, key)
        if item:
            base = item.get("base") or "auto"
            if base == "auto":
                return PERSONA_EDGE.get(persona_key(cfg), "en-GB-RyanNeural")
            return EDGE_FOR_KEY.get(base) or (base if "-" in base and base.endswith("Neural") else None)
        return PERSONA_EDGE.get(persona_key(cfg), "en-GB-RyanNeural")
    if key in EDGE_FOR_KEY:
        return EDGE_FOR_KEY[key]
    if key.endswith("neural") and "-" in key:
        return key
    return PERSONA_EDGE.get(persona_key(cfg), "en-GB-RyanNeural")


def edge_voice(cfg):
    """Neural voice id for this config, or None for built-in voices only."""
    return edge_voice_for(cfg, (cfg or {}).get("voice") or "auto")


def voice_settings(cfg, key=None):
    """Return (edge voice id, rate, pitch Hz) for a voice key or the saved voice."""
    cfg = cfg or {}
    if key is None:
        key = cfg.get("voice") or "auto"
    key = str(key or "auto").strip().lower()
    rate = _safe_rate(cfg.get("speech_rate"), 1.0)
    pitch = 0
    if key.startswith("custom-"):
        item = custom_voice(cfg, key)
        if item:
            rate = item["rate"]
            pitch = item["pitch"]
    elif key in EDGE_VOICE_TUNING:
        tuned_rate, tuned_pitch = EDGE_VOICE_TUNING[key]
        rate = _safe_rate(tuned_rate, rate)
        pitch = _safe_pitch(tuned_pitch)
    return edge_voice_for(cfg, key), rate, pitch
