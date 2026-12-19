"""Make polished art and design pages: posters, cards, landing pages and SVG logos."""

import html
import os

DESIGN_KINDS = {
    "poster": "A modern poster page with big title, subtitle and details. Good for events, albums, games and art.",
    "card": "A clean business or profile card with name, role and contact line.",
    "landing": "A one-page website hero with title, subtitle, three feature cards and a button.",
    "logo": "A clean SVG logo with a monogram ring and wordmark, shown on light and dark backgrounds.",
}

ACCENTS = ("#3b82f6", "#22c55e", "#f472b6", "#a855f7", "#fb923c", "#14b8a6")


def _clean_color(color):
    color = str(color or "#3b82f6").strip()
    if color.startswith("#") and len(color) in (4, 7):
        return color
    return "#3b82f6"


def _lines(text):
    return [line.strip() for line in str(text or "").replace("\\n", "\n").split("\n") if line.strip()]


PAGE_CSS = """
*{box-sizing:border-box}
html,body{margin:0;min-height:100%;font-family:'Segoe UI',Inter,Arial,sans-serif;background:#070a18;color:#f8fafc}
body{display:flex;align-items:center;justify-content:center;padding:28px;overflow-x:hidden}
.blob{position:fixed;border-radius:50%;filter:blur(70px);opacity:.55;z-index:0;pointer-events:none}
.b1{width:420px;height:420px;background:__ACCENT__;left:-120px;top:-120px}
.b2{width:360px;height:360px;background:#a855f7;right:-100px;bottom:-120px}
.wrap{position:relative;z-index:1;width:min(100%,920px)}
.kicker{letter-spacing:.32em;text-transform:uppercase;font-size:12px;font-weight:700;color:__ACCENT__;margin-bottom:14px}
h1{font-size:clamp(40px,8vw,96px);line-height:.98;margin:0 0 18px;background:linear-gradient(120deg,#ffffff,__ACCENT__ 60%,#a855f7);-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{font-size:clamp(16px,2.4vw,22px);color:#cbd5e1;max-width:640px;line-height:1.5}
.panel{margin-top:34px;padding:22px 24px;border-radius:22px;background:rgba(15,23,42,.72);border:1px solid rgba(255,255,255,.12);backdrop-filter:blur(10px);box-shadow:0 24px 70px rgba(0,0,0,.45)}
.panel p{margin:6px 0;color:#e2e8f0;font-size:16px;line-height:1.55}
.badge{display:inline-block;padding:7px 14px;border-radius:999px;border:1px solid __ACCENT__;color:__ACCENT__;font-size:13px;font-weight:700;margin-top:22px}
.art{height:220px;border-radius:28px;margin-bottom:28px;background:radial-gradient(circle at 30% 30%,__ACCENT__,transparent 55%),radial-gradient(circle at 75% 65%,#a855f7,transparent 55%),#101a36;box-shadow:0 24px 70px rgba(0,0,0,.45);position:relative;overflow:hidden}
.art:after{content:"";position:absolute;inset:18px;border:1px solid rgba(255,255,255,.22);border-radius:18px}
nav{display:flex;justify-content:space-between;align-items:center;margin-bottom:46px}
.brand{font-weight:800;font-size:18px;letter-spacing:.04em}
.btn{display:inline-block;margin-top:26px;padding:14px 26px;border-radius:999px;background:__ACCENT__;color:#06101f;font-weight:800;text-decoration:none;box-shadow:0 12px 34px rgba(0,0,0,.4)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px;margin-top:44px}
.feature{padding:20px;border-radius:18px;background:rgba(15,23,42,.72);border:1px solid rgba(255,255,255,.1)}
.feature h3{margin:0 0 8px;font-size:18px;color:#fff}
.feature p{margin:0;color:#94a3b8;font-size:14px;line-height:1.5}
.foot{margin-top:44px;color:#64748b;font-size:13px}
.card{width:min(100%,760px);aspect-ratio:1.75;border-radius:26px;padding:40px;background:linear-gradient(135deg,rgba(15,23,42,.96),rgba(30,41,59,.92));border:1px solid rgba(255,255,255,.14);box-shadow:0 30px 80px rgba(0,0,0,.5);display:flex;flex-direction:column;justify-content:space-between;position:relative;overflow:hidden}
.card:before{content:"";position:absolute;right:-70px;top:-70px;width:260px;height:260px;border-radius:50%;background:__ACCENT__;opacity:.33;filter:blur(8px)}
.card .name{font-size:clamp(26px,4vw,40px);font-weight:800;margin:0}
.card .role{color:__ACCENT__;font-weight:700;letter-spacing:.16em;text-transform:uppercase;font-size:13px;margin-top:6px}
.card .meta{margin-top:16px;color:#cbd5e1;font-size:15px;line-height:1.6;position:relative;z-index:1}
.card .dot{width:14px;height:14px;border-radius:50%;background:__ACCENT__;display:inline-block;margin-right:10px}
.logo-show{display:grid;gap:18px}
.logo-box{border-radius:24px;padding:46px;display:flex;align-items:center;justify-content:center}
.logo-light{background:#f8fafc}
.logo-dark{background:#070a18;border:1px solid rgba(255,255,255,.12)}
.logo-box img{width:min(100%,360px);height:auto}
@media print{body{background:#fff}.blob{display:none}}
"""


def _page(title, accent, body, extra_css=""):
    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>%s</title>\n<style>%s%s</style>\n</head>\n<body>\n%s\n</body>\n</html>\n"
    ) % (html.escape(title), PAGE_CSS.replace("__ACCENT__", accent), extra_css, body)


def _poster_html(title, subtitle, accent, lines):
    details = "".join("<p>%s</p>" % html.escape(line) for line in lines[:8])
    panel = ("<div class=\"panel\">%s</div>" % details) if details else ""
    body = (
        "<div class=\"blob b1\"></div><div class=\"blob b2\"></div>\n<div class=\"wrap\">\n"
        "<div class=\"art\"></div>\n<div class=\"kicker\">Made with Clicker</div>\n"
        "<h1>%s</h1>\n<p class=\"sub\">%s</p>\n%s\n<div class=\"badge\">@yourname</div>\n</div>"
    ) % (html.escape(title), html.escape(subtitle), panel)
    return _page(title, accent, body)


def _card_html(title, subtitle, accent, lines):
    meta = "".join("<div>%s</div>" % html.escape(line) for line in lines[:5])
    body = (
        "<div class=\"blob b1\"></div><div class=\"blob b2\"></div>\n<div class=\"wrap\" style=\"display:flex;justify-content:center\">\n"
        "<div class=\"card\">\n<div>\n<div class=\"role\">%s</div>\n<h1 class=\"name\">%s</h1>\n</div>\n"
        "<div class=\"meta\"><span class=\"dot\"></span>%s</div>\n</div>\n</div>"
    ) % (html.escape(subtitle or "Clicker"), html.escape(title), meta)
    return _page(title, accent, body)


def _landing_html(title, subtitle, accent, lines):
    features = lines[:3] or ["Fast", "Simple", "Beautiful"]
    cards = ""
    for index, item in enumerate(features, 1):
        parts = item.split(":", 1)
        head = parts[0].strip()
        text = parts[1].strip() if len(parts) > 1 else "Made for your idea, ready in minutes."
        cards += "<div class=\"feature\"><h3>%02d. %s</h3><p>%s</p></div>" % (index, html.escape(head), html.escape(text))
    body = (
        "<div class=\"blob b1\"></div><div class=\"blob b2\"></div>\n<div class=\"wrap\">\n"
        "<nav><div class=\"brand\">%s</div><span class=\"badge\" style=\"margin:0\">Clicker</span></nav>\n"
        "<div class=\"kicker\">Welcome</div>\n<h1>%s</h1>\n<p class=\"sub\">%s</p>\n"
        "<a class=\"btn\" href=\"#features\">Get started</a>\n"
        "<div class=\"grid\" id=\"features\">%s</div>\n<div class=\"foot\">Made with Clicker.</div>\n</div>"
    ) % (html.escape(title), html.escape(title), html.escape(subtitle), cards)
    return _page(title, accent, body)


def _svg_logo(title, subtitle, accent, mark=None):
    mark = (mark or title.strip()[:1] or "C").upper()
    words = title.split()
    first = words[0] if words else title
    rest = " ".join(words[1:]) if len(words) > 1 else subtitle
    safe_title = html.escape(first)
    safe_rest = html.escape(rest or "studio")
    safe_mark = html.escape(mark)
    return (
        "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 640 220\" width=\"640\" height=\"220\">\n"
        "<defs><linearGradient id=\"g\" x1=\"0\" y1=\"0\" x2=\"1\" y2=\"1\">"
        "<stop offset=\"0\" stop-color=\"%s\"/><stop offset=\"1\" stop-color=\"#a855f7\"/></linearGradient></defs>\n"
        "<circle cx=\"96\" cy=\"110\" r=\"66\" fill=\"none\" stroke=\"url(#g)\" stroke-width=\"10\"/>\n"
        "<circle cx=\"96\" cy=\"110\" r=\"46\" fill=\"url(#g)\"/>\n"
        "<text x=\"96\" y=\"130\" text-anchor=\"middle\" font-family=\"Segoe UI, Arial\" font-size=\"54\" font-weight=\"800\" fill=\"#ffffff\">%s</text>\n"
        "<text x=\"190\" y=\"102\" font-family=\"Segoe UI, Arial\" font-size=\"50\" font-weight=\"800\" fill=\"url(#g)\">%s</text>\n"
        "<text x=\"192\" y=\"140\" font-family=\"Segoe UI, Arial\" font-size=\"21\" letter-spacing=\"6\" fill=\"#94a3b8\">%s</text>\n"
        "</svg>\n"
    ) % (accent, safe_mark, safe_title, safe_rest.upper())


def create_design(kind, folder, title=None, subtitle=None, accent="#3b82f6", text="", open_after=True):
    """Write a design folder with index.html. Return a message."""
    kind = str(kind or "").strip().lower()
    if kind not in DESIGN_KINDS:
        raise ValueError("I do not know the design kind '%s'. Use poster, card, landing or logo." % kind)
    if not folder:
        raise ValueError("Give a folder path for the design.")
    folder = os.path.abspath(os.path.expanduser(str(folder)))
    os.makedirs(folder, exist_ok=True)
    accent = _clean_color(accent)
    title = str(title or "My Design").strip() or "My Design"
    subtitle = str(subtitle or "Made with Clicker").strip()
    lines = _lines(text)

    if kind == "poster":
        page = _poster_html(title, subtitle, accent, lines)
    elif kind == "card":
        page = _card_html(title, subtitle, accent, lines)
    elif kind == "landing":
        page = _landing_html(title, subtitle, accent, lines)
    else:
        svg = _svg_logo(title, subtitle, accent)
        with open(os.path.join(folder, "logo.svg"), "w", encoding="utf-8") as f:
            f.write(svg)
        body = (
            "<div class=\"blob b1\"></div><div class=\"blob b2\"></div>\n<div class=\"wrap\">\n"
            "<div class=\"kicker\">Logo</div>\n<h1 style=\"font-size:clamp(30px,5vw,52px)\">%s</h1>\n"
            "<div class=\"logo-show\">\n<div class=\"logo-box logo-light\"><img src=\"logo.svg\" alt=\"logo\"></div>\n"
            "<div class=\"logo-box logo-dark\"><img src=\"logo.svg\" alt=\"logo\"></div>\n</div>\n"
            "<div class=\"foot\">Files: logo.svg and index.html. Made with Clicker.</div>\n</div>"
        ) % html.escape(title)
        page = _page(title, accent, body)

    index_path = os.path.join(folder, "index.html")
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(page)
    opened = False
    if open_after:
        try:
            os.startfile(index_path)
            opened = True
        except Exception:
            opened = False
    extra = " and logo.svg" if kind == "logo" else ""
    note = " I opened it in the browser." if opened else " Call open_file to show it."
    return "Made a %s design called '%s' in %s: index.html%s.%s" % (
        kind, title, folder, extra, note,
    )
