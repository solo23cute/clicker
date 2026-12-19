"""Unlimited offline art for games: backgrounds, tiles, pixel sprites, coins and icons.

Everything here is drawn by code with Pillow, so it works with no internet,
no account and no limit. `create_image` still uses the free AI image service
for rich pictures; the STYLES below make those pictures match a chosen art style.
"""

import hashlib
import math
import os
import random
import re

STYLES = {
    "auto": "",
    "anime": "anime style illustration, cel shaded, big expressive eyes, vibrant colors, clean line art, studio quality",
    "pixel_art": "pixel art, 16-bit retro game sprite, crisp pixels, limited palette, clean silhouette",
    "cartoon": "bright cartoon game art, bold outlines, playful, glossy colors, cheerful",
    "3d_render": "3D render, stylized game asset, soft studio lighting, high detail, octane render",
    "watercolor": "soft watercolor painting, paper texture, gentle blends, dreamy",
    "oil_painting": "classic oil painting, rich brush strokes, dramatic light, textured",
    "cyberpunk": "cyberpunk neon, glowing lights, futuristic city, high contrast, rain reflections",
    "fantasy": "epic fantasy digital painting, magical glow, rich detail, cinematic",
    "sketch": "hand drawn pencil sketch, line shading, white paper",
    "logo": "clean vector logo, simple bold shapes, flat colors, centered, plain background",
    "voxel": "isometric voxel art, blocky 3D game style, bright colors, soft shadows",
    "sticker": "die-cut sticker style, thick white outline, bold flat colors, simple",
    "minimal": "minimal flat vector art, few colors, clean geometry, generous space",
}

STYLE_ALIASES = {
    "pixel": "pixel_art",
    "3d": "3d_render",
    "3drender": "3d_render",
    "watercolour": "watercolor",
    "water_colour": "watercolor",
    "oil": "oil_painting",
}

THEMES = {
    "neon": ["#0b1020", "#1b1040", "#22d3ee", "#f472b6", "#fef08a"],
    "space": ["#030616", "#0b1b3a", "#38bdf8", "#a78bfa", "#fde68a"],
    "forest": ["#04150c", "#0b2b1a", "#34d399", "#a3e635", "#fde68a"],
    "ocean": ["#021a26", "#063b52", "#22d3ee", "#67e8f9", "#fef3c7"],
    "desert": ["#1a0f05", "#4a2c0f", "#fb923c", "#fcd34d", "#fde68a"],
    "candy": ["#2a0a2a", "#5b1b5b", "#f472b6", "#a78bfa", "#fef08a"],
    "lava": ["#170505", "#3b0d0d", "#f87171", "#fb923c", "#fde68a"],
    "ice": ["#06121f", "#0e2a44", "#7dd3fc", "#e0f2fe", "#ffffff"],
    "gold": ["#141003", "#3f2a06", "#fbbf24", "#fde68a", "#fff7cc"],
    "robot": ["#0a0f14", "#1e293b", "#94a3b8", "#22d3ee", "#f8fafc"],
}

THEME_WORDS = {
    "neon": ("neon", "synth", "cyber", "arcade", "retro", "racer", "city"),
    "space": ("space", "star", "galaxy", "moon", "alien", "rocket", "cosmic", "astronaut"),
    "forest": ("forest", "jungle", "tree", "leaf", "nature", "moss", "plant", "green"),
    "ocean": ("ocean", "sea", "water", "island", "beach", "fish", "ship", "ice"),
    "desert": ("desert", "sand", "dune", "canyon", "cowboy", "sun"),
    "candy": ("candy", "sweet", "cute", "pastel", "pink", "kawaii", "dream"),
    "lava": ("lava", "fire", "dragon", "volcano", "hell", "flame", "red"),
    "ice": ("ice", "snow", "winter", "frost", "frozen", "white"),
    "gold": ("gold", "king", "treasure", "royal", "coin", "temple", "sun"),
    "robot": ("robot", "tech", "machine", "steel", "mech", "future", "lab"),
}


def normalize_style(style, default="auto"):
    """Return a known style key; unknown styles fall back to default."""
    key = str(style or default).strip().lower().replace("-", "_").replace(" ", "_")
    key = STYLE_ALIASES.get(key, key)
    return key if key in STYLES else default


def style_prompt(style):
    """English words to add to an image prompt so it matches a selected style."""
    return STYLES[normalize_style(style, "auto")]


def style_names():
    """Known style keys, for tool schema lists and menus."""
    return list(STYLES)


def _clamp_int(value, default, low, high):
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def _rgb(color, fallback=(34, 211, 238)):
    text = str(color or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        return fallback
    try:
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return fallback


def theme_palette(theme="", accent="", seed=0):
    """Five colors for a theme name or words: dark, mid, main, second, light."""
    text = str(theme or "").lower()
    key = None
    for name, words in THEME_WORDS.items():
        pattern = r"\b(?:%s)\b" % "|".join(re.escape(word) for word in (name,) + words)
        if re.search(pattern, text):
            key = name
            break
    if key is None:
        keys = list(THEMES)
        if text:
            key = keys[sum(ord(ch) for ch in text) % len(keys)]
        else:
            key = keys[seed % len(keys)]
    colors = list(THEMES[key])
    accent = str(accent or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?", accent):
        colors[2] = accent
    return colors


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _gradient(size, top, bottom):
    from PIL import Image, ImageDraw

    width, height = size
    img = Image.new("RGB", (1, max(2, height)))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        draw.point((0, y), fill=_mix(top, bottom, y / max(1, height - 1)))
    return img.resize((width, height))


def _draw_background(size, colors, style, seed):
    from PIL import Image, ImageDraw, ImageFilter

    width, height = size
    rnd = random.Random(seed)
    dark, mid, main, second, light = [_rgb(c) for c in colors]
    img = _gradient((width, height), _mix(dark, mid, 0.25), _mix(mid, main, 0.35)).convert("RGBA")
    draw = ImageDraw.Draw(img)

    # Stars or sparkles in the sky.
    retro = style in ("pixel_art", "cyberpunk", "auto")
    star_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(star_layer)
    count = 120 if retro else 60
    for _ in range(count):
        x = rnd.randint(0, width - 1)
        y = rnd.randint(0, int(height * 0.62))
        r = rnd.choice((1, 1, 2, 2, 3))
        sdraw.ellipse((x - r, y - r, x + r, y + r), fill=light + (rnd.randint(120, 240),))
    if style == "pixel_art":
        star_layer = star_layer.resize((max(1, width // 4), max(1, height // 4)), Image.NEAREST)
        star_layer = star_layer.resize((width, height), Image.NEAREST)
        img = img.resize((max(1, width // 4), max(1, height // 4)), Image.NEAREST).resize((width, height), Image.NEAREST)
        draw = ImageDraw.Draw(img)
    img.alpha_composite(star_layer)

    # Sun or moon with soft glow.
    cx = rnd.randint(int(width * 0.22), int(width * 0.78))
    cy = int(height * rnd.uniform(0.24, 0.4))
    radius = int(min(width, height) * rnd.uniform(0.07, 0.12))
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((cx - radius * 2, cy - radius * 2, cx + radius * 2, cy + radius * 2), fill=second + (110,))
    glow = glow.filter(ImageFilter.GaussianBlur(radius))
    img.alpha_composite(glow)
    draw = ImageDraw.Draw(img)
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=light)

    # Layered hills or dunes at the bottom.
    layers = 3
    for layer in range(layers):
        base_y = int(height * (0.62 + layer * 0.12))
        amp = int(height * (0.09 - layer * 0.02))
        wave = rnd.uniform(0.004, 0.01)
        phase = rnd.uniform(0, 6.28)
        col = _mix(mid, dark, 0.25 + layer * 0.28)
        points = [(0, height)]
        steps = 36
        for i in range(steps + 1):
            x = int(width * i / steps)
            y = int(base_y + math.sin(i * wave * width + phase) * amp + math.sin(i * 0.9 + phase) * amp * 0.35)
            points.append((x, y))
        points.append((width, height))
        draw.polygon(points, fill=col)

    # Glowing grid lines near the ground for neon and retro looks.
    if retro and rnd.random() < 0.75:
        horizon = int(height * 0.66)
        for i in range(1, 7):
            y = horizon + int((height - horizon) * (i / 7.0) ** 1.6)
            draw.line((0, y, width, y), fill=second + (120,), width=1)
        for i in range(-6, 7):
            x_top = width // 2 + i * 40
            x_bottom = width // 2 + i * 160
            draw.line((x_top, horizon, x_bottom, height), fill=main + (90,), width=1)
    return img.convert("RGB")


def _draw_tile(size, colors, seed):
    from PIL import Image, ImageDraw

    grid = 16
    rnd = random.Random(seed)
    dark, mid, main, second, light = [_rgb(c) for c in colors]
    img = Image.new("RGBA", (grid, grid), mid + (255,))
    draw = ImageDraw.Draw(img)
    palette = [dark, mid, main, second, light]
    for _ in range(26):
        x, y = rnd.randint(0, grid - 1), rnd.randint(0, grid - 1)
        w, h = rnd.choice((1, 1, 2, 2, 3)), rnd.choice((1, 1, 2, 2, 3))
        col = rnd.choice(palette[1:]) + (255,)
        for ox in (-grid, 0, grid):
            for oy in (-grid, 0, grid):
                draw.rectangle((x + ox, y + oy, x + ox + w - 1, y + oy + h - 1), fill=col)
    return img.resize((size, size), Image.NEAREST)


def _draw_sprite(size, colors, seed, kind="creature"):
    from PIL import Image, ImageDraw

    grid = 16
    rnd = random.Random(seed)
    dark, mid, main, second, light = [_rgb(c) for c in colors]
    img = Image.new("RGBA", (grid, grid), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if kind == "creature":
        body = rnd.choice([main, second])
        rnd2 = random.Random(seed + 17)
        top, bottom = rnd2.randint(2, 5), rnd2.randint(10, 13)
        left, right = rnd2.randint(3, 5), rnd2.randint(10, 12)
        for y in range(top, bottom + 1):
            span = int((right - left) * (0.55 + 0.45 * math.sin((y - top + 1) / (bottom - top + 2) * math.pi)))
            cx = grid // 2
            for x in range(max(1, cx - span), min(grid - 1, cx + span) + 1):
                if rnd.random() < 0.9:
                    draw.rectangle((x, y, x, y), fill=_mix(body, light, rnd.uniform(0, 0.18)) + (255,))
        # symmetric bumps (ears, horns or claws)
        for _ in range(rnd.randint(2, 5)):
            y = rnd.randint(top, bottom)
            x = rnd.randint(left, grid // 2)
            col = _mix(body, dark, 0.25) + (255,)
            draw.rectangle((x, y, x, y), fill=col)
            draw.rectangle((grid - 1 - x, y, grid - 1 - x, y), fill=col)
        # eyes
        eye_y = top + 2
        eye_col = light + (255,)
        draw.rectangle((grid // 2 - 3, eye_y, grid // 2 - 2, eye_y + 1), fill=eye_col)
        draw.rectangle((grid // 2 + 2, eye_y, grid // 2 + 3, eye_y + 1), fill=eye_col)
        draw.rectangle((grid // 2 - 3, eye_y, grid // 2 - 3, eye_y + 1), fill=dark + (255,))
        draw.rectangle((grid // 2 + 3, eye_y, grid // 2 + 3, eye_y + 1), fill=dark + (255,))
        # feet
        foot_y = bottom + 1
        for fx in (grid // 2 - 4, grid // 2 + 2):
            draw.rectangle((fx, foot_y, fx + 1, min(grid - 1, foot_y + 1)), fill=_mix(body, dark, 0.35) + (255,))
    else:
        # Simple item sprite: coin, gem or star.
        cx, cy = grid // 2, grid // 2
        col = main if kind == "coin" else second
        for y in range(grid):
            for x in range(grid):
                dx, dy = x - cx, y - cy
                dist = abs(dx) + abs(dy)
                if kind == "gem":
                    inside = abs(dx) <= (grid // 2 - 3) - abs(dy) * 0.6
                elif kind == "star":
                    inside = abs(dx) + abs(dy) <= 7 and (abs(dx) <= 2 or abs(dy) <= 2)
                else:
                    inside = dist <= 6
                if inside:
                    shade = _mix(col, light if dx + dy < 0 else dark, 0.35 if dx + dy > 0 else 0.05)
                    draw.rectangle((x, y, x, y), fill=shade + (255,))
        draw.rectangle((cx - 1, cy - 1, cx, cy), fill=light + (255,))
    return img.resize((size, size), Image.NEAREST)


def _draw_coin(size, colors):
    from PIL import Image, ImageDraw

    s = size * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    dark, main, light = _rgb(colors[0]), _rgb(colors[2]), _rgb(colors[4])
    gold, bright = _rgb("#fbbf24"), _rgb("#fef08a")
    pad = s // 10
    draw.ellipse((pad, pad, s - pad, s - pad), fill=_mix(gold, dark, 0.25) + (255,))
    draw.ellipse((pad + s // 24, pad + s // 24, s - pad - s // 24, s - pad - s // 24), fill=gold + (255,))
    draw.ellipse((pad + s // 8, pad + s // 8, s - pad - s // 8, s - pad - s // 8), fill=bright + (255,))
    cx = cy = s // 2
    r = s // 5
    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        rad = r if i % 2 == 0 else r * 0.45
        points.append((cx + math.cos(angle) * rad, cy + math.sin(angle) * rad))
    draw.polygon(points, fill=main + (255,))
    return img.resize((size, size), Image.LANCZOS)


def _draw_icon(size, colors):
    from PIL import Image, ImageDraw, ImageFilter

    s = size * 2
    dark, mid, main, second, light = [_rgb(c) for c in colors]
    img = Image.new("RGBA", (s, s), dark + (255,))
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx = cy = s // 2
    gdraw.ellipse((cx - s * 0.36, cy - s * 0.36, cx + s * 0.36, cy + s * 0.36), fill=main + (190,))
    glow = glow.filter(ImageFilter.GaussianBlur(s // 14))
    img.alpha_composite(glow)
    draw = ImageDraw.Draw(img)
    for frac, col, width in ((0.36, light, 3), (0.31, main, 0), (0.25, second, 0), (0.17, light, 0)):
        r = s * frac
        if width:
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col + (255,), width=width)
        else:
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (255,))
    draw.ellipse((cx - s * 0.07, cy - s * 0.07, cx + s * 0.07, cy + s * 0.07), fill=(255, 255, 255, 255))
    return img.resize((size, size), Image.LANCZOS)


def make_game_art(folder, theme="", style="pixel_art", accent="", sprites=4, width=1280, height=720, seed=None):
    """Draw ready-to-use game art into a folder. No internet, no limit. Return a report."""
    folder = str(folder or "").strip()
    if not folder:
        raise ValueError("Give a folder for the game art.")
    folder = os.path.abspath(folder)
    os.makedirs(folder, exist_ok=True)
    width = _clamp_int(width, 1280, 320, 1920)
    height = _clamp_int(height, 720, 240, 1080)
    sprites = _clamp_int(sprites, 4, 1, 12)
    style_key = normalize_style(style, "pixel_art")
    if seed is None:
        text = "%s|%s|%s|%s" % (theme, style_key, accent, random.random())
        seed = int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16)
    seed = int(seed)
    colors = theme_palette(theme, accent, seed)

    made = []
    bg = _draw_background((width, height), colors, style_key, seed)
    bg_path = os.path.join(folder, "background.png")
    bg.save(bg_path, "PNG")
    made.append("background.png (%dx%d)" % (width, height))

    tile = _draw_tile(64, colors, seed + 3)
    tile.save(os.path.join(folder, "tile.png"), "PNG")
    made.append("tile.png (64x64 seamless pattern)")

    for index in range(sprites):
        sprite = _draw_sprite(128, colors, seed + 11 + index * 7, kind="creature")
        name = "sprite_%d.png" % (index + 1)
        sprite.save(os.path.join(folder, name), "PNG")
        made.append(name + " (128x128 transparent)")

    for kind in ("coin", "gem", "star"):
        item = _draw_sprite(64, colors, seed + 41, kind=kind)
        name = "item_%s.png" % kind
        item.save(os.path.join(folder, name), "PNG")
        made.append(name + " (64x64 transparent)")

    _draw_coin(128, colors).save(os.path.join(folder, "coin.png"), "PNG")
    made.append("coin.png (128x128)")
    _draw_icon(512, colors).save(os.path.join(folder, "icon.png"), "PNG")
    made.append("icon.png (512x512)")

    return ("Made %d unlimited offline art files in %s using theme colors %s and style %s (background look; sprites and items are pixel art):\n- %s\n"
            "Use them in the game: background.png for the backdrop, tile.png repeated for ground or walls, "
            "sprite_*.png for characters and enemies, item_*.png for pickups, coin.png for points and icon.png for the app or page icon. "
            "Make more any time with make_game_art; there is no daily limit." % (
                len(made), folder, ", ".join(colors), style_key, "\n- ".join(made)))


def edit_image(path, out_path=None, action="resize", width=None, height=None, x=0, y=0,
               crop_w=None, crop_h=None, angle=0, radius=24, text="", blur_radius=6):
    """Edit an existing image with simple Pillow operations and save it."""
    from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

    path = str(path or "").strip().strip('"')
    if not path or not os.path.isfile(path):
        raise ValueError("Image file not found: %s" % path)
    img = Image.open(path)
    img.load()
    act = str(action or "resize").strip().lower().replace("-", "_")
    orig = img.size
    if act == "resize":
        w = int(width) if width else None
        h = int(height) if height else None
        if not w and not h:
            raise ValueError("Give width or height to resize.")
        if w and h:
            img = img.resize((max(1, min(4096, w)), max(1, min(4096, h))), Image.LANCZOS)
        elif w:
            w = max(1, min(4096, w))
            img = img.resize((w, max(1, int(orig[1] * w / orig[0]))), Image.LANCZOS)
        else:
            h = max(1, min(4096, h))
            img = img.resize((max(1, int(orig[0] * h / orig[1])), h), Image.LANCZOS)
    elif act == "square":
        side = min(orig)
        left = (orig[0] - side) // 2
        top = (orig[1] - side) // 2
        img = img.crop((left, top, left + side, top + side))
        target = max(64, min(2048, int(width or 1024)))
        img = img.resize((target, target), Image.LANCZOS)
    elif act == "crop":
        cw = int(crop_w or width or orig[0] // 2)
        ch = int(crop_h or height or orig[1] // 2)
        left = max(0, int(x))
        top = max(0, int(y))
        img = img.crop((left, top, min(orig[0], left + max(1, cw)), min(orig[1], top + max(1, ch))))
    elif act == "rotate":
        img = img.rotate(float(angle or 90), expand=True)
    elif act == "blur":
        img = img.filter(ImageFilter.GaussianBlur(radius=max(1.0, float(blur_radius or 6))))
    elif act == "sharpen":
        img = img.filter(ImageFilter.SHARPEN)
    elif act in ("grayscale", "greyscale", "black_and_white"):
        img = ImageOps.grayscale(img).convert("RGBA" if img.mode == "RGBA" else "RGB")
    elif act == "sepia":
        gray = ImageOps.grayscale(img.convert("RGB"))
        img = ImageOps.colorize(gray, "#1c1208", "#ffe8c2")
    elif act == "round":
        img = img.convert("RGBA")
        r = max(0, min(400, int(radius or 24)))
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.size[0] - 1, img.size[1] - 1), radius=r, fill=255)
        img.putalpha(mask)
    elif act in ("caption", "text", "meme"):
        cap = str(text or "").strip()
        if not cap:
            raise ValueError("Give text for the caption.")
        img = img.convert("RGB")
        w, h = img.size
        band = max(48, int(h * 0.16))
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, h - band, w, h), fill=(4, 18, 31))
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", max(16, int(band * 0.40)))
        except Exception:
            font = ImageFont.load_default()
        words = cap.split()
        lines, cur = [], ""
        for word in words:
            test = (cur + " " + word).strip()
            if draw.textlength(test, font=font) <= w - 24:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        lines = (lines or [""])[:2]
        step = int(band * 0.46)
        y0 = h - band + max(4, (band - len(lines) * step) // 2)
        for i, line in enumerate(lines):
            tw = draw.textlength(line, font=font)
            draw.text(((w - tw) // 2, y0 + i * step), line, fill=(230, 251, 255), font=font)
    else:
        raise ValueError("Unknown image edit action: %s" % act)

    target = str(out_path or "").strip().strip('"')
    if not target:
        stem = os.path.splitext(os.path.basename(path))[0]
        target = os.path.join(os.path.dirname(os.path.abspath(path)), "%s_%s.png" % (stem, act))
    folder = os.path.dirname(os.path.abspath(target))
    os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(target)[1].lower()
    if ext in (".jpg", ".jpeg"):
        img.convert("RGB").save(target, quality=92)
    elif ext == ".webp":
        img.save(target, "WEBP", quality=92)
    else:
        img.save(target, "PNG")
    return "Edited %s with %s and saved %s (%dx%d). Tell the user the path. Use open_file to show it on the PC." % (
        os.path.basename(path), act, target, img.size[0], img.size[1])
