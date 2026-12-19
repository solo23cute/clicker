"""Phone remote: a web chat page for Android and other phones on the same Wi-Fi, with a secure link for voice."""

import html
import io
import json
import mimetypes
import os
import re
import secrets
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import config as config_mod
from .share import get_lan_ip

DEFAULT_PORT = 8765
DEFAULT_HTTPS_PORT = 8766
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_ICON_CACHE = {}

SW_JS = r"""const CACHE = 'clicker-remote-v1';
self.addEventListener('install', (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(['/', '/manifest.webmanifest', '/icon-192.png', '/icon.svg']).catch(() => {})));
});
self.addEventListener('activate', (e) => { e.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  if (new URL(e.request.url).pathname.indexOf('/api/') === 0) return;
  e.respondWith(caches.match(e.request).then((r) => r || fetch(e.request)));
});
"""

ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">\n'
    '<defs><radialGradient id="r" cx="50%" cy="50%" r="58%"><stop offset="0" stop-color="#ef4444" stop-opacity="0.7"/>'
    '<stop offset="0.62" stop-color="#38bdf8" stop-opacity="0.35"/>'
    '<stop offset="1" stop-color="#1d4ed8" stop-opacity="0"/></radialGradient>'
    '<linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#071226"/>'
    '<stop offset="1" stop-color="#1c0714"/></linearGradient></defs>\n'
    '<rect width="128" height="128" rx="30" fill="url(#b)"/>\n'
    '<circle cx="64" cy="64" r="58" fill="url(#r)"/>\n'
    '<circle cx="64" cy="64" r="52" fill="none" stroke="#ef4444" stroke-width="2"/>\n'
    '<circle cx="64" cy="64" r="43" fill="none" stroke="#ef4444" stroke-width="6" stroke-dasharray="15 7" stroke-dashoffset="4"/>\n'
    '<circle cx="64" cy="64" r="43" fill="none" stroke="#38bdf8" stroke-width="6" stroke-dasharray="15 7" stroke-dashoffset="18"/>\n'
    '<circle cx="64" cy="64" r="31" fill="none" stroke="#bae6fd" stroke-width="3"/>\n'
    '<circle cx="64" cy="64" r="20" fill="#1d4ed8" stroke="#ef4444" stroke-width="2"/>\n'
    '<circle cx="64" cy="64" r="17" fill="#38bdf8"/>\n'
    '<circle cx="64" cy="64" r="11" fill="#bae6fd"/>\n'
    '<circle cx="64" cy="64" r="6" fill="#ffffff"/>\n'
    '<path d="M49 60 L36 12 L42 12 L46 28 L50 22 L56 25 L52 36 L62 36 Z" '
    'transform="translate(0 0) scale(0.62) " fill="#f8fafc" stroke="#04121f" stroke-width="5" stroke-linejoin="round"/>\n'
    '</svg>\n'
)


def make_code():
    return "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))


def apk_path():
    """Find Clicker.apk for the phone app download. Return "" when it is not built."""
    override = (os.environ.get("CLICKER_APK") or "").strip()
    if override and os.path.isfile(override):
        return override
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(os.path.dirname(sys.executable), "Clicker.apk"))
    candidates.append(os.path.join(os.path.dirname(here), "dist", "Clicker.apk"))
    candidates.append(os.path.join(here, "Clicker.apk"))
    for path in candidates:
        if os.path.isfile(path):
            return path
    return ""


def install_link(link, code):
    """Return the app download link for the same host and port as the phone link."""
    try:
        parts = urlparse(link or "")
    except Exception:
        return ""
    if not parts.scheme or not parts.netloc:
        return ""
    return "%s://%s/app.apk?code=%s" % (parts.scheme, parts.netloc, quote(str(code or "")))


def qr_png(data, box_size=5, border=2):
    """Make a black and white QR code image as PNG bytes. Return b"" when qrcode is missing."""
    try:
        import qrcode
    except Exception:
        return b""
    try:
        qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M,
                           box_size=int(box_size), border=int(border))
        qr.add_data(str(data))
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return b""


def _saved_cfg():
    try:
        return config_mod.load_config()
    except Exception:
        return {}


def games_root():
    """Folder with the games Clicker builds (Documents/ClickerGames or the saved Clicker folder)."""
    return config_mod.output_dir("games", _saved_cfg())


def projects_root():
    """Folder where Clicker keeps built projects (Documents/ClickerProjects or the saved Clicker folder)."""
    return config_mod.output_dir("projects", _saved_cfg())


def list_web_projects():
    """List web games and projects on the PC that can be installed on a phone."""
    items = []
    seen = set()
    for game in list_games():
        folder = os.path.join(games_root(), game["name"])
        real = os.path.realpath(folder)
        seen.add(real.lower())
        items.append({"title": game["title"], "name": game["name"], "folder": folder, "kind": "game"})
    root = projects_root()
    try:
        names = sorted(os.listdir(root))
    except OSError:
        names = []
    for name in names:
        folder = os.path.join(root, name)
        if not os.path.isdir(folder) or not os.path.isfile(os.path.join(folder, "index.html")):
            continue
        real = os.path.realpath(folder)
        if real.lower() in seen:
            continue
        title = name
        try:
            with open(os.path.join(folder, "index.html"), encoding="utf-8", errors="replace") as f:
                head = f.read(4000)
            found = re.search(r"<title>(.*?)</title>", head, re.IGNORECASE | re.DOTALL)
            if found and found.group(1).strip():
                title = html.unescape(found.group(1).strip())[:80]
        except OSError:
            pass
        items.append({"title": title, "name": name, "folder": folder, "kind": "project"})
    return items


def list_games(root=None):
    """List the game folders on the PC that have an index.html."""
    root = root or games_root()
    games = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return games
    for name in names:
        folder = os.path.join(root, name)
        if not os.path.isdir(folder) or not os.path.isfile(os.path.join(folder, "index.html")):
            continue
        title = name
        try:
            with open(os.path.join(folder, "index.html"), encoding="utf-8", errors="replace") as f:
                head = f.read(4000)
            found = re.search(r"<title>(.*?)</title>", head, re.IGNORECASE | re.DOTALL)
            if found and found.group(1).strip():
                title = html.unescape(found.group(1).strip())[:80]
        except OSError:
            pass
        games.append({"name": name, "title": title})
    return games


def game_folder_slug(title="", idea=""):
    """Make a safe folder name for a game built from the phone."""
    text = str(title or "").strip() or str(idea or "").strip()
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:32].strip("-")
    return slug or "clicker-game"


def make_game_from_phone(idea, title="", root=None):
    """Build a game on the PC from a phone form. Return its details."""
    idea = " ".join(str(idea or "").split())
    title = " ".join(str(title or "").split())[:60]
    if not idea:
        raise ValueError("Tell Clicker your game idea first.")
    idea = idea[:600]
    root = root or games_root()
    os.makedirs(root, exist_ok=True)
    slug = game_folder_slug(title, idea)
    folder = os.path.join(root, slug)
    n = 2
    while os.path.exists(folder):
        folder = os.path.join(root, "%s-%d" % (slug, n))
        n += 1
    game_title = title or " ".join(idea.split()[:5]).title()[:40] or "Clicker Game"
    from . import gamekit
    try:
        gamekit.create_game_from_idea(idea, folder, title=game_title)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return {"name": os.path.basename(folder), "title": game_title, "folder": folder, "idea": idea}


def remake_game_from_phone(source, title="", idea="", root=None):
    """Remake one of the user's saved games as their own new game from the phone."""
    source = " ".join(str(source or "").split())
    if not source:
        raise ValueError("Pick a game to remake first.")
    from . import gamekit
    try:
        info = gamekit.remake_game_from_library(source, title=title, idea=idea, root=root or games_root())
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Could not remake that game: %s" % str(exc))
    return info


def game_manifest(code, slug, title):
    """Web app manifest so a game can be installed on the phone home screen."""
    base = "/games/%s/%s/" % (quote(code, safe=""), quote(slug, safe=""))
    data = {
        "name": title or slug,
        "short_name": (title or slug)[:12],
        "start_url": base + "index.html",
        "scope": base,
        "display": "standalone",
        "orientation": "landscape",
        "background_color": "#04121f",
        "theme_color": "#04121f",
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    return data


GAME_SW_JS = r"""const CACHE = 'clicker-game-v1';
self.addEventListener('install', (e) => { self.skipWaiting(); });
self.addEventListener('activate', (e) => { e.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
"""

GAME_PWA_JS = r"""(function(){
var base = "__BASE__";
if ('serviceWorker' in navigator) { try { navigator.serviceWorker.register(base + 'sw.js').catch(function(){}); } catch(e){} }
var promptEvent = null;
var bar = document.createElement('div');
bar.id = 'clicker-install-bar';
bar.style.cssText = 'position:fixed;right:10px;bottom:10px;z-index:99999;display:flex;gap:8px;align-items:center;font-family:Segoe UI,Arial,sans-serif';
var btn = document.createElement('button');
btn.id = 'clicker-install';
btn.type = 'button';
btn.textContent = 'Install game';
btn.style.cssText = 'background:#0e7490;color:#fff;border:1px solid #22d3ee;border-radius:999px;padding:10px 14px;font-size:14px;font-weight:700;box-shadow:0 4px 14px rgba(0,0,0,.35)';
bar.appendChild(btn);
document.body.appendChild(bar);
function help(){
  alert('Add this game to your phone home screen:\n\nAndroid Chrome: tap the three dots, then Add to Home screen or Install app.\niPhone Safari: tap Share, then Add to Home Screen.\n\nTip: open the secure https Clicker link for one-tap install.');
}
btn.addEventListener('click', function(){
  if (promptEvent) { promptEvent.prompt(); promptEvent = null; return; }
  help();
});
window.addEventListener('beforeinstallprompt', function(e){
  e.preventDefault();
  promptEvent = e;
  btn.textContent = 'Install game';
  btn.style.background = '#16a34a';
});
window.addEventListener('appinstalled', function(){ btn.textContent = 'Installed'; bar.style.display = 'none'; });
})();
"""


def inject_game_pwa(page, code, slug, title):
    """Add manifest and install button to a served game page."""
    base = "/games/%s/%s/" % (quote(code, safe=""), quote(slug, safe=""))
    head = ('<link rel="manifest" href="%smanifest.webmanifest">'
            '<meta name="theme-color" content="#04121f">'
            '<meta name="mobile-web-app-capable" content="yes">' % base)
    script = '<script>\n' + GAME_PWA_JS.replace("__BASE__", base) + '\n</script>\n'
    if "</head>" in page.lower():
        idx = page.lower().find("</head>")
        page = page[:idx] + head + page[idx:]
    else:
        page = head + page
    if "</body>" in page.lower():
        idx = page.lower().rfind("</body>")
        page = page[:idx] + script + page[idx:]
    else:
        page = page + script
    return page


def games_page_html(games, code):
    """Phone page to make a game on the PC, open it, or install it on the phone."""
    cards = []
    for game in games:
        link = "/games/%s/%s/index.html" % (quote(code, safe=""), quote(game["name"], safe=""))
        cards.append(
            '<div class="game"><b>%s</b><small>Saved on your PC: Documents\\ClickerGames\\%s</small>'
            '<div class="row"><a class="btn" href="%s">Open on this phone</a>'
            '<a class="btn alt" href="%s?install=1">Install on phone</a>'
            '<button class="btn alt" type="button" data-remake="%s" data-rtitle="%s">Remake as my own</button></div></div>'
            % (html.escape(game["title"]), html.escape(game["name"]), link, link,
               html.escape(game["name"], quote=True), html.escape(game["title"], quote=True))
        )
    if not cards:
        cards.append('<p class="empty">No games yet. Make your first game below.</p>')
    options = []
    for game in games:
        options.append('<option value="%s">%s</option>'
                       % (html.escape(game["name"], quote=True), html.escape(game["title"])))
    if not options:
        options.append('<option value="">Make a game first</option>')
    game_options = "".join(options)
    page = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#04121f"><title>Make and play games - Clicker</title><style>
*{box-sizing:border-box}body{margin:0;padding:18px;font-family:'Segoe UI',system-ui,Arial,sans-serif;
background:radial-gradient(circle at 50% -10%,#0e4a63 0,transparent 55%),#030a14;color:#e6fbff;min-height:100vh}
h1{color:#22d3ee;font-size:22px;margin:6px 0 4px}h2{color:#22d3ee;font-size:18px;margin:0 0 8px}
p,small{color:#a5f3fc;line-height:1.5}.card{background:#0b1f33;border:1px solid rgba(34,211,238,.35);
border-radius:16px;padding:16px;margin:12px 0}.game{display:flex;flex-direction:column;gap:6px;
background:#0b1f33;border:1px solid rgba(34,211,238,.35);border-radius:16px;padding:16px;margin:10px 0}
.game small{color:#7dd3fc}.empty{background:#0b1f33;border-radius:14px;padding:14px}
input,textarea,select{width:100%;background:#04121f;color:#e6fbff;border:1px solid rgba(34,211,238,.45);
border-radius:12px;padding:12px;font-size:16px;margin:6px 0}textarea{min-height:92px}select{appearance:auto}
.btn{display:inline-block;text-align:center;background:#0e7490;color:#fff;border:0;border-radius:999px;
padding:12px 16px;font-size:15px;font-weight:700;text-decoration:none;cursor:pointer;margin:4px 6px 4px 0}
.btn.alt{background:#164e63}.btn.big{width:100%;padding:14px}.row{display:flex;flex-wrap:wrap;gap:4px}
#msg{color:#fde68a;margin-top:8px}:root{color-scheme:dark}
a.back{display:inline-block;margin-top:10px;color:#22d3ee;text-decoration:none;font-weight:700}
</style></head><body>
<h1>Make and play games</h1><p>Make a game from your phone. Clicker builds it on your PC and saves it in Documents\\ClickerGames.</p>
<div class="card"><h2>Make a game</h2>
<input id="title" placeholder="Game title (optional)" maxlength="60">
<textarea id="idea" placeholder="Describe your game idea, like: a neon cat that runs across rooftops" maxlength="600"></textarea>
<button class="btn big" id="make">Make my game on PC</button>
<div id="msg"></div>
<div id="result" hidden></div></div>
<div class="card" id="remakeCard"><h2>Remake a game as your own</h2>
<p>Pick any game below. Tell Clicker your own title and idea. Clicker builds your own new version on your PC with new levels and fresh code. It uses your own images if the game has them and does not copy other companies' logos or art.</p>
<select id="remakeSource">__OPTIONS__</select>
<input id="remakeTitle" placeholder="Your new title (optional), like: Star Hopper" maxlength="60">
<textarea id="remakeIdea" placeholder="Your idea for the remake (optional), like: a space version with faster jumps and a boss" maxlength="600"></textarea>
<button class="btn big" id="remake" type="button">Make my remake on PC</button>
<div id="remakeMsg"></div>
<div id="remakeResult" hidden></div></div>
<div id="games"><h2>My games</h2>__CARDS__</div>
<div class="card"><h2>Clicker Android app (APK)</h2>
<p>1. Tap <b>Get Android app</b>. 2. Open the downloaded Clicker.apk and allow install. 3. Open Clicker and paste your phone link.</p>
<div class="row"><a class="btn" href="/app.apk?code=__CODE__">Get Android app</a><button class="btn alt" id="copyLink" type="button">Copy phone link</button></div>
<small>On iPhone use Safari: Share, then Add to Home Screen.</small></div>
<a class="back" href="/?code=__CODE__">Back to Clicker</a>
<script>
var code = "__CODE__";
function esc(s){ return String(s).replace(/[&<>\"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]; }); }
function gameCard(g){ return '<div class="game"><b>' + esc(g.title) + '</b><small>Saved on your PC: Documents\\ClickerGames\\' + esc(g.name) + '</small><div class="row"><a class="btn" href="' + g.open + '">Open on this phone</a><a class="btn alt" href="' + g.install + '">Install on phone</a><button class="btn alt" type="button" data-remake="' + esc(g.name) + '" data-rtitle="' + esc(g.title) + '">Remake as my own</button></div></div>'; }
var makeBtn = document.getElementById('make');
makeBtn.addEventListener('click', async function(){
  var idea = document.getElementById('idea').value.trim();
  var title = document.getElementById('title').value.trim();
  var msg = document.getElementById('msg');
  var box = document.getElementById('result');
  if(!idea){ msg.textContent = 'Tell Clicker your game idea first.'; return; }
  makeBtn.disabled = true; msg.textContent = 'Building your game on your PC...'; box.hidden = true;
  try{
    var res = await fetch('/api/make_game', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({code: code, idea: idea, title: title})});
    var d = await res.json();
    if(!d.ok) throw new Error(d.error || 'Could not make the game');
    msg.textContent = 'Done! Your game is saved on your PC.';
    box.hidden = false;
    box.innerHTML = '<p><b>' + esc(d.game.title) + '</b> is ready. Saved on your PC at ' + esc(d.game.folder) + '.</p><div class="row"><a class="btn" href="' + d.open + '">Open game on this phone</a><a class="btn alt" href="' + d.install + '">Install on phone</a></div><small>Install adds the game to your home screen. In the game, tap Install game, or use Chrome menu > Add to Home screen.</small>';
    var list = document.getElementById('games');
    list.insertAdjacentHTML('afterbegin', gameCard(d.game));
    document.getElementById('idea').value = ''; document.getElementById('title').value = '';
  }catch(e){ msg.textContent = 'Problem: ' + e.message; }
  finally{ makeBtn.disabled = false; }
});
document.addEventListener('click', function(ev){
  var btn = ev.target.closest ? ev.target.closest('[data-remake]') : null;
  if(!btn) return;
  var sel = document.getElementById('remakeSource');
  sel.value = btn.getAttribute('data-remake');
  var rt = document.getElementById('remakeTitle');
  if(!rt.value) rt.value = 'My ' + btn.getAttribute('data-rtitle');
  var card = document.getElementById('remakeCard');
  if(card.scrollIntoView) card.scrollIntoView({behavior:'smooth', block:'start'});
  document.getElementById('remakeIdea').focus();
});
var remakeBtn = document.getElementById('remake');
remakeBtn.addEventListener('click', async function(){
  var source = document.getElementById('remakeSource').value;
  var title = document.getElementById('remakeTitle').value.trim();
  var idea = document.getElementById('remakeIdea').value.trim();
  var msg = document.getElementById('remakeMsg');
  var box = document.getElementById('remakeResult');
  if(!source){ msg.textContent = 'Make a game first, then remake it.'; return; }
  remakeBtn.disabled = true; msg.textContent = 'Remaking your game on your PC...'; box.hidden = true;
  try{
    var res = await fetch('/api/games/remake', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({code: code, source: source, title: title, idea: idea})});
    var d = await res.json();
    if(!d.ok) throw new Error(d.error || 'Could not remake the game');
    msg.textContent = 'Done! Your own remake is saved on your PC.';
    box.hidden = false;
    box.innerHTML = '<p><b>' + esc(d.game.title) + '</b> is ready. Saved on your PC at ' + esc(d.game.folder) + '. It has ' + esc(d.game.levels) + ' levels.</p><div class="row"><a class="btn" href="' + d.open + '">Open game on this phone</a><a class="btn alt" href="' + d.install + '">Install on phone</a></div><small>Your remake is your own. Open index.html on the PC or install it on your phone.</small>';
    var list = document.getElementById('games');
    list.insertAdjacentHTML('afterbegin', gameCard(d.game));
    var sel = document.getElementById('remakeSource');
    var opt = document.createElement('option'); opt.value = d.game.name; opt.textContent = d.game.title; sel.insertBefore(opt, sel.firstChild);
    document.getElementById('remakeIdea').value = ''; document.getElementById('remakeTitle').value = '';
  }catch(e){ msg.textContent = 'Problem: ' + e.message; }
  finally{ remakeBtn.disabled = false; }
});
document.getElementById('copyLink').addEventListener('click', async function(){
  var link = location.origin + '/?code=' + encodeURIComponent(code);
  try{ await navigator.clipboard.writeText(link); this.textContent = 'Copied'; }catch(e){ prompt('Copy your phone link:', link); }
});
if(new URLSearchParams(location.search).get('make')) document.getElementById('idea').focus();
</script></body></html>"""
    return (page.replace("__CARDS__", "".join(cards))
            .replace("__OPTIONS__", game_options)
            .replace("__CODE__", quote(code, safe="")))


def schedule_page_html(tasks, code):
    """Phone page to schedule daily tasks that Clicker runs by itself on the PC."""
    cards = []
    for task in tasks:
        due = str(task.get("due", "")).replace("T", " ")[:16]
        repeat = str(task.get("repeat", "none"))
        kind = "Clicker task" if task.get("kind") == "routine" else "reminder"
        last = ""
        if task.get("last_result"):
            last = '<small>Last result: %s</small>' % html.escape(str(task.get("last_result", ""))[:240])
        run_btn = ("" if kind != "routine" else
                   '<button class="btn alt" data-run="%s" type="button">Run now</button>' % html.escape(task.get("id", "")))
        cards.append(
            '<div class="card"><b>%s</b><small>%s  |  %s  |  next: %s</small>%s'
            '<div class="row">%s<button class="btn danger" data-del="%s" type="button">Delete</button></div></div>'
            % (html.escape(task.get("text", "Task")), html.escape(kind),
               html.escape(repeat), html.escape(due), last, run_btn, html.escape(task.get("id", "")))
        )
    if not cards:
        cards.append('<p class="empty">No scheduled tasks yet. Add one above and Clicker will do it for you.</p>')
    page = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#04121f"><title>Scheduled tasks - Clicker</title><style>
*{box-sizing:border-box}body{margin:0;padding:18px;font-family:'Segoe UI',system-ui,Arial,sans-serif;
background:radial-gradient(circle at 50% -10%,#0e4a63 0,transparent 55%),#030a14;color:#e6fbff;min-height:100vh}
h1{color:#22d3ee;font-size:22px;margin:6px 0 4px}h2{color:#22d3ee;font-size:18px;margin:0 0 8px}
p,small{color:#a5f3fc;line-height:1.5}.card{background:#0b1f33;border:1px solid rgba(34,211,238,.35);
border-radius:16px;padding:14px;margin:10px 0}.card small{display:block;color:#7dd3fc;margin-top:3px}
.empty{background:#0b1f33;border-radius:14px;padding:14px}label{display:block;color:#7dd3fc;font-size:13px;margin-top:8px}
input,textarea,select{width:100%;background:#04121f;color:#e6fbff;border:1px solid rgba(34,211,238,.45);
border-radius:12px;padding:11px;font-size:16px;margin-top:3px}textarea{min-height:82px}
.btn{display:inline-block;text-align:center;background:#0e7490;color:#fff;border:0;border-radius:999px;
padding:11px 16px;font-size:15px;font-weight:700;text-decoration:none;cursor:pointer;margin:4px 6px 4px 0}
.btn.alt{background:#164e63}.btn.danger{background:#7f1d1d}.btn.big{width:100%;padding:14px}.row{display:flex;flex-wrap:wrap;gap:4px}
#msg{color:#fde68a;margin-top:8px}a.back{display:inline-block;margin-top:10px;color:#22d3ee;text-decoration:none;font-weight:700}
</style></head><body>
<h1>Scheduled tasks</h1><p>Set a task once. Clicker does it by itself at that time on your PC. Daily tasks repeat every day.</p>
<div class="card"><h2>New task</h2>
<label>Task name<input id="taskTitle" placeholder="Morning plan" maxlength="80"></label>
<label>What should Clicker do?<textarea id="taskPrompt" placeholder="Check my schedule and reminders, then give me a short plan for today." maxlength="1200"></textarea></label>
<label>Time (your PC clock)<input id="taskTime" type="time" value="09:00"></label>
<label>Repeat<select id="taskRepeat"><option value="daily">Every day</option><option value="weekdays">Weekdays (Mon to Fri)</option><option value="weekly">Every week</option><option value="none">Once</option></select></label>
<label>Start date (optional)<input id="taskDate" type="date"></label>
<button class="btn big" id="saveTask" type="button">Save scheduled task</button>
<div id="msg"></div></div>
<p><small>Clicker must be open on your PC to run a task. If the PC is off at that time, Clicker runs the task when it opens next. Each task has Run now and Delete buttons.</small></p>
<h2>My tasks</h2>__CARDS__
<a class="back" href="/?code=__CODE__">Back to Clicker</a>
<script>
var code = "__CODE__";
function post(path, body){
  return fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(Object.assign({code: code}, body || {}))}).then(function(r){ return r.json(); });
}
var msg = document.getElementById('msg');
document.getElementById('saveTask').addEventListener('click', async function(){
  var title = document.getElementById('taskTitle').value.trim();
  var prompt = document.getElementById('taskPrompt').value.trim();
  var time = document.getElementById('taskTime').value;
  var repeat = document.getElementById('taskRepeat').value;
  var date = document.getElementById('taskDate').value;
  if(!prompt && !title){ msg.textContent = 'Tell Clicker what to do first.'; return; }
  if(!time){ msg.textContent = 'Pick a time first.'; return; }
  this.disabled = true; msg.textContent = 'Saving...';
  try{
    var d = await post('/api/tasks/add', {title: title, prompt: prompt || title, time: time, repeat: repeat, date: date});
    if(!d.ok) throw new Error(d.error || 'Could not save the task');
    msg.textContent = 'Saved. Next run: ' + d.task.due.replace('T', ' ').slice(0, 16) + '. Clicker will do it for you.';
    setTimeout(function(){ location.reload(); }, 900);
  }catch(e){ msg.textContent = 'Problem: ' + e.message; this.disabled = false; }
});
document.querySelectorAll('[data-del]').forEach(function(b){ b.addEventListener('click', async function(){
  if(!confirm('Delete this scheduled task?')) return;
  try{ var d = await post('/api/tasks/delete', {id: b.getAttribute('data-del')}); if(!d.ok) throw new Error(d.error || 'Problem'); location.reload(); }catch(e){ msg.textContent = 'Problem: ' + e.message; }
}); });
document.querySelectorAll('[data-run]').forEach(function(b){ b.addEventListener('click', async function(){
  this.disabled = true;
  try{ var d = await post('/api/tasks/run', {id: b.getAttribute('data-run')}); if(!d.ok) throw new Error(d.error || 'Problem'); msg.textContent = 'Clicker is starting that task now.'; }catch(e){ msg.textContent = 'Problem: ' + e.message; this.disabled = false; }
}); });
</script></body></html>"""
    return (page.replace("__CARDS__", "".join(cards))
            .replace("__CODE__", quote(code, safe="")))


def workflows_page_html(items, code, running_id=""):
    """Phone page to run several workflows from the phone, with colored status dots."""
    initial = json.dumps(items).replace("</", "<\\/")
    page = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#04121f"><title>Workflows - Clicker</title><style>
*{box-sizing:border-box}body{margin:0;padding:18px;font-family:'Segoe UI',system-ui,Arial,sans-serif;
background:radial-gradient(circle at 50% -10%,#0e4a63 0,transparent 55%),#030a14;color:#e6fbff;min-height:100vh}
h1{color:#22d3ee;font-size:22px;margin:6px 0 4px}h2{color:#22d3ee;font-size:18px;margin:12px 0 8px}
p,small{color:#a5f3fc;line-height:1.5}.card{background:#0b1f33;border:1px solid rgba(34,211,238,.35);
border-radius:16px;padding:14px;margin:10px 0}.card small{display:block;color:#7dd3fc;margin-top:4px}
.empty{background:#0b1f33;border-radius:14px;padding:14px}label{display:block;color:#7dd3fc;font-size:13px;margin-top:8px}
input,textarea{width:100%;background:#04121f;color:#e6fbff;border:1px solid rgba(34,211,238,.45);
border-radius:12px;padding:11px;font-size:16px;margin-top:3px}textarea{min-height:82px}
.btn{display:inline-block;text-align:center;background:#0e7490;color:#fff;border:0;border-radius:999px;
padding:10px 15px;font-size:14px;font-weight:700;text-decoration:none;cursor:pointer;margin:4px 6px 4px 0}
.btn.alt{background:#164e63}.btn.danger{background:#7f1d1d}.btn.big{width:100%;padding:14px}.row{display:flex;flex-wrap:wrap;gap:4px}
.dot{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:7px;vertical-align:middle;box-shadow:0 0 8px currentColor}
.wfname{font-size:17px}.state{color:#fde68a;font-size:13px;margin-left:4px}
#msg{color:#fde68a;margin-top:8px}a.back{display:inline-block;margin-top:10px;color:#22d3ee;text-decoration:none;font-weight:700}
</style></head><body>
<h1>Workflows</h1><p>Run several jobs from your phone or PC. Each active workflow gets a turn, round by round. They share your PC's Clicker worker, so big jobs take turns instead of running at the same instant. Clicker must be on with internet. Workflows can work on a GitHub repo or a project folder.</p>
<div class="card"><h2>New workflow</h2>
<label>Name (optional)<input id="wfName" placeholder="Fix my game website" maxlength="60"></label>
<label>What should Clicker do?<textarea id="wfGoal" placeholder="Update my repo owner/my-game: fix the mobile menu, check it works and push the change." maxlength="1200"></textarea></label>
<label>GitHub repo (optional)<input id="wfRepo" placeholder="owner/my-game or a GitHub link" maxlength="180"></label>
<label>Project folder on the PC (optional)<input id="wfFolder" placeholder="C:\\Users\\You\\Documents\\ClickerGames\\MyGame" maxlength="400"></label>
<button class="btn big" id="wfAdd" type="button">Create workflow</button>
<div id="msg"></div></div>
<p><small>Several workflows can be active at once. Clicker works them in turns, one round each. Pause or stop any workflow any time. A workflow that needs a login or a decision shows a red dot and tells you what it needs.</small></p>
<h2>My workflows</h2><div id="wfList"></div>
<a class="back" href="/?code=__CODE__">Back to Clicker</a>
<script>
var code = "__CODE__";
var initial = __ITEMS__;
var running = "__RUNNING__";
function post(path, body){
  return fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(Object.assign({code: code}, body || {}))}).then(function(r){ return r.json(); });
}
var msg = document.getElementById('msg');
function make(tag, cls, text){ var el = document.createElement(tag); if(cls) el.className = cls; if(text) el.textContent = text; return el; }
function render(items, runId){
  var box = document.getElementById('wfList'); box.innerHTML = '';
  if(!items || !items.length){ box.appendChild(make('p','empty','No workflows yet. Create one above and Clicker starts it on your PC.')); return; }
  items.slice().reverse().forEach(function(w){
    var card = make('div','card');
    var title = make('div');
    var dot = make('span','dot'); var st = String(w.status || 'paused');
    var color = st === 'active' ? (w.color || '#22d3ee') : (st === 'done' ? '#34d399' : (st === 'paused' ? '#fbbf24' : (st === 'blocked' ? '#fb7185' : '#94a3b8')));
    dot.style.background = color; dot.style.color = color;
    var stateText = st === 'active' ? (w.id === runId || w.running ? 'active - running this round' : 'active - in the queue') : (st === 'blocked' ? 'needs you' : st);
    title.appendChild(dot); title.appendChild(make('span','wfname', w.name || 'Workflow')); title.appendChild(make('span','state', stateText));
    card.appendChild(title);
    card.appendChild(make('small', '', 'Round ' + (w.round || 0) + (w.repo ? '  |  repo ' + w.repo : '') + (w.folder ? '  |  folder ' + w.folder : '')));
    card.appendChild(make('p', '', w.goal || ''));
    if(w.last_result) card.appendChild(make('small', '', 'Last result: ' + String(w.last_result).slice(0, 240)));
    var row = make('div','row');
    function btn(label, action, cls){ var b = make('button','btn' + (cls ? ' ' + cls : ''), label); b.type = 'button'; b.addEventListener('click', async function(){ if(action === 'delete' && !confirm('Delete this workflow?')) return; b.disabled = true; try{ var d = await post('/api/workflows/control', {id: w.id, action: action}); if(!d.ok) throw new Error(d.error || 'Problem'); msg.textContent = d.message || 'Done.'; await refresh(); }catch(e){ msg.textContent = 'Problem: ' + e.message; b.disabled = false; } }); return b; }
    if(st === 'active'){ row.appendChild(btn('Pause','pause','alt')); row.appendChild(btn('Stop','stop','alt')); }
    else { row.appendChild(btn(st === 'paused' ? 'Resume' : 'Run again','run')); }
    row.appendChild(btn('Delete','delete','danger'));
    card.appendChild(row); box.appendChild(card);
  });
}
async function refresh(){
  try{
    var r = await fetch('/api/workflows?code=' + encodeURIComponent(code));
    var d = await r.json(); if(!d.ok) throw new Error(d.error || 'Could not load workflows');
    running = d.running || ''; render(d.workflows || [], running);
  }catch(e){ msg.textContent = 'Workflows: ' + e.message; }
}
document.getElementById('wfAdd').addEventListener('click', async function(){
  var goal = document.getElementById('wfGoal').value.trim();
  if(!goal){ msg.textContent = 'Tell Clicker what the workflow should do first.'; return; }
  this.disabled = true; msg.textContent = 'Creating workflow...';
  try{
    var d = await post('/api/workflows/add', {goal: goal, name: document.getElementById('wfName').value.trim(), repo: document.getElementById('wfRepo').value.trim(), folder: document.getElementById('wfFolder').value.trim()});
    if(!d.ok) throw new Error(d.error || 'Could not create workflow');
    msg.textContent = 'Created workflow "' + d.workflow.name + '". It is active and takes its turn soon.';
    document.getElementById('wfGoal').value = ''; document.getElementById('wfName').value = ''; document.getElementById('wfRepo').value = ''; document.getElementById('wfFolder').value = '';
    await refresh();
  }catch(e){ msg.textContent = 'Problem: ' + e.message; }
  this.disabled = false;
});
render(initial, running);
setInterval(function(){ refresh(); }, 4500);
</script></body></html>"""
    return (page.replace("__ITEMS__", initial)
            .replace("__RUNNING__", str(running_id or "").replace('"', ""))
            .replace("__CODE__", quote(code, safe="")))


def _task_json(entry):
    return {
        "id": entry.get("id", ""), "text": entry.get("text", ""),
        "prompt": entry.get("prompt", "") or entry.get("text", ""),
        "due": entry.get("due", ""), "repeat": entry.get("repeat", "none"),
        "kind": entry.get("kind", "reminder"), "runs": int(entry.get("runs", 0) or 0),
        "last_run": entry.get("last_run", ""), "last_result": entry.get("last_result", ""),
    }


def get_mac():
    try:
        node = uuid.getnode()
        if (node >> 40) % 2:
            return ""
        return ":".join("%02X" % ((node >> shift) & 0xFF) for shift in range(40, -8, -8))
    except Exception:
        return ""


def find_openssl():
    found = shutil.which("openssl")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\Git\usr\bin\openssl.exe",
        r"C:\Program Files\Git\mingw64\bin\openssl.exe",
        r"C:\Program Files\Git\ucrt64\bin\openssl.exe",
        r"C:\Program Files\OpenSSL-Win64\bin\openssl.exe",
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def _short_path(path):
    """Give Windows 8.3 short path so openssl works inside folders with spaces."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(600)
        length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, 600)
        if length:
            return buf.value
    except Exception:
        pass
    return str(path)


def ensure_cert(ip, folder=None):
    """Make (or reuse) a self-signed certificate for this IP. Returns (cert_pem, key_pem) or None."""
    openssl = find_openssl()
    if not openssl:
        return None
    folder = folder or os.path.join(config_mod.data_dir(), "phone_cert")
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        return None
    cert = os.path.join(folder, "cert.pem")
    key = os.path.join(folder, "key.pem")
    info = os.path.join(folder, "info.json")
    try:
        with open(info, encoding="utf-8") as f:
            saved = json.load(f)
    except Exception:
        saved = {}
    if saved.get("ip") == ip and os.path.isfile(cert) and os.path.isfile(key):
        return cert, key
    san = "subjectAltName=IP:%s,IP:127.0.0.1,DNS:localhost" % ip
    cmd = [openssl, "req", "-x509", "-newkey", "rsa:2048", "-keyout", "key.pem", "-out", "cert.pem",
           "-days", "825", "-nodes", "-subj", "/CN=Clicker Remote", "-addext", san]
    work = tempfile.mkdtemp(prefix="clicker_cert_")
    try:
        try:
            res = subprocess.run(cmd, cwd=_short_path(work), capture_output=True, text=True, timeout=90,
                                 creationflags=CREATE_NO_WINDOW)
        except Exception:
            return None
        if res.returncode != 0:
            return None
        for name in ("cert.pem", "key.pem"):
            src = os.path.join(work, name)
            if not os.path.isfile(src):
                return None
            shutil.copyfile(src, os.path.join(folder, name))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    try:
        with open(info, "w", encoding="utf-8") as f:
            json.dump({"ip": ip}, f)
    except OSError:
        pass
    if not (os.path.isfile(cert) and os.path.isfile(key)):
        return None
    return cert, key


def icon_png(size=192):
    """Draw the Clicker app icon: a red and blue Jarvis-style arc reactor with a mouse cursor."""
    import math

    size = int(size)
    if size in _ICON_CACHE:
        return _ICON_CACHE[size]
    try:
        from PIL import Image, ImageChops, ImageDraw, ImageFilter
    except Exception:
        return b""
    S = max(512, min(1024, size * 4))
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / float(max(1, S - 1))
        gd.line([(0, y), (S, y)], fill=(int(7 + 22 * t), int(10 + 5 * t), int(30 - 8 * t), 255))
    round_mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(round_mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.23), fill=255)
    img.paste(grad, (0, 0), round_mask)
    cx = cy = S * 0.5
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for r, a in ((0.43, 70), (0.34, 105), (0.25, 130), (0.16, 175)):
        rr = r * S
        color = (239, 68, 68, a) if r >= 0.34 else (56, 189, 248, a)
        gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=color)
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.055))
    img.paste(glow, (0, 0), ImageChops.multiply(glow.split()[3], round_mask))
    d = ImageDraw.Draw(img)
    red = (239, 68, 68, 255)
    red_bright = (254, 202, 202, 255)
    blue = (56, 189, 248, 255)
    blue_bright = (186, 230, 253, 255)
    deep = (29, 78, 216, 255)
    white = (255, 255, 255, 255)

    def ring(r, color, width):
        rr = r * S
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=color, width=max(1, int(width * S)))

    ring(0.405, (239, 68, 68, 235), 0.016)
    rr = 0.335 * S
    w = max(2, int(0.050 * S))
    for i in range(12):
        start = i * 30 - 84
        if i % 2 == 0:
            arc_color = red_bright if i < 6 else red
        else:
            arc_color = blue_bright if i < 6 else blue
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr], start=start, end=start + 20,
              fill=arc_color, width=w)
    ring(0.245, blue_bright, 0.020)
    ring(0.158, (239, 68, 68, 210), 0.012)
    w_sp = max(2, int(0.022 * S))
    for i in range(8):
        ang = math.radians(i * 45 + 22.5)
        d.line([(cx + math.cos(ang) * 0.180 * S, cy + math.sin(ang) * 0.180 * S),
                (cx + math.cos(ang) * 0.245 * S, cy + math.sin(ang) * 0.245 * S)], fill=blue, width=w_sp)
    for r, col in ((0.155, deep), (0.150, blue), (0.105, blue_bright), (0.060, white)):
        rr = r * S
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)
    tx, ty = cx - 0.012 * S, cy - 0.018 * S
    for ang in (188, 214, 240):
        rad = math.radians(ang)
        d.line([(tx + math.cos(rad) * 0.135 * S, ty + math.sin(rad) * 0.135 * S),
                (tx + math.cos(rad) * 0.195 * S, ty + math.sin(rad) * 0.195 * S)], fill=white,
               width=max(2, int(0.022 * S)))
    rel = [(0, 0), (0, 0.30), (0.070, 0.235), (0.125, 0.345), (0.185, 0.320), (0.132, 0.212), (0.228, 0.212)]
    pts = [(tx + px * S, ty + py * S) for px, py in rel]
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).polygon([(x + 0.018 * S, y + 0.024 * S) for x, y in pts], fill=(0, 0, 0, 150))
    shadow = shadow.filter(ImageFilter.GaussianBlur(S * 0.012))
    img.paste(shadow, (0, 0), ImageChops.multiply(shadow.split()[3], round_mask))
    d = ImageDraw.Draw(img)
    d.polygon(pts, fill=(240, 253, 255, 255))
    d.line(pts + [pts[0]], fill=(2, 16, 30, 255), width=max(2, int(0.026 * S)), joint="curve")
    out = img.resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    data = buf.getvalue()
    _ICON_CACHE[size] = data
    return data


def manifest(accent=None):
    pal = accent or {}
    icons = [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}]
    if icon_png(192):
        icons = [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ] + icons
    return {
        "name": "Clicker Remote",
        "short_name": "Clicker",
        "description": "Talk to Clicker from your phone.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": pal.get("dark", "#030a14"),
        "theme_color": pal.get("dark", "#04121f"),
        "icons": icons,
    }


def synth_voice(text, voice_key, cfg):
    """Make MP3 bytes for one of the app voices (built-in, persona, or custom)."""
    from . import personas, voice as voice_mod
    edge_id, rate, pitch = personas.voice_settings(cfg, voice_key)
    if not edge_id:
        raise ValueError("This voice plays with the phone built-in speech.")
    return voice_mod.synthesize_edge_mp3(text, edge_id, rate, pitch, timeout=25)


def _hex_triplet(value):
    raw = str(value or "").strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        return None
    try:
        return tuple(int(raw[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def colorize_page(page, accent):
    """Recolor any Clicker web page to match the chosen Clicker accent color."""
    if not accent or not page:
        return page
    core = accent.get("core", "#22d3ee")
    bright = accent.get("bright", "#a5f3fc")
    ring = accent.get("ring", "#0e7490")
    dark = accent.get("dark", "#04121f")
    panel = accent.get("panel", "#0b1f33")
    edge = accent.get("edge", "#0b3a4f")
    core_rgb = _hex_triplet(core) or (34, 211, 238)
    panel_rgb = _hex_triplet(panel) or (11, 31, 51)
    dark_rgb = _hex_triplet(dark) or (3, 10, 20)
    replacements = (
        ("rgba(34,211,238,", "rgba(%d,%d,%d," % core_rgb),
        ("rgba(11,31,51,", "rgba(%d,%d,%d," % panel_rgb),
        ("rgba(8,27,46,", "rgba(%d,%d,%d," % panel_rgb),
        ("rgba(3,10,20,", "rgba(%d,%d,%d," % dark_rgb),
        ("rgba(2,10,20,", "rgba(%d,%d,%d," % dark_rgb),
        ("#22d3ee", core), ("#a5f3fc", bright), ("#7dd3fc", bright), ("#9fd8ea", bright),
        ("#0e7490", ring), ("#0891b2", ring), ("#04121f", dark), ("#030a14", dark),
        ("#081b2e", panel), ("#0b1f33", panel), ("#0b1020", dark),
        ("#0e4a63", ring), ("#0b3a4f", edge), ("#164e63", edge),
    )
    for old, new in replacements:
        page = page.replace(old, new)
    return page


def themed_page(secure_url, accent=None, cfg=None):
    """Phone page with the user's color applied, plus all color swatches."""
    from . import personas as personas_mod
    from . import theme as theme_mod
    cfg = cfg or {}
    if accent is None:
        accent = theme_mod.palette(cfg)
    page = colorize_page(PHONE_PAGE, accent)
    swatches = []
    for key, info in theme_mod.PALETTES.items():
        swatches.append('<button type="button" class="swatch" data-accent="%s" title="%s" style="background:%s;color:%s">%s</button>'
                        % (html.escape(key, quote=True), html.escape(info["label"], quote=True),
                           info["core"], info["dark"], html.escape(info["label"].split(" (")[0])))
    page = (page.replace("__THEME_OPTIONS__", "".join(swatches))
            .replace("__PERSONA_NAME__", html.escape(personas_mod.persona_name(cfg)))
            .replace("__SECURE_URL__", secure_url or ""))
    return page


PHONE_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#04121f">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Clicker">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" href="/icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/icon-192.png">
<title>Clicker Remote</title>
<style>
*{box-sizing:border-box}
html,body{margin:0;height:100%;font-family:'Segoe UI',system-ui,Arial,sans-serif;background:radial-gradient(circle at 50% -10%,#0e4a63 0,transparent 55%),radial-gradient(circle at 100% 100%,#0b3a4f 0,transparent 45%),#030a14;color:#e6fbff}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(239,68,68,.6)}100%{box-shadow:0 0 0 16px rgba(239,68,68,0)}}
@keyframes glow{0%,100%{box-shadow:0 0 8px #22d3ee}50%{box-shadow:0 0 18px #22d3ee}}
@keyframes bounce{0%,100%{height:5px}50%{height:20px}}
body{display:flex;flex-direction:column;height:100dvh;overscroll-behavior:none}
button,a,input{touch-action:manipulation}
header{padding:14px 16px 10px;display:flex;align-items:center;gap:10px;border-bottom:1px solid rgba(34,211,238,.22);padding-top:calc(14px + env(safe-area-inset-top))}
.dot{width:12px;height:12px;border-radius:50%;background:#22d3ee;box-shadow:0 0 12px #22d3ee;flex:0 0 auto;animation:glow 2.4s ease-in-out infinite}
header h1{font-size:18px;margin:0;font-weight:800;white-space:nowrap;letter-spacing:1px}
header small{color:#7dd3fc;margin-left:auto}
#secure{background:#14532d;color:#dcfce7;padding:9px 14px;font-size:13px;text-align:center}
#secure a{color:#fef08a;font-weight:700;text-decoration:underline}
#log{flex:1;overflow-y:auto;-webkit-overflow-scrolling:touch;padding:14px;display:flex;flex-direction:column;gap:10px}
.msg{max-width:86%;padding:11px 14px;border-radius:18px;line-height:1.45;font-size:15px;white-space:pre-wrap;word-wrap:break-word;word-break:break-word}
.me{align-self:flex-end;background:linear-gradient(135deg,#0e7490,#0891b2);border-bottom-right-radius:6px}
.bot{align-self:flex-start;background:rgba(8,27,46,.94);border:1px solid rgba(34,211,238,.28);border-bottom-left-radius:6px}
.work{align-self:flex-start;color:#7dd3fc;font-style:italic}
#chips{display:flex;gap:8px;overflow-x:auto;padding:8px 12px;scrollbar-width:none;-webkit-overflow-scrolling:touch}
#chips button{flex:0 0 auto;min-height:40px;background:rgba(11,31,51,.92);color:#d9f6fd;border:1px solid rgba(34,211,238,.24);border-radius:999px;padding:8px 14px;font-size:13px;cursor:pointer}
#chips button:active{background:#0e7490}
form{display:flex;gap:8px;padding:10px 12px calc(12px + env(safe-area-inset-bottom));border-top:1px solid rgba(34,211,238,.18);background:rgba(3,10,20,.78)}
#text{flex:1;min-width:0;background:#0b1f33;border:1px solid rgba(34,211,238,.3);color:#e6fbff;border-radius:999px;padding:12px 16px;font-size:16px;outline:none}
form button{border:0;border-radius:50%;width:48px;height:48px;font-size:17px;font-weight:700;cursor:pointer;flex:0 0 auto}
#send{background:linear-gradient(135deg,#0e7490,#22d3ee);color:#04121f}
#talk{background:radial-gradient(circle,#22d3ee 0,#0e7490 75%);color:#04121f;border:1px solid #a5f3fc;font-size:12px;font-weight:800;box-shadow:0 0 14px rgba(34,211,238,.55)}
#talk.on{background:radial-gradient(circle,#fca5a5 0,#dc2626 80%);color:#fff;border-color:#fecaca;animation:pulse 1.2s infinite}
.chiprow{display:flex;justify-content:space-between;align-items:center;padding:0 14px;color:#7dd3fc;font-size:12px}
.chiprow label{display:flex;align-items:center;gap:6px;min-height:32px}
.miniBtn{background:rgba(11,31,51,.92);color:#a5f3fc;border:1px solid rgba(34,211,238,.4);border-radius:999px;padding:6px 10px;font-size:12px;font-weight:800;cursor:pointer;min-height:30px}
.wave{display:flex;gap:4px;align-items:center;justify-content:center;height:26px;padding:2px 0;color:#22d3ee}
.wave[hidden]{display:none}
.wave i{display:block;width:3px;height:6px;background:linear-gradient(180deg,#a5f3fc,#22d3ee);border-radius:2px;animation:bounce .9s ease-in-out infinite}
.wave i:nth-child(2){animation-delay:.1s}.wave i:nth-child(3){animation-delay:.2s}.wave i:nth-child(4){animation-delay:.3s}.wave i:nth-child(5){animation-delay:.4s}.wave i:nth-child(6){animation-delay:.5s}.wave i:nth-child(7){animation-delay:.25s}
#callBtn{background:linear-gradient(135deg,#0e7490,#22d3ee);color:#04121f;border:0;border-radius:999px;padding:6px 14px;font-size:12px;font-weight:800;min-height:32px;cursor:pointer}
#callOverlay{position:fixed;inset:0;z-index:50;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;padding:24px;background:radial-gradient(circle at 50% 30%,#0e4a63 0,transparent 60%),#030a14;color:#e6fbff;text-align:center}
#callOverlay[hidden]{display:none}
#callOrb{width:min(56vw,220px);height:min(56vw,220px);max-height:34vh;background:transparent;cursor:pointer}
#callOverlay{padding-top:calc(18px + env(safe-area-inset-top));padding-bottom:calc(14px + env(safe-area-inset-bottom));overflow:auto}
#callState{font-size:15px;letter-spacing:1px;color:#a5f3fc;min-height:20px}
#callTime{font-size:26px;font-weight:800;letter-spacing:2px}
#callText{max-width:520px;font-size:15px;line-height:1.45;min-height:48px}
#hangBtn{background:radial-gradient(circle,#fca5a5,#dc2626);color:#fff;border:2px solid #fecaca;border-radius:999px;padding:12px 34px;font-size:16px;font-weight:800;cursor:pointer;animation:pulse 1.2s infinite}
.jarvisbar{display:flex;justify-content:center;padding:8px 12px 2px}
#jarvisBtn{display:flex;align-items:center;gap:10px;background:linear-gradient(135deg,#0e7490,#22d3ee);color:#04121f;border:1px solid #a5f3fc;border-radius:999px;padding:9px 20px 9px 10px;font-size:16px;font-weight:800;cursor:pointer;box-shadow:0 0 16px rgba(34,211,238,.45)}
#jarvisBtn small{font-size:11px;font-weight:600;opacity:.8;margin-left:2px}
.jorb{width:30px;height:30px;border-radius:50%;background:radial-gradient(circle,#fff 0,#a5f3fc 35%,#22d3ee 70%,#0e7490 100%);box-shadow:0 0 10px #22d3ee;display:inline-block;flex:0 0 auto}
.jorb.av-hexagon{clip-path:polygon(25% 4%,75% 4%,100% 50%,75% 96%,25% 96%,0 50%)}
.jorb.av-diamond{clip-path:polygon(50% 0,100% 50%,50% 100%,0 50%)}
.jorb.av-star{clip-path:polygon(50% 0,61% 35%,98% 35%,68% 57%,79% 91%,50% 70%,21% 91%,32% 57%,2% 35%,39% 35%)}
.jorb.av-shield{clip-path:polygon(50% 0,94% 14%,90% 62%,50% 100%,10% 62%,6% 14%)}
.jorb.av-robot{border-radius:7px;clip-path:polygon(12% 0,88% 0,100% 12%,100% 88%,88% 100%,12% 100%,0 88%,0 12%)}
.panel input{width:100%;box-sizing:border-box;background:#0b1f33;border:1px solid rgba(34,211,238,.4);color:#e6fbff;border-radius:12px;padding:10px 12px;font-size:14px;margin:4px 0}
.panel{position:fixed;inset:0;z-index:75;background:rgba(2,10,20,.97);padding:18px;overflow:auto;color:#e6fbff}
.jscreen{position:fixed;inset:0;z-index:65;display:flex;flex-direction:column;background:radial-gradient(circle at 50% 18%,#0e4a63 0,transparent 55%),#030a14;color:#e6fbff;padding:calc(8px + env(safe-area-inset-top)) 12px calc(8px + env(safe-area-inset-bottom));gap:6px;height:100dvh;max-height:100dvh;overflow:hidden}
.jscreen[hidden]{display:none}
.jshead{display:flex;align-items:center;gap:10px;flex:0 0 auto}
.jshead h2{margin:0;font-size:19px;letter-spacing:2px;color:#22d3ee}
.jshead small{color:#7dd3fc;margin-right:auto}
.jshead button{border:1px solid rgba(34,211,238,.4);background:rgba(11,31,51,.92);color:#d9f6fd;border-radius:999px;padding:7px 12px;font-size:13px;font-weight:700;cursor:pointer}
.jstage{flex:0 0 auto;display:flex;flex-direction:column;align-items:center;gap:2px}
.jcanvas{display:block;width:min(48vw,190px);height:min(48vw,190px);max-height:30vh;flex:0 0 auto;touch-action:manipulation;cursor:pointer}
#jsOrb{width:min(54vw,210px);height:min(54vw,210px);max-height:31vh}
.jshint{font-size:11px;color:#7dd3fc;text-align:center;min-height:14px}
#jsState{text-align:center;color:#a5f3fc;font-weight:700;font-size:14px;min-height:18px}
#jsLog{flex:1 1 auto;min-height:56px;overflow-y:auto;display:flex;flex-direction:column;gap:8px;padding:8px;background:rgba(8,27,46,.72);border:1px solid rgba(34,211,238,.28);border-radius:16px}
#jsLog .msg{max-width:92%}
.jsinput{display:flex;gap:6px;align-items:flex-end;flex:0 0 auto}
.jsinput textarea{flex:1;min-width:0;min-height:56px;max-height:132px;resize:none;background:#0b1f33;border:1px solid rgba(34,211,238,.35);color:#e6fbff;border-radius:16px;padding:10px 12px;font-family:inherit;font-size:16px;line-height:1.35;outline:none}
.jsbtns{display:flex;flex-direction:column;gap:4px;flex:0 0 auto}
.jsinput button{border:0;border-radius:14px;min-width:62px;height:34px;font-weight:800;font-size:12px;cursor:pointer;background:linear-gradient(135deg,#0e7490,#22d3ee);color:#04121f;flex:0 0 auto;padding:0 9px}
.jsinput button.alt{background:#0b1f33;color:#d9f6fd;border:1px solid rgba(34,211,238,.45)}
.jsinput button.on{background:#fde68a;color:#04121f;border-color:#fff}
.jsrow{display:flex;flex-wrap:wrap;gap:5px;justify-content:center;flex:0 0 auto}
.jsrow button{border:1px solid rgba(34,211,238,.4);background:rgba(11,31,51,.92);color:#d9f6fd;border-radius:999px;padding:7px 11px;font-size:12px;font-weight:700;cursor:pointer}
.panel[hidden]{display:none}
.panel h2{color:#22d3ee;margin:4px 0 8px}.panel h3{color:#a5f3fc;margin:16px 0 6px;font-size:16px}
.panel p{color:#a5f3fc;line-height:1.45;font-size:14px}
.panel select,.panel input{width:100%;background:#0b1f33;color:#e6fbff;border:1px solid rgba(34,211,238,.4);border-radius:12px;padding:11px;font-size:15px;margin:6px 0}
.panel label{display:block;color:#7dd3fc;font-size:13px;margin-top:6px}
.panel button{border:0;border-radius:999px;padding:10px 16px;font-size:14px;font-weight:800;cursor:pointer;margin:4px 6px 4px 0;background:linear-gradient(135deg,#0e7490,#22d3ee);color:#04121f}
.panel button.alt{background:#0b1f33;color:#e6fbff;border:1px solid rgba(34,211,238,.45)}
.swatches{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
.swatch{border:1px solid #a5f3fc !important;border-radius:10px !important;padding:9px 11px !important;font-size:12px !important;font-weight:800;cursor:pointer;text-shadow:0 1px 2px rgba(0,0,0,.55)}
#voiceMsg,#colorMsg,#anywhereStatus,#projectsMsg{color:#fde68a;font-size:13px;min-height:18px;margin-top:6px}
.pcard{background:#0b1f33;border:1px solid rgba(34,211,238,.32);border-radius:14px;padding:12px;margin:8px 0}
.pcard b{display:block;color:#e6fbff;font-size:15px}.pcard small{display:block;color:#7dd3fc;font-size:12px;margin-top:2px;word-break:break-all}
.prow{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}
.panel a.pbtn{display:inline-block;background:linear-gradient(135deg,#0e7490,#22d3ee);color:#04121f;border-radius:999px;padding:9px 14px;font-size:13px;font-weight:800;text-decoration:none;margin:4px 6px 4px 0}
#anywhereLink{word-break:break-all;background:#0b1f33;border:1px solid rgba(34,211,238,.4);border-radius:12px;padding:11px;margin:8px 0;color:#e6fbff;font-size:14px}
</style>
</head>
<body>
<header><span class="dot" id="dot"></span><h1>Clicker Remote</h1><small id="who">connecting...</small></header>
<div class="jarvisbar"><button id="jarvisBtn" type="button"><span class="jorb"></span>Jarvis <small>tap and talk</small></button></div>
<div id="wave" class="wave" hidden><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
<div id="log"></div>
<div class="chiprow"><span>Quick actions</span><span style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><button id="callBtn" type="button">Call Jarvis</button><button id="notesBtn" type="button" class="miniBtn">Notes</button><button id="avatarBtn" type="button" class="miniBtn">Avatar</button><button id="voiceBtn" type="button" class="miniBtn">Voices</button><button id="colorBtn" type="button" class="miniBtn">Colors</button><button id="anywhereBtn" type="button" class="miniBtn">Anywhere</button><button id="modeBtn" type="button" class="miniBtn">Mode</button><label><input type="checkbox" id="speak" checked> Speak</label></span></div>
<div id="chips">
<button data-say="Give me my daily briefing. Use daily_briefing. If you need my city for weather, ask me once, then remember it.">Brief me</button>
<button data-say="Help me plan my day. Ask me what I need to do, then make a simple plan and set reminders for the important things.">Plan my day</button>
<button data-say="Help me organize my week and schedule my tasks: ask me what matters, make a simple plan, then add the reminders and scheduled tasks for me.">Organize my week</button>
<button data-say="What is on my schedule and reminders today?">My schedule</button>
<button data-say="Show me my workflows and what each one is doing. Use the workflow tool to list them, then tell me the next step for the ones that need me.">My workflows</button>
<button data-say="Help me plan my stream schedule for this week and set reminders before each stream.">Stream schedule</button>
<button data-say="Where did I leave off on my projects? Check what you remember and tell me the next step.">Where did I leave off?</button>
<button data-say="Brainstorm 3 game ideas with me: ask me two quick questions, then pitch 3 fun concepts and help me pick one.">Brainstorm a game</button>
<button data-say="Vibe code a fun little game from this idea: a neon cat that dashes across rooftops. Pick the best kind, build it, test it, share it, and tell me the link.">Vibe code</button>
<button data-say="Stream check: tell me who I am as a streamer, be honest about my popularity, and give me a 7-day plan to grow.">Stream check</button>
<button data-say="Take a screenshot and tell me what is on my PC screen.">Screenshot</button>
<button data-say="Improve my latest game: make the levels better, polish the art, test it, and share it again.">Improve game</button>
<button id="wake">Wake PC help</button>
<button id="installApp">Install Android app</button>
<button id="gamesBtn">My games</button>
<button id="projectsBtn">My projects</button>
<button id="makeGameBtn">Make a game</button>
<button id="phoneControlBtn">Phone control</button>
<button id="organizeBtn">Organize phone</button>
<button id="scheduleBtn">Schedule tasks</button>
<button id="workflowsBtn">Workflows</button>
<button id="stopBtn">Stop</button>
</div>
<div id="phoneCtl" hidden style="position:fixed;inset:0;z-index:60;background:rgba(2,10,20,.96);padding:18px;overflow:auto;color:#e6fbff">
  <h2 style="color:#22d3ee;margin:4px 0 8px">Phone organizer &amp; control</h2>
  <p id="pcNote" style="color:#a5f3fc">Open any app on your phone, including games from Google Play, check storage and battery, jump to phone settings, open app info to clear cache or uninstall, and let Jarvis read the screen and tap buttons.</p>
  <div id="pcStats" style="color:#a5f3fc;font-size:13px;margin:6px 0">Tap to refresh phone info.</div>
  <div id="pcStatus" style="color:#fde68a;margin:8px 0"></div>
  <div style="background:#0b1f33;border:1px solid rgba(34,211,238,.3);border-radius:12px;padding:8px;margin:8px 0">
    <label for="pcMyNumber" style="font-size:12px;color:#7dd3fc">My phone number (so Jarvis can call you)</label>
    <div style="display:flex;gap:6px;align-items:center"><input id="pcMyNumber" placeholder="+1 555 123 4567" inputmode="tel" style="flex:1;margin:4px 0"><button id="pcSaveNumber" type="button">Save</button></div>
    <div id="pcNumberMsg" style="font-size:12px;color:#fde68a"></div>
  </div>
  <div style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0">
    <button id="pcOrganize" type="button">Ask Jarvis to organize my phone</button>
    <button id="pcSchedule" type="button">Schedule tasks</button>
    <button id="pcClose" type="button">Close</button>
  </div>
  <h3 style="color:#a5f3fc;font-size:15px;margin:10px 0 4px">Phone settings shortcuts</h3>
  <div id="pcPanels" style="display:flex;flex-wrap:wrap;gap:6px;margin:6px 0"></div>
  <div style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0">
    <button id="pcAccess" type="button">1. Turn on phone control</button>
    <button id="pcOverlay" type="button">2. Allow floating bubble</button>
    <button id="pcShow" type="button">3. Show floating bubble</button>
  </div>
  <p style="color:#7dd3fc;font-size:13px">Only the Clicker Android app can control other apps. Chrome on the phone cannot. Android needs Accessibility and Display over other apps permissions. Android asks you to confirm an uninstall. Some games block automation or need a human player; Clicker cannot make payments or earn rewards, or bypass locks.</p>
  <h3 style="color:#a5f3fc;font-size:15px;margin:10px 0 4px">Apps on this phone</h3>
  <input id="pcSearch" placeholder="Search apps..." maxlength="40">
  <div id="pcApps"></div>
</div>
<div id="avatarPanel" class="panel" hidden>
  <h2>Avatar shape</h2>
  <p>Pick the shape for Jarvis on your PC desktop pet, this phone page and the Android app. It is saved for your PC and phone.</p>
  <div id="avatarChoices" class="swatches"></div>
  <div id="avatarMsg" style="color:#fde68a;font-size:13px;min-height:18px;margin-top:6px"></div>
  <button id="avatarClose" type="button" class="alt">Close</button>
</div>
<div id="notesPanel" class="panel" hidden>
  <h2>Notes, meetings &amp; missed calls</h2>
  <p>Save notes, add meetings to your schedule and bring missed calls from this phone into Jarvis. They show up in your daily briefing and on the PC panel.</p>
  <input id="noteText" placeholder="Write a quick note or information you want Jarvis to keep" maxlength="1000">
  <button id="noteAdd" type="button">Save note</button>
  <button id="missedSync" type="button" class="alt">Sync missed calls</button>
  <button id="missedSeen" type="button" class="alt">Mark calls seen</button>
  <div id="notesMsg" style="color:#fde68a;font-size:13px;min-height:18px;margin-top:6px"></div>
  <h3>Your notes</h3>
  <div id="notesList"></div>
  <h3>Add a meeting or event</h3>
  <input id="evTitle" placeholder="Title, like Dentist appointment" maxlength="160">
  <input id="evStart" placeholder="Start: 2026-12-19 14:30">
  <input id="evEnd" placeholder="End (optional): 2026-12-19 15:00">
  <input id="evPlace" placeholder="Place (optional)" maxlength="120">
  <button id="evAdd" type="button">Add to schedule</button>
  <h3>Today and upcoming schedule</h3>
  <div id="notesEvents"></div>
  <button id="notesClose" type="button" class="alt">Close</button>
</div>
<div id="voicePanel" class="panel" hidden>
  <h2>Voice Studio</h2>
  <p>All free neural voices are here, including Siri-style, Gemini-style and Google Assistant-style voices. Pick one for Jarvis and the phone, tap Preview to hear it, or make your own voice with a base voice, speed and pitch. These are original neural voices with a similar style, not Apple, Google or Gemini voices.</p>
  <h3>Assistant style</h3>
  <label>Assistant</label>
  <select id="assistantSelect"></select>
  <button id="assistantSave" type="button">Use this assistant style</button>
  <div id="assistantMsg"></div>
  <h3>Voice</h3>
  <select id="voiceSelect"></select>
  <div><button id="voiceSave" type="button">Use this voice</button><button id="voicePreview" type="button" class="alt">Preview</button><button id="voiceClose" type="button" class="alt">Close</button></div>
  <div id="voiceMsg"></div>
  <h3>Phone built-in voices</h3>
  <p>Use a real voice already on your phone, offline. Android may list Google speech voices. Safari on iPhone may list Siri voices when iOS offers them to the browser. If your phone does not offer a voice, it does not show here.</p>
  <label>Voice on this phone</label>
  <select id="deviceVoiceSelect"><option value="">Default phone voice</option></select>
  <button id="deviceVoiceSave" type="button">Use phone built-in voice</button>
  <div id="deviceVoiceMsg"></div>
  <h3>Create your own voice</h3>
  <input id="cvName" placeholder="Voice name, like Deep Jarvis" maxlength="40">
  <label>Base voice</label><select id="cvBase"></select>
  <label>Speed (0.5 slow to 1.5 fast)</label><input id="cvRate" type="number" min="0.5" max="1.5" step="0.05" value="1">
  <label>Pitch (-20 deep to 20 high)</label><input id="cvPitch" type="number" min="-20" max="20" step="1" value="0">
  <button id="cvCreate" type="button">Create voice</button>
  <p>Tip: the free online voice list needs internet on the PC. Pick "Phone built-in voice" to use the voices already on your phone.</p>
</div>
<div id="colorPanel" class="panel" hidden>
  <h2>Colors</h2>
  <p>Pick any color for Clicker on your PC and on this phone page. The whole app changes color.</p>
  <div id="swatches" class="swatches">__THEME_OPTIONS__</div>
  <label>Or type your own color</label>
  <input id="customColor" placeholder="#ff8800" maxlength="7">
  <div><button id="applyColor" type="button">Use my color</button><button id="colorClose" type="button" class="alt">Close</button></div>
  <div id="colorMsg"></div>
</div>
<div id="anywherePanel" class="panel" hidden>
  <h2>Call from anywhere</h2>
  <p>Open a private HTTPS link to this PC so Jarvis works on mobile data, not only on your home Wi-Fi. Your PC must stay on with Clicker open and internet. The link changes each time you start it. Your code still protects it.</p>
  <div id="anywhereStatus">Checking...</div>
  <div id="anywhereLink"></div>
  <div><button id="anywhereStart" type="button">Start anywhere link</button><button id="anywhereCopy" type="button" class="alt">Copy link</button><button id="anywhereStop" type="button" class="alt">Stop</button><button id="anywhereClose" type="button" class="alt">Close</button></div>
  <p>First time: Clicker gets a free tunnel helper (about 60 MB, one time). Then open the anywhere link on your phone, even on mobile data. On iPhone use Safari Share > Add to Home Screen to install it. Tap Jarvis to call from anywhere. Tap Stop to close the public link.</p>
</div>
<div id="projectsPanel" class="panel" hidden>
  <h2>My projects and GitHub install</h2>
  <p>Ask Jarvis to work on your project from anywhere. Pick a web project or game below and publish it to your own GitHub with GitHub Pages, so you can install it on your phone from anywhere. It needs a public GitHub repo and GitHub login on the PC.</p>
  <label>Repo name (optional, empty uses the project name)</label>
  <input id="pubRepo" placeholder="yourname/my-game or my-game" maxlength="100">
  <div id="projectsMsg"></div>
  <div id="projectsList"></div>
  <h3>Open a finished GitHub Pages link</h3>
  <label>Repo (owner/name or GitHub link)</label>
  <input id="repoName" placeholder="yourname/my-game" maxlength="200">
  <div><button id="repoOpen" type="button">Open install link</button><button id="projectsClose" type="button" class="alt">Close</button></div>
  <p>A public repo with GitHub Pages turned on opens at https://yourname.github.io/repo/ . On Android Chrome tap Install app or Add to Home screen; on iPhone Safari tap Share > Add to Home screen.</p>
</div>
<div id="modePanel" class="panel" hidden>
  <h2>Assistant mode</h2>
  <p>Uncensored mode lets Jarvis answer adult, rude, edgy or dark requests with fewer refusals. The AI provider still has its own filter: for the least filtered help, use the Ollama uncensored provider on your PC (free, offline). Clicker still keeps hard safety limits: no minors, no serious harm to real people, no malware or real private data.</p>
  <label style="display:flex;align-items:center;gap:8px;color:#e6fbff;font-size:15px"><input type="checkbox" id="uncensoredChk" style="width:auto;margin:0"> Uncensored mode (adult, direct answers)</label>
  <div id="modeStatus"></div>
  <div><button id="modeSave" type="button">Save mode</button><button id="modeClose" type="button" class="alt">Close</button></div>
  <p>To change the AI provider, use AI model in Jarvis or AI Accounts in Clicker Settings on your PC. Uncensored mode cannot remove a provider's own filter or bypass Android permissions.</p>
</div>
<div id="jarvisScreen" class="jscreen" hidden>
  <div class="jshead"><h2>J A R V I S</h2><small id="jsWho">tap the character to talk</small><button id="jsCloseBtn" type="button">Close</button></div>
  <div class="jstage"><canvas id="jsOrb" class="jcanvas" width="260" height="260" aria-label="Jarvis character"></canvas>
  <div id="jsState">Ready</div><div id="jsHint" class="jshint">Tap the character or Talk to speak. Speak anytime to interrupt Jarvis. This page controls your PC.</div></div>
  <div id="jsLog"></div>
  <div class="jsinput"><textarea id="jsInput" rows="2" placeholder="Type to Jarvis... (Shift+Enter for a new line)" autocomplete="off" enterkeyhint="send"></textarea><div class="jsbtns"><button id="jsSendBtn" type="button">Send</button><button id="jsTalkBtn" type="button">Talk</button><button id="jsConvoBtn" type="button" class="alt">Hands-free: Off</button></div></div>
  <div class="jsrow"><button id="jsVoiceBtn" type="button">Voice</button><button id="jsPcBtn" type="button">Control PC</button><button id="jsSettingsBtn" type="button">Settings</button><button id="jsAiBtn" type="button">AI model</button><button id="jsAgentsBtn" type="button">Agents</button><button id="jsSuggestBtn" type="button">Suggestions</button><button id="jsCallBtn" type="button">Call Jarvis</button><button id="jsStopBtn" type="button">Stop</button></div>
</div>
<div id="jaSettingsPanel" class="panel" hidden>
  <h2>Jarvis settings</h2>
  <p>Change how Jarvis acts on your PC. These are the same controls as Clicker Settings on the PC.</p>
  <label>Action mode</label>
  <select id="jaMode"><option value="drive">Drive (real mouse and keyboard)</option><option value="guide">Guide (explain and point only)</option><option value="dry_run">Dry-run (plan only, no actions)</option><option value="background">Background (act without moving the pointer)</option></select>
  <label>Action speed</label>
  <select id="jaSpeed"><option value="deliberate">Deliberate (slower, easy to follow)</option><option value="balanced">Balanced</option><option value="fast">Fast</option></select>
  <label style="display:flex;align-items:center;gap:8px;color:#e6fbff;font-size:15px"><input type="checkbox" id="jaSafety" style="width:auto;margin:0"> Ask before risky actions (safety gate)</label>
  <label for="jaVoice">Jarvis voice model (PC and phone)</label>
  <select id="jaVoice"></select>
  <div><button id="jaSaveVoice" type="button">Save voice</button><button id="jaManageVoices" type="button" class="alt">Manage and preview voices</button></div>
  <div id="jaVoiceMsg"></div>
  <p>Guide and Dry-run never click or type. The safety gate asks before deleting files, running commands, sending mail, payment pages and credentials.</p>
  <div id="jaSettingsMsg"></div>
  <div><button id="jaSettingsSave" type="button">Save settings</button><button id="jaSettingsClose" type="button" class="alt">Close</button></div>
</div>
<div id="jaAiPanel" class="panel" hidden>
  <h2>AI accounts and models</h2>
  <p>Sign in to ChatGPT and to Google Gemini on your PC. Both sign-ins stay saved. Pick a model here to use the same model on your PC and this phone.</p>
  <div id="jaAiNow"></div>
  <label>Account / provider</label>
  <select id="jaAiProvider"></select>
  <div id="jaAiStatus"></div>
  <label>Model (good picks are marked)</label>
  <select id="jaAiModel"></select>
  <div><button id="jaAiApply" type="button">Use this model on PC and phone</button><button id="jaAiPhonePick" type="button" class="alt">Use good phone model</button><button id="jaAiPcPick" type="button" class="alt">Use good PC model</button></div>
  <div><button id="jaAiSignChatGPT" type="button" class="alt">Sign in with ChatGPT on PC</button><button id="jaAiSignGemini" type="button" class="alt">Sign in with Google on PC</button><button id="jaAiRefresh" type="button" class="alt">Refresh accounts</button></div>
  <label>Gemini API key (optional, if you do not use Gemini CLI)</label>
  <input id="jaAiKey" type="password" placeholder="Google AI Studio key" autocomplete="off">
  <div><button id="jaAiSaveKey" type="button" class="alt">Save Gemini key</button></div>
  <div id="jaAiMsg"></div>
  <div><button id="jaAiClose" type="button" class="alt">Close</button></div>
</div>
<div id="jsPcPanel" class="panel" hidden>
  <h2>Control your PC from this phone</h2>
  <p>This page runs Jarvis on your PC. Ask anything below, or type in Jarvis. It can open apps on your PC, move the mouse and type, make and open games, take screenshots, read files and lock your PC.</p>
  <div id="jsPcRow" style="display:flex;flex-wrap:wrap;gap:8px">
    <button type="button" data-pc="Take a screenshot of my PC screen and tell me what you see.">PC screenshot</button>
    <button type="button" data-pc="Open Notepad on my PC.">Open Notepad</button>
    <button type="button" data-pc="Make me a game on my PC and open it to play.">Make a game</button>
    <button type="button" data-pc="Show me my games on my PC.">My games</button>
    <button type="button" data-pc="Lock my PC.">Lock PC</button>
    <button type="button" data-pc="Check my PC status: battery, storage and open windows.">PC status</button>
  </div>
  <p>You can also say: play a game, open Chrome, type this text, take a screenshot, or ask Jarvis to build a project.</p>
  <div><button id="jsPcClose" type="button" class="alt">Close</button></div>
</div>
<div id="jaAgentsPanel" class="panel" hidden>
  <h2>Named agents</h2>
  <p>Each agent has its own instructions, memory, history and folder on your PC. Create one, ask it, or save a fact for it.</p>
  <label>New agent name</label><input id="jaAgentName" placeholder="Example: Nova" maxlength="80">
  <label>Role (optional)</label><input id="jaAgentRole" placeholder="writer, coder, planner..." maxlength="120">
  <label>Instructions</label><input id="jaAgentInstructions" placeholder="Be clear and use my notes." maxlength="800">
  <button id="jaAgentCreate" type="button">Create agent</button>
  <div id="jaAgentsMsg"></div>
  <h3>Your agents</h3>
  <div id="jaAgentsList"></div>
  <div><button id="jaAgentsClose" type="button" class="alt">Close</button></div>
</div>
<div id="jsSuggestPanel" class="panel" hidden>
  <h2>Suggestions</h2>
  <p>Jarvis suggests things from today's schedule, reminders, missed calls and recent notes. Pick Do it, Adjust or Dismiss.</p>
  <div id="jsSuggestMsg"></div>
  <div id="jsSuggestList"></div>
  <div><button id="jsSuggestRefresh" type="button">Refresh</button><button id="jsSuggestReset" type="button" class="alt">Reset</button><button id="jsSuggestClose" type="button" class="alt">Close</button></div>
</div>
<div id="callOverlay" hidden>
  <canvas id="callOrb" class="jcanvas callcanvas" width="260" height="260" aria-label="Jarvis call character"></canvas>
  <div id="callTitle" style="font-size:20px;font-weight:800;letter-spacing:1px">__PERSONA_NAME__</div>
  <div id="callState">Calling...</div>
  <div id="callTime">00:00</div>
  <div id="callText"></div>
  <button id="hangBtn" type="button">Hang up</button>
  <div style="font-size:12px;color:#7dd3fc">Free voice call over your Wi-Fi. Not a phone number.</div>
</div>
<form id="form">
<input id="text" placeholder="Ask Clicker anything..." autocomplete="off" autocapitalize="sentences" enterkeyhint="send">
<button type="button" id="talk" title="Talk">Talk</button>
<button type="submit" id="send">Send</button>
</form>
<script>
(function(){
const $ = (id) => document.getElementById(id);
const SECURE = "__SECURE_URL__";
const log = $('log');
const wave = $('wave');
function waveOn(on){ wave.hidden = !on; }
if (location.protocol === 'http:' && SECURE) {
  const bar = document.createElement('div');
  bar.id = 'secure';
  bar.appendChild(document.createTextNode('Voice and app install need the secure link. '));
  const a = document.createElement('a');
  a.href = SECURE; a.textContent = 'Open secure link';
  bar.appendChild(a);
  document.body.insertBefore(bar, $('log'));
}
if ('serviceWorker' in navigator && location.protocol === 'https:') {
  navigator.serviceWorker.register('/sw.js').catch(()=>{});
}
let code = new URLSearchParams(location.search).get('code') || localStorage.getItem('clickerCode') || '';
function askCode(){
  if(!code){ code = prompt('Enter the Clicker code shown on your PC:') || ''; }
  code = code.trim().toUpperCase();
  if(code) localStorage.setItem('clickerCode', code);
  return code;
}
askCode();
function add(cls, text){ const d=document.createElement('div'); d.className='msg '+cls; d.textContent=text; log.appendChild(d); log.scrollTop=log.scrollHeight; return d; }
add('bot', 'Hi! I am Clicker. Type or tap Talk to chat with me from your phone. Ask me to code, build a game, brainstorm, or check your stream.');
async function api(path, body){
  const res = await fetch(path, {method: 'POST', headers: {'Content-Type':'application/json','X-Clicker-Code': code}, body: JSON.stringify(Object.assign({code: code}, body || {}))});
  if(res.status === 403){ code=''; localStorage.removeItem('clickerCode'); askCode(); throw new Error('Wrong code. Check the Clicker window on your PC.'); }
  const data = await res.json();
  if(!data.ok) throw new Error(data.error || 'Something went wrong.');
  return data;
}
const Android = window.ClickerAndroid || null;
let personaName = "__PERSONA_NAME__";
let heardCb = null, listenEndCb = null, listenErrCb = null, spokeCb = null, rec = null, speakGen = 0;
let selectedVoice = 'auto', ttsAudio = null, ttsUrl = null, voiceData = [], voiceBuiltin = [];
window.clickerHeard = (t)=>{ const cb=heardCb; heardCb=null; listenEndCb=null; listenErrCb=null; if(cb) cb(t||''); };
window.clickerListenStopped = ()=>{ heardCb=null; const cb=listenEndCb; listenEndCb=null; listenErrCb=null; if(cb) cb(); };
window.clickerListenError = (m)=>{ heardCb=null; listenEndCb=null; const cb=listenErrCb; listenErrCb=null; if(cb) cb(m||'Mic problem'); };
window.clickerSpokeDone = ()=>{ const cb=spokeCb; spokeCb=null; if(cb) cb(); };
function canListen(){ return !!Android || !!(window.SpeechRecognition || window.webkitSpeechRecognition); }
function cleanupAudio(){
  if(ttsAudio){ try{ ttsAudio.pause(); }catch(e){} ttsAudio = null; }
  if(ttsUrl){ try{ URL.revokeObjectURL(ttsUrl); }catch(e){} ttsUrl = null; }
}
function deviceVoiceName(){ try{ return localStorage.getItem('clickerDeviceVoice') || ''; }catch(e){ return ''; } }
function fillDeviceVoices(){
  const sel = $('deviceVoiceSelect'); if(!sel) return;
  let list = [];
  if(Android && Android.listDeviceVoices){ try{ list = JSON.parse(Android.listDeviceVoices()) || []; }catch(e){ list = []; } }
  else if('speechSynthesis' in window){ try{ list = (speechSynthesis.getVoices() || []).map(function(v){ return {name: v.name, locale: v.lang || ''}; }); }catch(e){ list = []; } }
  sel.innerHTML = '';
  const def = document.createElement('option'); def.value = ''; def.textContent = 'Default phone voice'; sel.appendChild(def);
  list.forEach(function(v){ if(!v || !v.name) return; const o = document.createElement('option'); o.value = v.name; o.textContent = v.name + (v.locale ? ' (' + v.locale + ')' : ''); sel.appendChild(o); });
  sel.value = deviceVoiceName();
  const msg = $('deviceVoiceMsg');
  if(msg) msg.textContent = list.length ? (list.length + ' phone voices found.') : 'No extra built-in voices found. Use Android with a speech engine, or Safari on iPhone.';
}
function nativeSpeak(text, finish){
  const wanted = deviceVoiceName();
  if(Android){
    spokeCb = finish;
    try{ if(wanted && Android.speakWithVoice) Android.speakWithVoice(text, wanted); else Android.speak(text); }catch(e){ spokeCb=null; finish(); }
    return;
  }
  if(!('speechSynthesis' in window)){ finish(); return; }
  try{
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text); u.rate = 1.05;
    if(wanted && speechSynthesis.getVoices){
      const voices = speechSynthesis.getVoices() || [];
      let hit = voices.find(function(v){ return v.name === wanted; });
      if(!hit) hit = voices.find(function(v){ return v.name.toLowerCase().indexOf(wanted.toLowerCase()) >= 0; });
      if(hit) u.voice = hit;
    }
    u.onend = finish; u.onerror = finish; speechSynthesis.speak(u);
  }catch(e){ finish(); }
}
let speakingText = '', speakingActive = false;
let liveCb = null, liveStopCb = null, liveRec = null, liveWanted = false;
let bargeActive = false, bargeHeard = '', bargeTimer = null, bargeSawSpeech = false;
function setSpeaking(on, text){ speakingActive = !!on; if(text !== undefined) speakingText = String(text || ''); }
function cleanWords(text){ return String(text || '').toLowerCase().replace(/[^a-z0-9'\s]/g, ' ').split(/\s+/).filter(Boolean); }
function isStopPhrase(text){ return /^(?:stop|stop jarvis|stop clicker|cancel|abort|wait|quiet|be quiet|enough|never mind)$/i.test(String(text || '').trim()); }
function echoOfJarvis(text){
  if(!speakingActive) return false;
  const words = cleanWords(text);
  if(!words.length) return true;
  const jarvis = cleanWords(speakingText);
  if(!jarvis.length) return false;
  let inside = 0;
  words.forEach(function(w){ if(jarvis.indexOf(w) >= 0) inside++; });
  return inside / words.length >= 0.65;
}
function speakNative(text, done, voiceOverride){
  if(!String(text || '').trim()){ if(done) done(); return; }
  const gen = ++speakGen;
  setSpeaking(true, text);
  const finish = ()=>{ if(gen === speakGen){ setSpeaking(false, ''); if(done) done(); } };
  const v = voiceOverride || selectedVoice || 'auto';
  if(v === 'device' || !code){ nativeSpeak(text, finish); return; }
  if(Android && (v === 'auto' || v === 'device')){ nativeSpeak(text, finish); return; }
  cleanupAudio();
  let nativeStarted = false;
  const fallback = ()=>{ if(gen !== speakGen || nativeStarted) return; nativeStarted = true; cleanupAudio(); nativeSpeak(text, finish); };
  const fallbackTimer = setTimeout(function(){ if(gen === speakGen && !ttsAudio) fallback(); }, 1100);
  fetch('/api/tts', {method:'POST', headers:{'Content-Type':'application/json','X-Clicker-Code':code}, body: JSON.stringify({code: code, text: text, voice: v})})
    .then(function(r){ if(!r.ok) throw new Error('tts'); return r.blob(); })
    .then(function(blob){
      clearTimeout(fallbackTimer);
      if(gen !== speakGen || nativeStarted){ return; }
      ttsUrl = URL.createObjectURL(blob);
      const a = new Audio(ttsUrl); ttsAudio = a;
      a.onended = function(){ if(gen === speakGen){ cleanupAudio(); finish(); } };
      a.onerror = function(){ if(gen !== speakGen) return; cleanupAudio(); nativeStarted = true; nativeSpeak(text, finish); };
      const pr = a.play();
      if(pr && pr.catch){ pr.catch(function(){ if(gen !== speakGen) return; cleanupAudio(); nativeStarted = true; nativeSpeak(text, finish); }); }
    })
    .catch(function(){ clearTimeout(fallbackTimer); if(gen === speakGen && !nativeStarted){ nativeStarted = true; nativeSpeak(text, finish); } });
}
function stopSpeaking(){ speakGen++; spokeCb=null; setSpeaking(false, ''); cleanupAudio(); if(Android){ try{ Android.stopSpeak(); }catch(e){} } if('speechSynthesis' in window){ try{ speechSynthesis.cancel(); }catch(e){} } }
function speak(text, done){
  if(!$('speak').checked){ waveOn(false); if(done) done(); return; }
  waveOn(true);
  speakNative(text, ()=>{ waveOn(false); if(done) done(); });
}
function speakNow(text, done, voiceOverride){ speakNative(text, ()=>{ if(done) done(); }, voiceOverride); }
function listenOnce(onText, onEnd, onError){
  heardCb = onText ? (t)=>{ listenEndCb=null; onText(t); } : null;
  listenEndCb = onEnd || null;
  listenErrCb = onError || null;
  if(Android){ try{ Android.listen(); }catch(e){ listenEndCb=null; if(onError) onError('Mic problem'); } return; }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if(!SR){ listenEndCb=null; if(onError) onError('Voice input is not available in this browser. Type your message instead. Chrome on Android supports Talk over the secure link.'); return; }
  if(!window.isSecureContext){ listenEndCb=null; if(onError) onError('Voice needs the secure link. Tap "Open secure link" at the top, accept the warning once, then tap Talk again.'); return; }
  rec = new SR(); rec.lang = 'en-GB'; rec.interimResults = false; rec.maxAlternatives = 1;
  rec.onstart = ()=>{};
  rec.onend = ()=>{ const cb=listenEndCb; listenEndCb=null; if(cb) cb(); };
  rec.onerror = (e)=>{
    if(e.error === 'not-allowed' || e.error === 'service-not-allowed'){ window.clickerListenError('Mic permission was blocked. Allow the microphone for this page in Chrome, then try again.'); }
    else if(e.error === 'network'){ window.clickerListenError('The phone speech service could not be reached. Check internet, or type instead.'); }
    else if(e.error !== 'aborted' && e.error !== 'no-speech'){ window.clickerListenError('Mic problem: ' + e.error); }
  };
  rec.onresult = (e)=>{ const t = e.results[0][0].transcript; const cb=heardCb; heardCb=null; if(cb) cb(t); };
  try{ rec.start(); }catch(e){ window.clickerListenStopped(); }
}
function stopListening(){ heardCb=null; listenEndCb=null; if(Android){ try{ Android.stopListen(); }catch(e){} } if(rec){ try{ rec.stop(); }catch(e){} } }
window.clickerLivePartial = function(text){ if(liveCb) liveCb(String(text || ''), false); };
window.clickerLiveHeard = function(text){ if(liveCb){ const cb=liveCb; liveCb=null; liveWanted=false; cb(String(text || ''), true); } };
window.clickerLiveStopped = function(){ liveWanted=false; liveCb=null; const cb=liveStopCb; liveStopCb=null; if(cb) cb(); };
function startLiveListen(onSpeech, onStop){
  stopLiveListen();
  liveCb = onSpeech || null; liveStopCb = onStop || null; liveWanted = true;
  if(Android && Android.listenLive){ try{ Android.listenLive(); return; }catch(e){} }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if(!SR || !window.isSecureContext){
    liveWanted=false; liveStopCb=null; liveCb=null;
    return;
  }
  liveRec = new SR(); liveRec.lang = 'en-GB'; liveRec.continuous = true; liveRec.interimResults = true; liveRec.maxAlternatives = 1;
  let lastFinal = '';
  liveRec.onstart = ()=>{};
  liveRec.onresult = function(e){
    if(!liveCb) return;
    let finalText = '', partial = '';
    for(let i = 0; i < e.results.length; i++){ const r = e.results[i]; if(r.isFinal) finalText += r[0].transcript + ' '; else partial += r[0].transcript + ' '; }
    const allText = (finalText + partial).trim();
    if(partial.trim() && !finalText) liveCb(allText, false);
    if(finalText.trim() && finalText.trim() !== lastFinal){
      lastFinal = finalText.trim();
      const cb = liveCb; liveCb = null; liveWanted = false;
      try{ liveRec.stop(); }catch(err){}
      if(cb) cb(lastFinal, true);
    }
  };
  liveRec.onerror = function(e){
    if(e.error === 'not-allowed' || e.error === 'service-not-allowed' || e.error === 'audio-capture'){
      if(liveCb){ const cb = liveStopCb; liveCb=null; liveWanted=false; liveStopCb=null; if(cb) cb(); }
    }
  };
  liveRec.onend = function(){
    liveRec = null;
    if(liveWanted && liveCb){ const cb=liveCb, st=liveStopCb; setTimeout(function(){ if(liveWanted && liveCb === cb) startLiveListen(cb, st); }, 250); return; }
    if(liveStopCb){ const cb=liveStopCb; liveStopCb=null; liveCb=null; cb(); }
  };
  try{ liveRec.start(); }catch(e){ setTimeout(function(){ if(liveWanted && liveCb) startLiveListen(liveCb, liveStopCb); }, 300); }
}
function stopLiveListen(){
  liveWanted = false; liveCb = null; liveStopCb = null;
  if(Android && Android.stopLiveListen){ try{ Android.stopLiveListen(); }catch(e){} }
  if(liveRec){ const r = liveRec; liveRec = null; try{ r.onend = null; r.stop(); }catch(e){} }
}
function finishBarge(){
  bargeActive = false; bargeSawSpeech = false; bargeHeard = '';
  if(bargeTimer){ clearTimeout(bargeTimer); bargeTimer = null; }
  stopLiveListen();
}
function startBarge(onInterrupt){
  if(bargeActive) return;
  bargeActive = true; bargeSawSpeech = false; bargeHeard = '';
  if(bargeTimer){ clearTimeout(bargeTimer); bargeTimer = null; }
  const stopAndSend = (kind, text)=>{ finishBarge(); if(onInterrupt) onInterrupt(kind, text); };
  function begin(){
    if(!bargeActive) return;
    startLiveListen(function(text, isFinal){
      if(!bargeActive) return;
      text = String(text || '').trim();
      if(!text) return;
      if(!bargeSawSpeech){
        if(isStopPhrase(text)){ stopSpeaking(); stopAndSend('__stop__', text); return; }
        if(speakingActive && echoOfJarvis(text)){
          if(isFinal){ setTimeout(function(){ if(bargeActive && !bargeSawSpeech) begin(); }, 120); }
          return;
        }
        const words = cleanWords(text);
        if(!isFinal && words.length < 2) return;
        bargeSawSpeech = true; bargeHeard = text;
        stopSpeaking();
        if(onInterrupt) onInterrupt('__barge__', text);
      } else if(text.length >= bargeHeard.length){
        bargeHeard = text;
      }
      if(isFinal){ stopAndSend('__speech__', bargeHeard); return; }
      if(bargeTimer) clearTimeout(bargeTimer);
      bargeTimer = setTimeout(function(){ if(!bargeActive) return; const t = bargeHeard; stopAndSend('__speech__', t); }, 900);
    }, function(){
      if(!bargeActive) return;
      if(bargeSawSpeech && bargeHeard){ const t = bargeHeard; stopAndSend('__speech__', t); }
      else if(speakingActive){ setTimeout(function(){ if(bargeActive && !bargeSawSpeech) begin(); }, 150); }
      else { finishBarge(); }
    });
  }
  begin();
}
function stopBarge(){ finishBarge(); }
async function waitNotBusy(ms){
  const end = Date.now() + (ms || 1200);
  while(Date.now() < end){
    try{ const r = await fetch('/api/status?code=' + encodeURIComponent(code)); const d = await r.json(); if(d && d.ok && !d.busy) return; }catch(e){}
    await new Promise(function(res){ setTimeout(res, 120); });
  }
}
async function askServer(text, interrupt){
  if(!code) askCode();
  if(interrupt){ try{ await api('/api/stop', {}); }catch(e){} await waitNotBusy(1600); }
  return api('/api/ask', {text: text});
}
let sending = false, sendSeq = 0, jarvisConvo = false, jarvisTurn = 0;
function updateConvoBtn(){
  const b = $('jsConvoBtn'), t = $('jsTalkBtn');
  if(b){ b.textContent = 'Hands-free: ' + (jarvisConvo ? 'On' : 'Off'); b.className = jarvisConvo ? 'on' : 'alt'; }
  if(t){ t.textContent = jarvisConvo ? 'Stop' : 'Talk'; t.className = jarvisConvo ? 'on' : 'alt'; }
}
function jarvisListenOnce(){
  if(!jarvisConvo || $('jarvisScreen').hidden) return;
  stopBarge();
  const token = ++jarvisTurn; const seq = sendSeq;
  jsSetState('listening'); waveOn(true);
  listenOnce(
    function(text){
      if(token !== jarvisTurn) return;
      text = String(text || '').trim();
      if(!text){ if(jarvisConvo) setTimeout(jarvisListenOnce, 300); return; }
      send(text, {fromJarvis: true, interrupt: true});
    },
    function(){
      if(token !== jarvisTurn) return;
      if(jarvisConvo && !$('jarvisScreen').hidden && jsStateName === 'listening'){ setTimeout(jarvisListenOnce, 350); }
      else if(jsStateName === 'listening'){ jsSetState('ready'); waveOn(false); }
    },
    function(err){
      if(token !== jarvisTurn) return;
      jarvisConvo = false; updateConvoBtn(); jsSetState('ready'); waveOn(false);
      jsAdd('work', 'Mic problem: ' + err);
    }
  );
}
function jarvisInterrupt(kind, text){
  if($('jarvisScreen').hidden) return;
  if(kind === '__stop__'){
    jarvisTurn++;
    if(jarvisConvo) jarvisListenOnce(); else jsSetState('ready');
    return;
  }
  if(kind === '__barge__'){ jsSetState('listening'); waveOn(true); return; }
  if(kind === '__speech__'){ jarvisTurn++; send(String(text || '').trim(), {fromJarvis: true, interrupt: true}); return; }
}
function jarvisReply(reply){
  const seq = sendSeq;
  jsSetState('speaking'); waveOn(true);
  speakNow(reply, function(){
    if(seq !== sendSeq) return;
    waveOn(false);
    if(jarvisConvo && !$('jarvisScreen').hidden){ jarvisTurn++; jarvisListenOnce(); }
    else jsSetState('ready');
  });
  if(jarvisConvo && !$('jarvisScreen').hidden){
    startBarge(function(kind, text){ if(seq === sendSeq) jarvisInterrupt(kind, text); });
  }
  const speakMs = Math.min(30000, 1400 + String(reply || '').length * 55);
  setTimeout(function(){ if(seq === sendSeq && !jarvisConvo && jsStateName === 'speaking'){ jsSetState('ready'); waveOn(false); } }, speakMs);
}
function setJarvisConvo(on, forceListen){
  on = !!on;
  if(on === jarvisConvo && !forceListen){ updateConvoBtn(); return; }
  jarvisConvo = on; updateConvoBtn();
  if(on){
    stopBarge(); stopListening(); stopSpeaking(); sendSeq++;
    jarvisTurn++; jarvisListenOnce();
  } else {
    jarvisTurn++; stopBarge(); stopListening(); stopSpeaking(); waveOn(false); jsSetState('ready');
  }
}
async function send(text, options){
  text = (text || '').trim();
  if(!text) return;
  options = options || {};
  const isJarvis = !!options.fromJarvis || !$('jarvisScreen').hidden;
  const seq = ++sendSeq;
  const interrupt = !!options.interrupt || (isJarvis && jarvisConvo);
  if(isJarvis){ stopBarge(); jarvisTurn++; stopListening(); stopSpeaking(); jsSetState('thinking'); }
  add('me', text); jsAdd('me', text);
  const work = add('work', 'Clicker is thinking...');
  const jwork = jsAdd('work', 'Clicker is thinking...');
  if(!isJarvis) waveOn(true);
  sending = true;
  try{
    const data = await askServer(text, interrupt);
    work.remove(); if(jwork) jwork.remove();
    if(seq !== sendSeq) return;
    add('bot', data.reply); jsAdd('bot', data.reply);
    if(isJarvis){ jarvisReply(data.reply); }
    else {
      jsSetState('speaking'); waveOn(true);
      const speakMs = Math.min(30000, 1800 + String(data.reply || '').length * 55);
      setTimeout(function(){ if(seq === sendSeq && jsStateName === 'speaking') jsSetState('ready'); }, speakMs);
      speak(data.reply);
    }
  }catch(err){
    work.remove(); if(jwork) jwork.remove();
    if(seq !== sendSeq) return;
    waveOn(false);
    add('bot', 'Problem: ' + err.message); jsAdd('bot', 'Problem: ' + err.message);
    jsSetState('ready');
  }finally{ if(seq === sendSeq) sending = false; }
}
$('form').addEventListener('submit', (e)=>{ e.preventDefault(); const t=$('text').value; $('text').value=''; send(t); });
document.querySelectorAll('#chips button[data-say]').forEach(b=> b.addEventListener('click', ()=> send(b.getAttribute('data-say'))));
$('stopBtn').addEventListener('click', async ()=>{ try{ await api('/api/stop', {}); add('bot','Stopped.'); }catch(e){ add('bot','Problem: '+e.message); } });
$('installApp').addEventListener('click', ()=>{
  if(!code) askCode();
  location.href = '/app.apk?code=' + encodeURIComponent(code);
});
$('gamesBtn').addEventListener('click', ()=>{
  if(!code) askCode();
  location.href = '/games?code=' + encodeURIComponent(code);
});
$('makeGameBtn').addEventListener('click', ()=>{
  if(!code) askCode();
  location.href = '/games?code=' + encodeURIComponent(code) + '&make=1';
});
$('scheduleBtn').addEventListener('click', ()=>{
  if(!code) askCode();
  location.href = '/schedule?code=' + encodeURIComponent(code);
});
$('workflowsBtn').addEventListener('click', ()=>{
  if(!code) askCode();
  location.href = '/workflows?code=' + encodeURIComponent(code);
});
const pcPanelDefs = [['wifi','Wi-Fi'],['bluetooth','Bluetooth'],['data','Mobile data'],['storage','Storage'],['battery','Battery'],['apps','Apps'],['sound','Sound'],['display','Display'],['notifications','Notifications'],['location','Location'],['security','Security'],['accessibility','Accessibility'],['settings','All settings']];
let pcAppsCache = [];
function pcRenderPanels(){
  const holder = $('pcPanels');
  if(holder.dataset.ready) return;
  holder.dataset.ready = '1';
  pcPanelDefs.forEach(function(def){
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = def[1];
    b.style.cssText = 'margin:4px 6px 4px 0;padding:8px 12px;border-radius:12px;border:1px solid #22d3ee;background:#0b1f33;color:#e6fbff;font-size:13px';
    b.addEventListener('click', function(){ if(Android && Android.openPhonePanel){ try{ Android.openPhonePanel(def[0]); }catch(e){} } else { add('bot', 'Phone settings shortcuts need the Clicker Android app.'); } });
    holder.appendChild(b);
  });
}
function renderPcApps(){
  const box = $('pcApps');
  box.innerHTML = '';
  const q = ($('pcSearch').value || '').trim().toLowerCase();
  const apps = pcAppsCache.filter(function(a){ return !q || String(a.name || '').toLowerCase().indexOf(q) >= 0 || String(a.package || '').toLowerCase().indexOf(q) >= 0; }).slice(0, 100);
  if(!apps.length){ box.innerHTML = '<p style="color:#7dd3fc;font-size:13px">No apps match.</p>'; return; }
  apps.forEach(function(a){
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid rgba(34,211,238,.15)';
    const name = document.createElement('span');
    name.textContent = a.name; name.style.cssText = 'flex:1;color:#e6fbff;font-size:14px';
    const open = document.createElement('button');
    open.type = 'button'; open.textContent = 'Open';
    open.style.cssText = 'padding:6px 10px;border-radius:10px;border:1px solid #22d3ee;background:#0e7490;color:#fff;font-size:12px';
    open.addEventListener('click', function(){ try{ Android.openApp(a.package); }catch(e){ add('bot', 'Could not open that app.'); } });
    const info = document.createElement('button');
    info.type = 'button'; info.textContent = 'App info';
    info.style.cssText = 'padding:6px 10px;border-radius:10px;border:1px solid #22d3ee;background:#0b1f33;color:#e6fbff;font-size:12px';
    info.addEventListener('click', function(){ if(Android.openAppInfo){ try{ Android.openAppInfo(a.package); }catch(e){} } });
    row.appendChild(name); row.appendChild(open); row.appendChild(info); box.appendChild(row);
  });
}
function pcRefresh(){
  const status = $('pcStatus'), note = $('pcNote'), stats = $('pcStats'), box = $('pcApps');
  pcRenderPanels();
  if(!Android || !Android.phoneControlInfo){
    note.textContent = 'Phone organizer works inside the Clicker Android app. Tap Install Android app, open Clicker.apk, then paste your phone link.';
    status.textContent = ''; box.innerHTML = ''; stats.textContent = '';
    return;
  }
  let info = {};
  try{ info = JSON.parse(Android.phoneControlInfo()); }catch(e){}
  note.textContent = 'Check phone info, open settings shortcuts, open apps, and let Jarvis read the screen and tap buttons.';
  status.textContent = (info.enabled ? 'Phone control: ON. ' : 'Phone control: OFF. ') + (info.overlay ? 'Floating bubble: allowed.' : 'Floating bubble: not allowed yet.');
  stats.textContent = '';
  if(Android.phoneStats){
    try{
      const s = JSON.parse(Android.phoneStats());
      if(s && !s.error){ stats.textContent = 'Battery ' + (s.battery >= 0 ? s.battery + '%' : '?') + (s.charging ? ' (charging)' : '') + '  |  Storage ' + s.free_gb + ' GB free of ' + s.total_gb + ' GB  |  ' + s.apps + ' apps  |  ' + s.model + '  |  Android ' + s.android; }
    }catch(e){}
  }
  if(Android.getMyNumber && $('pcMyNumber') && !$('pcMyNumber').value){ try{ $('pcMyNumber').value = Android.getMyNumber() || ''; }catch(e){} }
  box.innerHTML = '';
  if(!info.enabled){ return; }
  try{ pcAppsCache = JSON.parse(Android.listApps()); }catch(e){ pcAppsCache = []; }
  renderPcApps();
}
$('phoneControlBtn').addEventListener('click', ()=>{ $('phoneCtl').hidden = false; pcRefresh(); });
$('organizeBtn').addEventListener('click', ()=>{ $('phoneCtl').hidden = false; pcRefresh(); });
$('pcClose').addEventListener('click', ()=>{ $('phoneCtl').hidden = true; });
$('pcSearch').addEventListener('input', renderPcApps);
$('pcOrganize').addEventListener('click', ()=>{ $('phoneCtl').hidden = true; send('Help me organize my phone. Use phone_assistant to check my phone stats and apps, then guide me and do it step by step. Start with storage and apps.'); });
$('pcSchedule').addEventListener('click', ()=>{ if(!code) askCode(); location.href = '/schedule?code=' + encodeURIComponent(code); });
$('pcAccess').addEventListener('click', ()=>{ if(Android && Android.openPhoneControlSettings) Android.openPhoneControlSettings(); });
$('pcOverlay').addEventListener('click', ()=>{ if(Android && Android.openOverlaySettings) Android.openOverlaySettings(); });
$('pcShow').addEventListener('click', ()=>{
  if(!Android || !Android.showPhoneBubble){ add('bot', 'Phone control needs the Clicker Android app. Tap Install Android app, open Clicker.apk, then paste your phone link.'); return; }
  let r = 'shown';
  try{ r = Android.showPhoneBubble(); }catch(e){}
  if(r === 'overlay'){ add('bot', 'Allow Display over other apps for Clicker, then tap Show floating bubble again.'); }
  pcRefresh();
});
$('pcSaveNumber').addEventListener('click', function(){
  const num = ($('pcMyNumber').value || '').trim();
  if(!Android || !Android.setMyNumber){ $('pcNumberMsg').textContent = 'Saving your number needs the Clicker Android app.'; return; }
  try{ $('pcNumberMsg').textContent = Android.setMyNumber(num); }catch(e){ $('pcNumberMsg').textContent = 'Could not save your number.'; }
});
document.addEventListener('visibilitychange', ()=>{ if(!$('phoneCtl').hidden) pcRefresh(); });

const avatarShapes = ['orb','hexagon','diamond','star','shield','robot'];
function applyAvatar(shape){
  shape = String(shape || 'orb').toLowerCase();
  if(avatarShapes.indexOf(shape) < 0) shape = 'orb';
  currentAvatar = shape;
  document.querySelectorAll('.jorb').forEach(function(el){
    avatarShapes.forEach(function(s){ el.classList.remove('av-' + s); });
    if(shape !== 'orb') el.classList.add('av-' + shape);
  });
}
function renderAvatarChoices(){
  const holder = $('avatarChoices'); if(!holder) return;
  holder.innerHTML = '';
  avatarShapes.forEach(function(shape){
    const b = document.createElement('button'); b.type = 'button'; b.className = 'swatch';
    b.textContent = shape.charAt(0).toUpperCase() + shape.slice(1);
    b.addEventListener('click', async function(){
      try{
        const d = await api('/api/avatar', {avatar: shape});
        if(d && d.ok){ applyAvatar(d.avatar || shape); $('avatarMsg').textContent = 'Avatar changed to ' + shape + ' on your PC and phone.'; }
      }catch(e){ $('avatarMsg').textContent = 'Problem: ' + e.message; }
    });
    holder.appendChild(b);
  });
}
$('avatarBtn').addEventListener('click', function(){ $('avatarPanel').hidden = false; renderAvatarChoices(); if(!code) askCode(); });
$('avatarClose').addEventListener('click', function(){ $('avatarPanel').hidden = true; });

function notebookCard(text, meta, onDelete){
  const card = document.createElement('div'); card.className = 'pcard';
  const b = document.createElement('b'); b.textContent = text; b.style.whiteSpace = 'pre-wrap'; card.appendChild(b);
  const small = document.createElement('small'); small.textContent = meta || ''; card.appendChild(small);
  if(onDelete){
    const row = document.createElement('div'); row.className = 'prow';
    const del = document.createElement('button'); del.type = 'button'; del.className = 'alt'; del.textContent = 'Delete';
    del.addEventListener('click', onDelete); row.appendChild(del); card.appendChild(row);
  }
  return card;
}
async function loadNotebook(){
  const notesBox = $('notesList'), evBox = $('notesEvents');
  if(!notesBox || !evBox) return;
  notesBox.textContent = 'Loading...'; evBox.textContent = '';
  try{
    const d = await api('/api/notebook', {});
    if(!d || !d.ok) throw new Error((d && d.error) || 'Could not load notes.');
    notesBox.innerHTML = ''; evBox.innerHTML = '';
    const missed = d.missed || [];
    const missedIds = {}; missed.forEach(function(n){ missedIds[n.id] = true; });
    const rest = (d.notes || []).filter(function(n){ return !missedIds[n.id]; });
    if(!missed.length && !rest.length){ notesBox.innerHTML = '<p style="color:#7dd3fc;font-size:13px">No notes yet. Write one above.</p>'; }
    missed.forEach(function(n){
      const card = notebookCard(n.text + (n.seen ? '' : '  [NEW]'), (n.when || '') + '  Missed call', async function(){
        try{ await api('/api/notes/delete', {id: n.id}); loadNotebook(); }catch(e){}
      });
      notesBox.appendChild(card);
    });
    rest.forEach(function(n){
      const card = notebookCard(n.text, (n.when || '') + (n.source ? '  ' + n.source : ''), async function(){
        try{ await api('/api/notes/delete', {id: n.id}); loadNotebook(); }catch(e){}
      });
      notesBox.appendChild(card);
    });
    if(!(d.events || []).length){ evBox.innerHTML = '<p style="color:#7dd3fc;font-size:13px">No meetings or events yet.</p>'; }
    (d.events || []).forEach(function(ev){
      const meta = ev.start + (ev.end ? ' to ' + ev.end.slice(11) : '') + (ev.location ? '  @ ' + ev.location : '');
      const card = notebookCard(ev.title, meta, async function(){
        try{ await api('/api/events/delete', {id: ev.id}); loadNotebook(); }catch(e){}
      });
      evBox.appendChild(card);
    });
    $('notesMsg').textContent = (d.unseen ? d.unseen + ' new missed call(s) waiting. ' : '') + 'Notes and schedule are saved on your PC.';
  }catch(e){ notesBox.textContent = 'Problem: ' + e.message; }
}
$('notesBtn').addEventListener('click', function(){ $('notesPanel').hidden = false; if(!code) askCode(); loadNotebook(); });
$('notesClose').addEventListener('click', function(){ $('notesPanel').hidden = true; });
$('noteAdd').addEventListener('click', async function(){
  const text = ($('noteText').value || '').trim();
  if(!text){ $('notesMsg').textContent = 'Write a note first.'; return; }
  try{ const d = await api('/api/notes/add', {text: text}); if(!d.ok) throw new Error(d.error || 'Could not save note.'); $('noteText').value = ''; $('notesMsg').textContent = 'Note saved.'; loadNotebook(); }
  catch(e){ $('notesMsg').textContent = 'Problem: ' + e.message; }
});
$('evAdd').addEventListener('click', async function(){
  const title = ($('evTitle').value || '').trim(), start = ($('evStart').value || '').trim();
  const end = ($('evEnd').value || '').trim(), location = ($('evPlace').value || '').trim();
  if(!title || !start){ $('notesMsg').textContent = 'Add a title and a start time like 2026-12-19 14:30.'; return; }
  try{ const d = await api('/api/events/add', {title: title, start: start, end: end, location: location}); if(!d.ok) throw new Error(d.error || 'Could not add event.'); $('evTitle').value = ''; $('evStart').value = ''; $('evEnd').value = ''; $('evPlace').value = ''; $('notesMsg').textContent = 'Event added to your schedule.'; loadNotebook(); }
  catch(e){ $('notesMsg').textContent = 'Problem: ' + e.message; }
});
$('missedSync').addEventListener('click', async function(){
  if(!Android || !Android.missedCalls){ $('notesMsg').textContent = 'Missed call sync works in the Clicker Android app. Open Clicker.apk and allow Phone permission.'; return; }
  try{
    const raw = JSON.parse(Android.missedCalls() || '{}') || {};
    if(raw.permission === false){ $('notesMsg').textContent = 'Allow Phone permission for Clicker, then tap Sync missed calls again.'; return; }
    const calls = raw.calls || (Array.isArray(raw) ? raw : []);
    if(!calls.length){ $('notesMsg').textContent = 'No missed calls found in the last 7 days.'; loadNotebook(); return; }
    const d = await api('/api/missed/sync', {calls: calls});
    if(!d.ok) throw new Error(d.error || 'Could not save missed calls.');
    $('notesMsg').textContent = 'Added ' + d.added + ' new missed call(s) to your notes.';
    loadNotebook();
  }catch(e){ $('notesMsg').textContent = 'Problem: ' + e.message; }
});
$('missedSeen').addEventListener('click', async function(){
  try{ const d = await api('/api/missed/seen', {}); $('notesMsg').textContent = 'Marked ' + (d.marked || 0) + ' missed call(s) as seen.'; loadNotebook(); }
  catch(e){ $('notesMsg').textContent = 'Problem: ' + e.message; }
});

let deviceId = '';
try{
  deviceId = localStorage.getItem('clickerDeviceId') || '';
  if(!deviceId){ deviceId = 'dev-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8); localStorage.setItem('clickerDeviceId', deviceId); }
}catch(e){ deviceId = 'dev-' + Date.now().toString(36); }
async function sendDeviceStatus(){
  if(!code) return;
  let stats = {};
  if(Android && Android.phoneStats){ try{ stats = JSON.parse(Android.phoneStats()) || {}; }catch(e){ stats = {}; } }
  const isTablet = Math.min(window.screen.width || 0, window.screen.height || 0) >= 600;
  const payload = { device_id: deviceId, name: stats.model || (isTablet ? 'Tablet' : 'Phone'), kind: isTablet ? 'tablet' : 'phone', platform: stats.android ? ('Android ' + stats.android) : 'Browser', data: { battery: stats.battery, charging: stats.charging, storage_free_gb: stats.free_gb, storage_total_gb: stats.total_gb, apps: stats.apps, model: stats.model } };
  try{ await api('/api/device/status', payload); }catch(e){}
}
setInterval(sendDeviceStatus, 60000);
setTimeout(sendDeviceStatus, 1500);

async function loadMode(){
  if(!code) return;
  try{
    const r = await fetch('/api/mode?code=' + encodeURIComponent(code));
    const d = await r.json();
    if(d.ok){ $('uncensoredChk').checked = !!d.uncensored; $('modeStatus').textContent = d.uncensored ? 'Uncensored mode is ON. Provider filters can still refuse some things.' : 'Uncensored mode is off.'; }
  }catch(e){ $('modeStatus').textContent = 'Could not read the mode.'; }
}
$('modeBtn').addEventListener('click', function(){ $('modePanel').hidden = false; if(!code) askCode(); loadMode(); });
$('modeClose').addEventListener('click', function(){ $('modePanel').hidden = true; });
$('modeSave').addEventListener('click', async function(){
  try{
    const d = await api('/api/mode', {uncensored: !!$('uncensoredChk').checked});
    $('modeStatus').textContent = d.message || (d.uncensored ? 'Uncensored mode saved: ON.' : 'Uncensored mode saved: off.');
  }catch(e){ $('modeStatus').textContent = 'Problem: ' + e.message; }
});

function phoneFindApp(name){
  const q = String(name || '').trim().toLowerCase();
  if(!q) return null;
  let apps = [];
  try{ apps = JSON.parse(Android.listApps()); }catch(e){ apps = []; }
  let hit = apps.find(function(a){ return String(a.package || '').toLowerCase() === q; });
  if(!hit) hit = apps.find(function(a){ return String(a.name || '').toLowerCase() === q; });
  if(!hit) hit = apps.find(function(a){ return String(a.name || '').toLowerCase().indexOf(q) >= 0; });
  return hit || null;
}
async function runPhoneCommand(action, p){
  if(!Android) return 'This action needs the Clicker Android app.';
  if(action === 'status' || action === 'info'){ return Android.phoneControlInfo ? Android.phoneControlInfo() : 'Phone control is not available.'; }
  if(action === 'stats'){ return Android.phoneStats ? Android.phoneStats() : 'Phone stats are not available in this app version. Update Clicker.apk.'; }
  if(action === 'list_apps'){ let apps=[]; try{ apps = JSON.parse(Android.listApps()); }catch(e){} return apps.map(function(a){ return a.name + ' (' + a.package + ')'; }).join('\n'); }
  if(action === 'open_app'){
    const a = phoneFindApp(p.app || p.name || p.text);
    if(!a) return 'No app found with that name.';
    return Android.openApp(a.package) ? 'Opened ' + a.name + '.' : 'Could not open ' + a.name + '.';
  }
  if(action === 'app_info'){
    const a = phoneFindApp(p.app || p.name || p.text);
    if(!a) return 'No app found with that name.';
    return (Android.openAppInfo && Android.openAppInfo(a.package)) ? 'Opened Android app info for ' + a.name + '. You can clear cache, clear data or uninstall there.' : 'App info is not available.';
  }
  if(action === 'uninstall'){
    const a = phoneFindApp(p.app || p.name || p.text);
    if(!a) return 'No app found with that name.';
    return (Android.uninstallApp && Android.uninstallApp(a.package)) ? 'Opened the Android uninstall screen for ' + a.name + '. The user must confirm on the phone.' : 'Uninstall is not available.';
  }
  if(action === 'open_settings'){
    const panel = String(p.panel || 'settings').trim().toLowerCase();
    if(!Android.openPhonePanel) return 'Open the phone Settings app manually. Update Clicker.apk for one-tap settings.';
    return Android.openPhonePanel(panel) ? 'Opened phone settings: ' + panel + '.' : 'Could not open phone settings.';
  }
  if(action === 'read_screen'){ return Android.readScreen ? Android.readScreen() : 'Reading the screen needs phone control in Clicker.apk.'; }
  if(action === 'tap'){ return Android.tap(Number(p.x) || 0, Number(p.y) || 0) ? 'Tapped.' : 'Could not tap. Turn on Phone control in Accessibility.'; }
  if(action === 'swipe'){ return Android.swipe(Number(p.x1) || 0, Number(p.y1) || 0, Number(p.x2) || 0, Number(p.y2) || 0, Number(p.ms) || 400) ? 'Swiped.' : 'Could not swipe. Turn on Phone control in Accessibility.'; }
  if(action === 'back'){ return Android.phoneBack() ? 'Went back on the phone.' : 'Could not go back.'; }
  if(action === 'home'){ return Android.phoneHome() ? 'Went to the phone home screen.' : 'Could not go home.'; }
  if(action === 'recents'){ return Android.phoneRecents ? (Android.phoneRecents() ? 'Opened recent apps.' : 'Could not open recent apps.') : 'Recents need the updated Clicker.apk.'; }
  if(action === 'notifications'){ return Android.phoneNotifications ? (Android.phoneNotifications() ? 'Opened the notification shade.' : 'Could not open notifications.') : 'Notifications need the updated Clicker.apk.'; }
  if(action === 'quick_settings'){ return Android.phoneQuickSettings ? (Android.phoneQuickSettings() ? 'Opened quick settings.' : 'Could not open quick settings.') : 'Quick settings need the updated Clicker.apk.'; }
  if(action === 'call' || action === 'dial' || action === 'phone_call'){
    const target = String(p.target || p.name || p.text || '').trim();
    if(!target) return 'Say who to call, a contact name or a phone number.';
    return Android.callNumber ? Android.callNumber(target) : 'Phone calling needs the updated Clicker.apk. Update Clicker.apk and try again.';
  }
  return 'Unknown phone action: ' + action;
}
let phoneCmdBusy = false;
async function phonePoll(){
  if(!Android || !code || phoneCmdBusy) return;
  try{
    const r = await fetch('/api/phone/next?code=' + encodeURIComponent(code));
    const d = await r.json();
    if(!d.ok || !d.command) return;
    phoneCmdBusy = true;
    const c = d.command;
    let out = '';
    try{ out = await runPhoneCommand(c.action, c.params || {}); }catch(e){ out = 'Problem: ' + (e.message || e); }
    try{ await api('/api/phone/done', {id: c.id, result: String(out)}); }catch(e){}
    phoneCmdBusy = false;
    if(!$('phoneCtl').hidden) pcRefresh();
  }catch(e){ phoneCmdBusy = false; }
}
setInterval(phonePoll, 1500);
$('wake').addEventListener('click', async ()=>{
  try{
    const res = await fetch('/api/wake?code=' + encodeURIComponent(code));
    const d = await res.json();
    if(!d.ok) throw new Error(d.error || 'No info');
    add('bot', 'Wake my PC\nPC IP: ' + d.ip + '\nPC MAC: ' + (d.mac || 'see your network settings') + '\nClicker port: ' + d.port + '\n\n' + d.steps.map((s,i)=> (i+1) + '. ' + s).join('\n'));
  }catch(e){   add('bot','Problem: ' + e.message); }
});
let listingTalk = false;
const talk = $('talk');
if(!canListen()){ talk.style.opacity = '0.45'; }
function setTalkUi(on){ listingTalk = on; talk.classList.toggle('on', on); talk.textContent = on ? 'Stop' : 'Talk'; waveOn(on); }
talk.addEventListener('click', ()=>{
  if(listingTalk){ stopListening(); setTalkUi(false); return; }
  if(!canListen()){ add('bot', 'Voice input is not available here. Type your message instead. Chrome on Android supports Talk over the secure link.'); return; }
  if(!Android && !window.isSecureContext){ add('bot', 'Voice needs the secure link. Tap "Open secure link" at the top, accept the warning once, then tap Talk again.'); return; }
  setTalkUi(true);
  listenOnce(
    (text)=>{ setTalkUi(false); send(text); },
    ()=>{ if(listingTalk) setTalkUi(false); },
    (err)=>{ if(listingTalk) setTalkUi(false); add('bot', 'Problem: ' + err); }
  );
});
let inCall = false, callSecs = 0, callTimer = null, callStateName = 'ready', callGen = 0, callWaiting = false;
let jsStateName = 'ready';
function callLabel(t){ $('callState').textContent = t; }
function callTick(){ callSecs++; const m=String(Math.floor(callSecs/60)).padStart(2,'0'), s=String(callSecs%60).padStart(2,'0'); $('callTime').textContent = m + ':' + s; }
function callInterrupt(kind, text){
  if(!inCall) return;
  if(kind === '__stop__'){ callStateName='ready'; callLabel('Stopped. Listening...'); callHearYou(); return; }
  if(kind === '__barge__'){ callStateName='listening'; callLabel('Listening...'); waveOn(true); return; }
  if(kind === '__speech__'){ callHandleUser(String(text || '').trim()); }
}
function callHandleUser(text){
  text = String(text || '').trim();
  if(!text || !inCall) return;
  const wasWaiting = callWaiting;
  stopBarge(); stopListening(); stopSpeaking();
  const gen = ++callGen;
  $('callText').textContent = 'You: ' + text; add('me', text);
  callAskBot(text, gen, wasWaiting);
}
function startCall(){
  if(!canListen()){ add('bot', 'Voice calls need a microphone. Use Chrome on the secure link, or the Clicker app.'); return; }
  if(!Android && !window.isSecureContext){ add('bot', 'Voice calls need the secure link. Tap "Open secure link" at the top, then try again.'); return; }
  if(inCall) return;
  if(listingTalk){ stopListening(); setTalkUi(false); }
  if(jarvisConvo){ jarvisConvo = false; updateConvoBtn(); }
  stopBarge(); stopSpeaking(); stopListening();
  if($('jarvisScreen')) $('jarvisScreen').hidden = true;
  inCall = true; callWaiting = false; callSecs = 0; callStateName='thinking'; $('callTime').textContent = '00:00';
  $('callTitle').textContent = personaName;
  $('callText').textContent = 'Connecting...'; callLabel('Calling ' + personaName + '...');
  $('callOverlay').hidden = false;
  const gen = ++callGen;
  if(callTimer) clearInterval(callTimer);
  callTimer = setInterval(callTick, 1000);
  setTimeout(async ()=>{
    if(!inCall || gen !== callGen) return;
    try{
      if(!code) askCode();
      const res = await fetch('/api/status?code=' + encodeURIComponent(code));
      const d = await res.json();
      if(!d.ok) throw new Error(d.error || 'Check the Clicker code.');
    }catch(err){
      if(gen !== callGen) return;
      callStateName='ready'; callLabel('Not connected'); $('callText').textContent = 'Problem: ' + err.message;
      setTimeout(()=>{ if(inCall && gen === callGen) endCall(); }, 1400);
      return;
    }
    if(!inCall || gen !== callGen) return;
    callStateName='speaking'; callLabel('Connected. ' + personaName + ' is speaking...'); waveOn(true);
    const greet = 'Hello! ' + personaName + ' here. I am listening. How can I help you?';
    $('callText').textContent = personaName + ': ' + greet; add('bot', greet);
    speakNow(greet, function(){ if(!inCall || gen !== callGen) return; stopBarge(); callHearYou(); });
    startBarge(function(kind, text){ if(inCall && gen === callGen) callInterrupt(kind, text); });
  }, 120);
}
function callHearYou(){
  if(!inCall) return;
  stopBarge();
  const gen = ++callGen;
  callStateName='listening'; callLabel('Listening...'); waveOn(true);
  let got = false;
  listenOnce(
    function(text){
      if(got || !inCall || gen !== callGen) return; got = true;
      text = String(text || '').trim();
      if(!text){ callHearYou(); return; }
      callHandleUser(text);
    },
    function(){ if(got || !inCall || gen !== callGen) return; got = true; setTimeout(function(){ if(inCall && gen === callGen) callHearYou(); }, 180); },
    function(err){ if(got || !inCall || gen !== callGen) return; got = true; callStateName='ready'; callLabel('Mic problem'); add('bot', 'Problem: ' + err); setTimeout(function(){ if(inCall && gen === callGen) endCall(); }, 1500); }
  );
}
async function callAskBot(text, gen, interrupt){
  callStateName='thinking'; callLabel(personaName + ' is thinking...'); waveOn(true);
  callWaiting = true;
  startBarge(function(kind, t){ if(inCall && gen === callGen) callInterrupt(kind, t); });
  try{
    const data = await askServer(text, !!interrupt);
    if(gen === callGen) callWaiting = false;
    if(!inCall || gen !== callGen) return;
    stopBarge();
    $('callText').textContent = personaName + ': ' + data.reply; add('bot', data.reply);
    callStateName='speaking'; callLabel(personaName + ' is speaking... (speak anytime to interrupt)'); waveOn(true);
    speakNow(data.reply, function(){ if(!inCall || gen !== callGen) return; stopBarge(); callHearYou(); });
    startBarge(function(kind, t){ if(inCall && gen === callGen) callInterrupt(kind, t); });
  }catch(err){
    if(gen === callGen) callWaiting = false;
    if(!inCall || gen !== callGen) return;
    stopBarge(); callStateName='ready'; callLabel('Problem'); add('bot', 'Problem: ' + err.message);
    setTimeout(function(){ if(inCall && gen === callGen) callHearYou(); }, 700);
  }
}
function endCall(){
  if(!inCall) return;
  inCall = false; callGen++; callWaiting = false; clearInterval(callTimer); callStateName='ready'; stopBarge(); stopListening(); stopSpeaking(); waveOn(false);
  $('callOverlay').hidden = true; callLabel(''); $('callText').textContent = '';
  api('/api/stop', {}).catch(()=>{});
  add('bot', 'Call ended.');
}
$('callBtn').addEventListener('click', startCall);
$('jarvisBtn').addEventListener('click', openJarvis);
$('hangBtn').addEventListener('click', endCall);
$('callOrb').addEventListener('click', function(){
  if(!inCall) return;
  if(speakingActive || callWaiting){ stopBarge(); stopSpeaking(); callWaiting = false; callHearYou(); }
  else if(callStateName !== 'listening'){ callHearYou(); }
});
function jsSetState(s){
  jsStateName = s || 'ready';
  const label = $('jsState');
  if(label) label.textContent = {ready:'Ready', listening:'Listening...', thinking:'Thinking...', speaking:'Speaking...', working:'Working...'}[jsStateName] || 'Ready';
}
function jsAdd(cls, text){
  const box = $('jsLog');
  if(!box) return null;
  const d = document.createElement('div'); d.className = 'msg ' + cls; d.textContent = text; box.appendChild(d); box.scrollTop = box.scrollHeight; return d;
}
let jarvisAgents = [];
let jarvisSuggestions = [];
let currentAvatar = 'orb';
function openJarvis(){
  $('jarvisScreen').hidden = false; jsSetState(jarvisConvo ? 'listening' : 'ready'); updateConvoBtn();
  if(!code) askCode();
  loadJarvis();
  if(jarvisConvo) jarvisListenOnce();
}
let jarvisPhase = 0, jarvisLastTs = 0;
const JPAL = { core:'#22d3ee', bright:'#a5f3fc', ring:'#0e7490', dark:'#04121f', gold:'#f5c15c' };
function jStateColors(state){
  let core=JPAL.core, ring=JPAL.ring, bright=JPAL.bright;
  if(state==='listening'){ core='#34d399'; ring='#047857'; bright='#a7f3d0'; }
  else if(state==='thinking'){ core='#818cf8'; ring='#4338ca'; bright='#c7d2fe'; }
  else if(state==='speaking'){ core='#38bdf8'; ring='#0369a1'; bright='#e0f2fe'; }
  else if(state==='working'){ core=JPAL.gold; }
  return { core:core, ring:ring, bright:bright };
}
function jPoly(ctx, pts, fill, stroke, lw){
  ctx.beginPath();
  pts.forEach(function(p, i){ if(i===0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]); });
  ctx.closePath();
  if(fill){ ctx.fillStyle = fill; ctx.fill(); }
  if(stroke){ ctx.strokeStyle = stroke; ctx.lineWidth = lw || 2; ctx.stroke(); }
}
function jShapePoints(shape, cx, cy, r){
  const pts = [];
  if(shape === 'hexagon'){ for(let i=0;i<6;i++){ const a=Math.PI/180*(60*i-90); pts.push([cx+Math.cos(a)*r, cy+Math.sin(a)*r]); } }
  else if(shape === 'diamond'){ pts.push([cx, cy-r], [cx+r*0.82, cy], [cx, cy+r], [cx-r*0.82, cy]); }
  else if(shape === 'star'){ for(let i=0;i<10;i++){ const rr = i%2===0 ? r : r*0.44; const a=Math.PI/180*(36*i-90); pts.push([cx+Math.cos(a)*rr, cy+Math.sin(a)*rr]); } }
  else if(shape === 'shield'){ pts.push([cx-r*0.74, cy-r*0.9], [cx+r*0.74, cy-r*0.9], [cx+r*0.86, cy-r*0.18], [cx+r*0.55, cy+r*0.55], [cx, cy+r], [cx-r*0.55, cy+r*0.55], [cx-r*0.86, cy-r*0.18]); }
  else if(shape === 'robot'){ pts.push([cx-r*0.75, cy-r*0.78], [cx+r*0.75, cy-r*0.78], [cx+r*0.85, cy+r*0.78], [cx-r*0.85, cy+r*0.78]); }
  else { for(let i=0;i<6;i++){ const a=Math.PI/180*(60*i-90); pts.push([cx+Math.cos(a)*r, cy+Math.sin(a)*r]); } }
  return pts;
}
function jVoiceBars(ctx, cx, baseY, t, col, count, gap, width, amp){
  const startX = cx - (count - 1) * gap / 2;
  for(let i=0;i<count;i++){
    const level = 0.35 + 0.35 * Math.abs(Math.sin(t * 5.5 + i * 0.9)) + 0.30 * Math.abs(Math.sin(t * 8.7 + i * 1.7));
    const h = 5 + level * amp;
    ctx.strokeStyle = i % 2 === 0 ? col.bright : col.core;
    ctx.lineWidth = width; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(startX + i * gap, baseY); ctx.lineTo(startX + i * gap, baseY - h); ctx.stroke();
  }
}
function drawJarvisOn(canvas, state, t){
  if(!canvas) return;
  const ctx = canvas.getContext('2d'); if(!ctx) return;
  const W = canvas.width, H = canvas.height, cx = W / 2, cy = H / 2;
  ctx.clearRect(0, 0, W, H);
  if(!state || state === 'ready') state = 'idle';
  const col = jStateColors(state);
  const glow = ctx.createRadialGradient(cx, cy, 12, cx, cy, W * 0.5);
  glow.addColorStop(0, col.ring + '88'); glow.addColorStop(0.62, col.ring + '22'); glow.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = glow; ctx.beginPath(); ctx.arc(cx, cy, W * 0.5, 0, Math.PI * 2); ctx.fill();
  ctx.save(); ctx.shadowColor = col.core; ctx.shadowBlur = 20;
  ctx.fillStyle = JPAL.dark; ctx.beginPath(); ctx.arc(cx, cy, 86, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = col.ring; ctx.lineWidth = 2; ctx.stroke(); ctx.restore();
  ctx.strokeStyle = col.ring; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(cx, cy, 106, 0, Math.PI * 2); ctx.stroke();
  const fast = (state === 'thinking' || state === 'working');
  const rot = t * (fast ? 1.1 : 0.35);
  for(let i=0;i<36;i++){
    const a = rot + i * Math.PI * 2 / 36; const lit = (i + Math.floor(t)) % 4 === 0;
    const r1 = lit ? 82 : 87, r2 = 100;
    ctx.strokeStyle = lit ? col.bright : col.ring; ctx.lineWidth = lit ? 2.6 : 1.2;
    ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1); ctx.lineTo(cx + Math.cos(a) * r2, cy + Math.sin(a) * r2); ctx.stroke();
  }
  ctx.save(); ctx.translate(0, Math.sin(t * 0.8) * 3);
  if(currentAvatar && currentAvatar !== 'orb'){
    jPoly(ctx, jShapePoints(currentAvatar, cx, cy, 62), JPAL.dark, col.ring, 3);
    jPoly(ctx, jShapePoints(currentAvatar, cx, cy, 42), null, col.core, 3);
    if(currentAvatar === 'robot'){
      ctx.strokeStyle = col.core; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(cx, cy - 62); ctx.lineTo(cx, cy - 80); ctx.stroke();
      ctx.fillStyle = col.bright; ctx.beginPath(); ctx.arc(cx, cy - 83, 5, 0, Math.PI * 2); ctx.fill();
    }
  } else {
    const rotDeg = (rot * 57.2958);
    for(let i=0;i<3;i++){
      ctx.strokeStyle = col.core; ctx.lineWidth = 6; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.arc(cx, cy, 64, (rotDeg + i * 120) * Math.PI / 180, (rotDeg + i * 120 + 56) * Math.PI / 180); ctx.stroke();
    }
  }
  ctx.strokeStyle = col.bright; ctx.lineWidth = 2.2;
  ctx.beginPath(); ctx.arc(cx, cy, 44 + Math.sin(t * 2.2) * 4, 0, Math.PI * 2); ctx.stroke();
  ctx.strokeStyle = col.ring; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(cx, cy, 29, 0, Math.PI * 2); ctx.stroke();
  const radius = 20 + (state === 'speaking' ? 4.5 : 0) + Math.sin(t * 3) * 2.5;
  ctx.save(); ctx.shadowColor = col.core; ctx.shadowBlur = 26;
  ctx.fillStyle = col.ring; ctx.beginPath(); ctx.arc(cx, cy, radius + 5, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = col.core; ctx.beginPath(); ctx.arc(cx, cy, radius, 0, Math.PI * 2); ctx.fill(); ctx.restore();
  ctx.fillStyle = '#ffffff'; ctx.beginPath(); ctx.arc(cx, cy - 1, 6.5, 0, Math.PI * 2); ctx.fill();
  if(currentAvatar === 'robot'){
    ctx.fillStyle = col.bright; ctx.beginPath(); ctx.arc(cx - 26, cy - 26, 6, 0, Math.PI * 2); ctx.arc(cx + 26, cy - 26, 6, 0, Math.PI * 2); ctx.fill();
  }
  if(state === 'listening'){
    for(let k=0;k<2;k++){
      const rr = 56 + (((t * 1.3 + k * 0.5) % 1) * 38);
      ctx.strokeStyle = col.bright; ctx.globalAlpha = 0.35 + 0.5 * (1 - (rr - 56) / 38); ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx, cy, rr, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.globalAlpha = 1;
    jVoiceBars(ctx, cx, 228, t, col, 7, 11, 4, 20);
  } else if(state === 'speaking'){
    jVoiceBars(ctx, cx, 232, t, col, 11, 12, 5, 44);
    ctx.fillStyle = col.bright; ctx.globalAlpha = 0.18;
    ctx.beginPath(); ctx.arc(cx, cy, 104 + Math.sin(t * 3.2) * 5, 0, Math.PI * 2); ctx.fill(); ctx.globalAlpha = 1;
  } else if(state === 'thinking' || state === 'working'){
    const speed = state === 'thinking' ? 2.8 : 1.8;
    for(let i=0;i<6;i++){
      const a = t * speed + i * Math.PI * 2 / 6;
      const px = cx + Math.cos(a) * 72, py = cy + Math.sin(a) * 72;
      ctx.fillStyle = col.bright; ctx.beginPath(); ctx.arc(px, py, 4, 0, Math.PI * 2); ctx.fill();
    }
  }
  ctx.restore();
}
function jarvisFrame(ts){
  requestAnimationFrame(jarvisFrame);
  const dt = Math.min(0.06, (ts - jarvisLastTs) / 1000 || 0.016); jarvisLastTs = ts; jarvisPhase += dt * 3.2;
  if(inCall && $('callOverlay') && !$('callOverlay').hidden) drawJarvisOn($('callOrb'), callStateName, jarvisPhase);
  else if($('jarvisScreen') && !$('jarvisScreen').hidden) drawJarvisOn($('jsOrb'), jsStateName, jarvisPhase);
}
requestAnimationFrame(jarvisFrame);
async function loadJarvis(){
  if(!code) return;
  try{
    const r = await fetch('/api/jarvis?code=' + encodeURIComponent(code));
    const d = await r.json();
    if(!d.ok) throw new Error(d.error || 'Could not load Jarvis controls');
    const st = d.settings || {};
    $('jaMode').value = st.action_mode || 'drive';
    $('jaSpeed').value = st.action_speed || 'balanced';
    $('jaSafety').checked = st.safety_gate !== false;
    jarvisAgents = d.agents || []; jarvisSuggestions = d.suggestions || [];
    renderJarvisAgents(); renderJarvisSuggestions();
  }catch(e){ if($('jaSettingsMsg')) $('jaSettingsMsg').textContent = 'Problem: ' + e.message; }
}
async function loadJarvisVoices(){
  if(!code){ try{ code = localStorage.getItem('clickerCode') || ''; }catch(e){} }
  if(!code) return;
  try{
    const res = await fetch('/api/voices?code=' + encodeURIComponent(code));
    const d = await res.json();
    if(!d || !d.ok) return;
    const sel = $('jaVoice'); if(!sel) return;
    sel.innerHTML = '';
    const active = d.selected || selectedVoice || 'auto';
    (d.voices || []).forEach(function(v){
      const o = document.createElement('option'); o.value = v.key; o.textContent = v.label; sel.appendChild(o);
    });
    sel.value = active;
    if(!sel.value && sel.options.length) sel.selectedIndex = 0;
  }catch(e){}
}
let jarvisAiCatalog = null;
async function loadJarvisAi(keepMsg){
  if(!code){ try{ code = localStorage.getItem('clickerCode') || ''; }catch(e){} }
  if(!code) return;
  const oldMsg = keepMsg && $('jaAiMsg') ? $('jaAiMsg').textContent : '';
  try{
    const r = await fetch('/api/ai?code=' + encodeURIComponent(code));
    const d = await r.json();
    if(!d || !d.ok) throw new Error((d && d.error) || 'Could not load AI accounts');
    jarvisAiCatalog = d;
    const sel = $('jaAiProvider');
    const prev = sel ? sel.value : '';
    if(sel){
      sel.innerHTML = '';
      (d.accounts || []).forEach(function(a){
        const o = document.createElement('option');
        o.value = a.provider;
        o.textContent = a.name + (a.connected ? ' (signed in)' : ' (not signed in)');
        sel.appendChild(o);
      });
      if(prev && Array.from(sel.options).some(function(o){ return o.value === prev; })) sel.value = prev;
    }
    renderJarvisAi();
    if($('jaAiMsg')) $('jaAiMsg').textContent = oldMsg;
  }catch(e){ if($('jaAiMsg')) $('jaAiMsg').textContent = 'Problem: ' + e.message; }
}
function jarvisAiAccount(){
  if(!jarvisAiCatalog) return null;
  const p = $('jaAiProvider') ? $('jaAiProvider').value : '';
  return (jarvisAiCatalog.accounts || []).find(function(a){ return a.provider === p; }) || null;
}
function renderJarvisAi(){
  if(!jarvisAiCatalog) return;
  const d = jarvisAiCatalog, cur = d.current || {};
  if($('jaAiNow')) $('jaAiNow').textContent = 'Now using on PC and phone: ' + (cur.label || cur.provider || 'free') + ' - ' + (cur.model || 'default');
  const acc = jarvisAiAccount();
  if(!acc) return;
  if($('jaAiStatus')) $('jaAiStatus').textContent = (acc.status || '') + ' ' + (acc.help || '');
  const msel = $('jaAiModel');
  if(!msel) return;
  const old = msel.value;
  msel.innerHTML = '';
  const models = acc.models || [];
  if(!models.length){
    const o = document.createElement('option'); o.value = ''; o.textContent = 'No models yet - connect this account first';
    msel.appendChild(o); msel.value = ''; return;
  }
  models.forEach(function(m){
    const o = document.createElement('option'); o.value = m.id;
    let note = m.label || m.id;
    if(m.id === acc.phone_model && m.id === acc.pc_model) note += ' (good for phone and PC)';
    else if(m.id === acc.phone_model) note += ' (good for phone)';
    else if(m.id === acc.pc_model) note += ' (good for PC)';
    o.textContent = note;
    msel.appendChild(o);
  });
  let pick = old && models.some(function(m){ return m.id === old; }) ? old : '';
  if(!pick && cur.provider === acc.provider && cur.model) pick = cur.model;
  if(!pick) pick = acc.pc_model || models[0].id;
  msel.value = pick;
}
async function jarvisAiSelect(model, surface){
  const acc = jarvisAiAccount(); if(!acc){ $('jaAiMsg').textContent = 'Pick an account first.'; return; }
  if(!model){ $('jaAiMsg').textContent = 'Connect this account first, then pick a model.'; return; }
  try{
    const d = await api('/api/ai/select', {provider: acc.provider, model: model, surface: surface || 'pc'});
    $('jaAiMsg').textContent = d.message || 'Model switched.';
    await loadJarvisAi(true);
  }catch(e){ $('jaAiMsg').textContent = 'Problem: ' + e.message; }
}
function jarvisAiPick(surface){
  const acc = jarvisAiAccount(); if(!acc){ $('jaAiMsg').textContent = 'Pick an account first.'; return; }
  const model = surface === 'phone' ? acc.phone_model : acc.pc_model;
  if(!model){ $('jaAiMsg').textContent = 'Connect this account first, then pick a model.'; return; }
  jarvisAiSelect(model, surface);
}
async function jarvisAiLogin(provider){
  try{
    const d = await api('/api/ai/login', {provider: provider});
    $('jaAiMsg').textContent = d.message || 'Opened sign-in on your PC.';
    await loadJarvisAi(true);
  }catch(e){ $('jaAiMsg').textContent = 'Problem: ' + e.message; }
}
function renderJarvisAgents(){
  const list = $('jaAgentsList'); if(!list) return;
  list.innerHTML = '';
  jarvisAgents.forEach(function(a){
    const card = document.createElement('div'); card.className = 'pcard';
    card.innerHTML = '<b>' + escHtml(a.name) + '</b><small>' + escHtml((a.role || 'Agent') + ' | memory ' + (a.memory_count || 0)) + '</small>';
    const row = document.createElement('div'); row.className = 'prow';
    [['Ask','ask'],['Remember','remember'],['Delete','delete']].forEach(function(pair){
      const b = document.createElement('button'); b.type = 'button'; b.textContent = pair[0]; if(pair[1] === 'delete') b.className = 'alt';
      b.addEventListener('click', async function(){
        if(pair[1] === 'ask'){
          const q = prompt('Message for ' + a.name + ':', 'Say hello and tell me what you can help with.'); if(!q) return;
          $('jaAgentsMsg').textContent = 'Asking ' + a.name + '...';
          try{ const d = await api('/api/jarvis/agents', {action:'ask', name:a.name, text:q}); $('jaAgentsMsg').textContent = a.name + ': ' + d.reply; }catch(e){ $('jaAgentsMsg').textContent = 'Problem: ' + e.message; }
        } else if(pair[1] === 'remember'){
          const t = prompt('Fact to remember for ' + a.name + ':', ''); if(!t) return;
          try{ const d = await api('/api/jarvis/agents', {action:'remember', name:a.name, text:t}); $('jaAgentsMsg').textContent = d.message || 'Saved.'; await loadJarvis(); }catch(e){ $('jaAgentsMsg').textContent = 'Problem: ' + e.message; }
        } else {
          if(!confirm('Delete agent ' + a.name + '? Its files stay in the folder.')) return;
          try{ const d = await api('/api/jarvis/agents', {action:'delete', name:a.name}); $('jaAgentsMsg').textContent = d.message || 'Deleted.'; await loadJarvis(); }catch(e){ $('jaAgentsMsg').textContent = 'Problem: ' + e.message; }
        }
      });
      row.appendChild(b);
    });
    card.appendChild(row); list.appendChild(card);
  });
  if(!list.children.length) list.innerHTML = '<p>No agents yet. Make one above.</p>';
}
function renderJarvisSuggestions(){
  const list = $('jsSuggestList'); if(!list) return;
  list.innerHTML = '';
  jarvisSuggestions.forEach(function(item){
    const card = document.createElement('div'); card.className = 'pcard';
    card.innerHTML = '<b>' + escHtml(item.title) + '</b><small>' + escHtml((item.description || '') + ' (' + (item.minutes || 5) + ' min)') + '</small>';
    const row = document.createElement('div'); row.className = 'prow';
    [['Do it','do'],['Adjust','adjust'],['Dismiss','dismiss']].forEach(function(pair){
      const b = document.createElement('button'); b.type = 'button'; b.textContent = pair[0]; if(pair[1] !== 'do') b.className = 'alt';
      b.addEventListener('click', async function(){
        if(pair[1] === 'adjust'){
          const change = prompt('What should change?', ''); if(!change) return;
          try{ const d = await api('/api/jarvis/suggestions', {action:'adjust', id:item.id, change:change}); $('jsSuggestMsg').textContent = d.message || 'Adjusted.'; await loadJarvis(); }catch(e){ $('jsSuggestMsg').textContent = 'Problem: ' + e.message; }
        } else {
          try{ const d = await api('/api/jarvis/suggestions', {action:pair[1], id:item.id}); $('jsSuggestMsg').textContent = d.message || 'Done.'; await loadJarvis(); }catch(e){ $('jsSuggestMsg').textContent = 'Problem: ' + e.message; }
        }
      });
      row.appendChild(b);
    });
    card.appendChild(row); list.appendChild(card);
  });
  if(!list.children.length) list.innerHTML = '<p>No suggestions right now. Tap Refresh later.</p>';
}
function jsAutoGrow(){
  const el = $('jsInput'); if(!el) return;
  el.style.height = 'auto';
  el.style.height = Math.min(132, Math.max(56, el.scrollHeight || 56)) + 'px';
}
function jsSubmitInput(){
  const el = $('jsInput'); if(!el) return;
  const t = el.value;
  if(!String(t || '').trim()) return;
  el.value = ''; jsAutoGrow();
  if(jarvisConvo){ stopBarge(); stopListening(); stopSpeaking(); }
  send(t, {fromJarvis: true, interrupt: true});
}
if($('jsInput')){
  $('jsInput').addEventListener('input', jsAutoGrow);
  $('jsInput').addEventListener('keydown', function(e){ if(e.key === 'Enter' && !e.shiftKey){ e.preventDefault(); jsSubmitInput(); } });
  $('jsSendBtn').addEventListener('click', jsSubmitInput);
  $('jsTalkBtn').addEventListener('click', function(){
    if(jarvisConvo){ setJarvisConvo(false); return; }
    if(!canListen()){ jsAdd('work', 'Voice input is not available here. Type your message instead.'); return; }
    if(!Android && !window.isSecureContext){ jsAdd('work', 'Voice needs the secure link. Open the secure link first.'); return; }
    setJarvisConvo(true);
  });
  $('jsConvoBtn').addEventListener('click', function(){ setJarvisConvo(!jarvisConvo); });
  $('jsOrb').addEventListener('click', function(){
    if(!canListen()){ jsAdd('work', 'Voice input is not available here. Type your message instead.'); return; }
    if(!Android && !window.isSecureContext){ jsAdd('work', 'Voice needs the secure link. Open the secure link first.'); return; }
    if(speakingActive){ stopBarge(); stopSpeaking(); setJarvisConvo(true, true); }
    else { setJarvisConvo(!jarvisConvo); }
  });
  $('jsCloseBtn').addEventListener('click', function(){ jarvisConvo = false; updateConvoBtn(); jarvisTurn++; stopBarge(); stopListening(); stopSpeaking(); $('jarvisScreen').hidden = true; waveOn(false); jsSetState('ready'); });
  $('jsStopBtn').addEventListener('click', async function(){ jarvisConvo = false; updateConvoBtn(); jarvisTurn++; sendSeq++; stopBarge(); stopListening(); stopSpeaking(); try{ await api('/api/stop', {}); jsAdd('work', 'Stopped.'); }catch(e){ jsAdd('work', 'Problem: ' + e.message); } jsSetState('ready'); waveOn(false); });
  $('jsCallBtn').addEventListener('click', function(){ $('jarvisScreen').hidden = true; startCall(); });
  $('jsSettingsBtn').addEventListener('click', function(){ $('jaSettingsPanel').hidden = false; $('jaAiPanel').hidden = true; $('jaSettingsMsg').textContent = ''; $('jaVoiceMsg').textContent = ''; if(!code) askCode(); loadJarvis(); loadJarvisVoices(); });
  if($('jsAiBtn')) $('jsAiBtn').addEventListener('click', function(){ $('jaAiPanel').hidden = false; $('jaSettingsPanel').hidden = true; $('jaAiMsg').textContent = ''; if(!code) askCode(); loadJarvisAi(); });
  if($('jaAiClose')) $('jaAiClose').addEventListener('click', function(){ $('jaAiPanel').hidden = true; });
  if($('jaAiRefresh')) $('jaAiRefresh').addEventListener('click', function(){ $('jaAiMsg').textContent = ''; loadJarvisAi(); });
  if($('jaAiProvider')) $('jaAiProvider').addEventListener('change', function(){ renderJarvisAi(); });
  if($('jaAiApply')) $('jaAiApply').addEventListener('click', function(){ jarvisAiSelect($('jaAiModel').value, 'pc'); });
  if($('jaAiPhonePick')) $('jaAiPhonePick').addEventListener('click', function(){ jarvisAiPick('phone'); });
  if($('jaAiPcPick')) $('jaAiPcPick').addEventListener('click', function(){ jarvisAiPick('pc'); });
  if($('jaAiSignChatGPT')) $('jaAiSignChatGPT').addEventListener('click', function(){ jarvisAiLogin('chatgpt'); });
  if($('jaAiSignGemini')) $('jaAiSignGemini').addEventListener('click', function(){ jarvisAiLogin('gemini_cli'); });
  if($('jaAiSaveKey')) $('jaAiSaveKey').addEventListener('click', async function(){
    const key = ($('jaAiKey') && $('jaAiKey').value || '').trim();
    if(!key){ $('jaAiMsg').textContent = 'Paste a Google Gemini API key first.'; return; }
    try{
      const d = await api('/api/ai/key', {api_key: key});
      $('jaAiMsg').textContent = d.message || 'Gemini key saved.';
      if($('jaAiKey')) $('jaAiKey').value = '';
      await loadJarvisAi(true);
    }catch(e){ $('jaAiMsg').textContent = 'Problem: ' + e.message; }
  });
  $('jsVoiceBtn').addEventListener('click', function(){ $('jaSettingsPanel').hidden = false; $('jaSettingsMsg').textContent = ''; $('jaVoiceMsg').textContent = ''; if(!code) askCode(); loadJarvis(); loadJarvisVoices(); setTimeout(function(){ try{ $('jaVoice').focus(); }catch(e){} }, 200); });
  $('jsPcBtn').addEventListener('click', function(){ $('jsPcPanel').hidden = false; });
  $('jsPcClose').addEventListener('click', function(){ $('jsPcPanel').hidden = true; });
  $('jsPcRow').addEventListener('click', function(e){
    const b = e.target.closest('button[data-pc]'); if(!b) return;
    const text = b.getAttribute('data-pc');
    $('jsPcPanel').hidden = true;
    if(jarvisConvo){ stopBarge(); stopListening(); stopSpeaking(); }
    send(text, {fromJarvis: true, interrupt: true});
  });
  $('jaSaveVoice').addEventListener('click', async function(){
    const sel = $('jaVoice'); const voice = sel ? sel.value : '';
    if(!voice){ $('jaVoiceMsg').textContent = 'Pick a voice first.'; return; }
    try{
      stopSpeaking();
      await api('/api/voices/select', {voice: voice});
      selectedVoice = voice;
      $('jaVoiceMsg').textContent = 'Voice saved for Jarvis on PC and this phone.';
      const mainSel = $('voiceSelect'); if(mainSel) mainSel.value = voice;
    }catch(e){ $('jaVoiceMsg').textContent = 'Problem: ' + e.message; }
  });
  $('jaManageVoices').addEventListener('click', function(){
    $('jaSettingsPanel').hidden = true;
    $('voicePanel').hidden = false; $('voiceMsg').textContent = '';
    fillDeviceVoices(); if(!code) askCode(); if(code) loadVoices();
  });
  $('jaSettingsClose').addEventListener('click', function(){ $('jaSettingsPanel').hidden = true; });
  $('jaSettingsSave').addEventListener('click', async function(){
    try{
      const d = await api('/api/jarvis/settings', {action_mode:$('jaMode').value, action_speed:$('jaSpeed').value, safety_gate:$('jaSafety').checked});
      $('jaSettingsMsg').textContent = d.message || 'Settings saved.';
    }catch(e){ $('jaSettingsMsg').textContent = 'Problem: ' + e.message; }
  });
  $('jsAgentsBtn').addEventListener('click', function(){ $('jaAgentsPanel').hidden = false; $('jaAgentsMsg').textContent = ''; if(!code) askCode(); loadJarvis(); });
  $('jaAgentsClose').addEventListener('click', function(){ $('jaAgentsPanel').hidden = true; });
  $('jaAgentCreate').addEventListener('click', async function(){
    const name = $('jaAgentName').value.trim(); if(!name){ $('jaAgentsMsg').textContent = 'Give the agent a name first.'; return; }
    try{
      const d = await api('/api/jarvis/agents', {action:'create', name:name, role:$('jaAgentRole').value.trim(), instructions:$('jaAgentInstructions').value.trim()});
      $('jaAgentsMsg').textContent = d.message || 'Agent created.'; $('jaAgentName').value = ''; $('jaAgentRole').value = ''; $('jaAgentInstructions').value = '';
      await loadJarvis();
    }catch(e){ $('jaAgentsMsg').textContent = 'Problem: ' + e.message; }
  });
  $('jsSuggestBtn').addEventListener('click', function(){ $('jsSuggestPanel').hidden = false; $('jsSuggestMsg').textContent = ''; if(!code) askCode(); loadJarvis(); });
  $('jsSuggestClose').addEventListener('click', function(){ $('jsSuggestPanel').hidden = true; });
  $('jsSuggestRefresh').addEventListener('click', function(){ loadJarvis(); });
  $('jsSuggestReset').addEventListener('click', async function(){ try{ const d = await api('/api/jarvis/suggestions', {action:'reset'}); $('jsSuggestMsg').textContent = d.message || 'Reset.'; await loadJarvis(); }catch(e){ $('jsSuggestMsg').textContent = 'Problem: ' + e.message; } });
}
async function loadVoices(){
  if(!code){ try{ code = localStorage.getItem('clickerCode') || ''; }catch(e){} }
  if(!code) return;
  try{
    const res = await fetch('/api/voices?code=' + encodeURIComponent(code));
    const d = await res.json();
    if(!d.ok) throw new Error(d.error || 'Could not load voices');
    voiceData = d.voices || []; voiceBuiltin = d.builtin || []; selectedVoice = d.selected || 'auto';
    const sel = $('voiceSelect'), base = $('cvBase'), asel = $('assistantSelect');
    sel.innerHTML = ''; base.innerHTML = ''; asel.innerHTML = '';
    voiceData.forEach(function(v){ const o=document.createElement('option'); o.value=v.key; o.textContent=v.label; sel.appendChild(o); });
    voiceBuiltin.forEach(function(v){ const o=document.createElement('option'); o.value=v.key; o.textContent=v.label; base.appendChild(o); });
    (d.personas || []).forEach(function(p){ const o=document.createElement('option'); o.value=p.key; o.textContent=p.label; asel.appendChild(o); });
    sel.value = selectedVoice;
    if(d.persona_key) asel.value = d.persona_key;
    const personaOpt = base.querySelector('option[value="auto"]'); if(personaOpt) base.value = 'auto';
  }catch(e){ $('voiceMsg').textContent = 'Voices: ' + e.message; }
}
$('voiceBtn').addEventListener('click', function(){ $('voicePanel').hidden = false; $('voiceMsg').textContent = ''; fillDeviceVoices(); if(!code) askCode(); if(code) loadVoices(); });
if('speechSynthesis' in window && speechSynthesis.addEventListener){ speechSynthesis.addEventListener('voiceschanged', fillDeviceVoices); }
$('deviceVoiceSave').addEventListener('click', async function(){
  const chosen = $('deviceVoiceSelect').value || '';
  try{ localStorage.setItem('clickerDeviceVoice', chosen); }catch(e){}
  if(!chosen){ $('deviceVoiceMsg').textContent = 'The phone will use its default built-in voice.'; return; }
  selectedVoice = 'device'; $('voiceSelect').value = 'device';
  try{
    await api('/api/voices/select', {voice: 'device'});
    $('deviceVoiceMsg').textContent = 'Saved "' + chosen + '" as the phone built-in voice. Tap Preview with Phone built-in voice picked to hear it.';
  }catch(e){ $('deviceVoiceMsg').textContent = 'Problem: ' + e.message; }
});
$('voiceClose').addEventListener('click', function(){ $('voicePanel').hidden = true; });
$('assistantSave').addEventListener('click', async function(){
  const key = $('assistantSelect').value;
  try{
    const d = await api('/api/persona', {persona: key});
    personaName = d.name || personaName;
    $('assistantMsg').textContent = 'Assistant style saved: ' + (d.label || key) + '.';
  }catch(e){ $('assistantMsg').textContent = 'Problem: ' + e.message; }
});
$('voiceSave').addEventListener('click', async function(){
  try{
    selectedVoice = $('voiceSelect').value;
    await api('/api/voices/select', {voice: selectedVoice});
    $('voiceMsg').textContent = 'Voice saved for Jarvis and this phone.';
  }catch(e){ $('voiceMsg').textContent = 'Problem: ' + e.message; }
});
$('voicePreview').addEventListener('click', function(){
  stopSpeaking();
  $('voiceMsg').textContent = 'Playing preview...';
  speakNow('Hello, I am ' + personaName + '. This is my voice.', function(){ $('voiceMsg').textContent = 'Preview done.'; }, $('voiceSelect').value);
});
$('cvCreate').addEventListener('click', async function(){
  const name = $('cvName').value.trim();
  if(!name){ $('voiceMsg').textContent = 'Give your voice a name first.'; return; }
  try{
    const d = await api('/api/voices/save', {name: name, base: $('cvBase').value, rate: $('cvRate').value, pitch: $('cvPitch').value});
    await loadVoices();
    $('voiceSelect').value = d.key; selectedVoice = d.key;
    $('voiceMsg').textContent = 'Created voice "' + name + '". Tap Preview to hear it.';
    $('cvName').value = '';
  }catch(e){ $('voiceMsg').textContent = 'Problem: ' + e.message; }
});
$('colorBtn').addEventListener('click', function(){ $('colorPanel').hidden = false; $('colorMsg').textContent = ''; });
$('colorClose').addEventListener('click', function(){ $('colorPanel').hidden = true; });
document.querySelectorAll('#swatches .swatch').forEach(function(b){
  b.addEventListener('click', function(){ const c=b.getAttribute('data-accent'); $('customColor').value = c; applyAccent(c); });
});
async function applyAccent(accent){
  const a = String(accent || '').trim().toLowerCase();
  if(!a){ $('colorMsg').textContent = 'Pick a color or type a hex color like #ff8800.'; return; }
  try{
    $('colorMsg').textContent = 'Saving color...';
    await api('/api/theme', {accent: a});
    $('colorMsg').textContent = 'Color saved. Reloading...';
    location.reload();
  }catch(e){ $('colorMsg').textContent = 'Problem: ' + e.message; }
}
$('applyColor').addEventListener('click', function(){
  let c = $('customColor').value.trim().toLowerCase();
  if(c && c[0] !== '#') c = '#' + c;
  applyAccent(c);
});
function escHtml(s){ return String(s || '').replace(/[&<>"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
let anywhereTimer = null;
function showAnywhere(d){
  const st = $('anywhereStatus'), link = $('anywhereLink');
  if(d.url){ st.textContent = 'Running. Open this link on your phone from anywhere, even on mobile data. It can take a few seconds to start working.'; link.textContent = d.url; }
  else if(d.status === 'starting'){ st.textContent = d.detail || 'Starting the anywhere link...'; link.textContent = ''; }
  else if(d.status === 'error'){ st.textContent = 'Problem: ' + (d.error || 'Could not start the anywhere link.'); link.textContent = ''; }
  else { st.textContent = 'Not running. Tap Start anywhere link.'; link.textContent = ''; }
}
async function anywhereRefresh(){
  if(!code) return;
  try{
    const r = await fetch('/api/anywhere?code=' + encodeURIComponent(code));
    const d = await r.json();
    if(d.ok) showAnywhere(d); else $('anywhereStatus').textContent = d.error || 'Could not check the anywhere link.';
  }catch(e){ $('anywhereStatus').textContent = 'Offline. Check your connection.'; }
}
$('anywhereBtn').addEventListener('click', function(){
  $('anywherePanel').hidden = false;
  if(!code) askCode();
  anywhereRefresh();
  if(anywhereTimer) clearInterval(anywhereTimer);
  anywhereTimer = setInterval(anywhereRefresh, 3000);
});
$('anywhereClose').addEventListener('click', function(){
  $('anywherePanel').hidden = true;
  if(anywhereTimer){ clearInterval(anywhereTimer); anywhereTimer = null; }
});
$('anywhereStart').addEventListener('click', async function(){
  if(!code) askCode();
  $('anywhereStatus').textContent = 'Starting... The first time gets a free helper (about 60 MB).';
  try{ await api('/api/anywhere/start', {}); anywhereRefresh(); }
  catch(e){ $('anywhereStatus').textContent = 'Problem: ' + e.message; }
});
$('anywhereCopy').addEventListener('click', function(){
  const text = $('anywhereLink').textContent;
  if(!text){ $('anywhereStatus').textContent = 'Start the anywhere link first.'; return; }
  if(navigator.clipboard){ navigator.clipboard.writeText(text).then(function(){ $('anywhereStatus').textContent = 'Link copied. Open it on your phone from anywhere.'; }, function(){ $('anywhereStatus').textContent = text; }); }
  else { $('anywhereStatus').textContent = text; }
});
$('anywhereStop').addEventListener('click', async function(){
  try{ await api('/api/anywhere/stop', {}); }catch(e){}
  anywhereRefresh();
});
function projectCard(title, sub, links){ return '<div class="pcard"><b>' + escHtml(title) + '</b><small>' + escHtml(sub) + '</small><div class="prow">' + links + '</div></div>'; }
function renderProjects(d){
  const list = $('projectsList');
  let out = '';
  const pub = d.published || [];
  if(pub.length){
    out += '<h3>Ready on GitHub (install from anywhere)</h3>';
    pub.forEach(function(p){
      const url = String(p.url || '');
      out += projectCard(p.title || p.repo, p.repo + '  ' + (p.updated || ''), '<a class="pbtn" href="' + escHtml(url) + '" target="_blank" rel="noopener">Open / Install on phone</a>');
    });
  }
  out += '<h3>Your web projects and games on the PC</h3>';
  const local = d.local || [];
  if(!local.length){ out += '<p>No web projects or games yet. Make a game or ask Jarvis to build a project first.</p>'; }
  local.forEach(function(p){
    out += projectCard(p.title || p.name, (p.kind === 'game' ? 'Game - ' : 'Project - ') + p.folder, '<button type="button" data-publish="' + escHtml(p.folder) + '" data-title="' + escHtml(p.title || p.name) + '">Publish to GitHub and install</button>');
  });
  list.innerHTML = out;
  list.querySelectorAll('[data-publish]').forEach(function(b){
    b.addEventListener('click', async function(){
      const folder = b.getAttribute('data-publish');
      const title = b.getAttribute('data-title') || '';
      const repoArg = $('pubRepo').value.trim();
      b.disabled = true;
      $('projectsMsg').textContent = 'Publishing to GitHub Pages... This can take a moment.';
      try{
        const res = await api('/api/projects/publish', {folder: folder, title: title, repo: repoArg});
        if(!res.ok) throw new Error(res.message || res.error || 'Could not publish');
        $('projectsMsg').textContent = res.message || 'Published.';
        await loadProjects();
      }catch(e){ $('projectsMsg').textContent = 'Problem: ' + e.message; b.disabled = false; }
    });
  });
}
async function loadProjects(){
  if(!code){ try{ code = localStorage.getItem('clickerCode') || ''; }catch(e){} }
  if(!code) return;
  try{
    const r = await fetch('/api/projects?code=' + encodeURIComponent(code));
    const d = await r.json();
    if(!d.ok) throw new Error(d.error || 'Could not load projects');
    renderProjects(d);
  }catch(e){ $('projectsMsg').textContent = 'Projects: ' + e.message; }
}
$('projectsBtn').addEventListener('click', function(){
  $('projectsPanel').hidden = false;
  $('projectsMsg').textContent = '';
  if(!code) askCode();
  loadProjects();
});
$('projectsClose').addEventListener('click', function(){ $('projectsPanel').hidden = true; });
$('repoOpen').addEventListener('click', function(){
  let v = $('repoName').value.trim();
  if(!v){ $('projectsMsg').textContent = 'Type a GitHub repo first, like yourname/my-game.'; return; }
  let url = '';
  if(/^https:\/\//i.test(v)){
    if(v.indexOf('github.io') >= 0){ url = v; }
    else { const m = v.match(/github\.com\/([^\/]+)\/([^\/#?]+)/i); if(m) url = 'https://' + m[1].toLowerCase() + '.github.io/' + m[2].replace(/\.git$/i, '').toLowerCase() + '/'; }
  } else {
    const parts = v.replace(/\.git$/i, '').split('/').filter(Boolean);
    if(parts.length >= 2) url = 'https://' + parts[0].toLowerCase() + '.github.io/' + parts[1].toLowerCase() + '/';
  }
  if(!url){ $('projectsMsg').textContent = 'Use owner/name or a GitHub link.'; return; }
  window.open(url, '_blank', 'noopener');
});
if(Android){
  const b = document.createElement('button');
  b.textContent = 'Change PC';
  b.addEventListener('click', ()=>Android.changeServer());
  $('chips').prepend(b);
}
async function ping(){
  try{
    const res = await fetch('/api/status?code=' + encodeURIComponent(code));
    const d = await res.json();
    $('dot').style.background = d.ok ? (d.busy ? '#f5c15c' : '#22d3ee') : '#ef4444';
    $('who').textContent = d.ok ? (d.busy ? 'working...' : 'online') : 'check code';
    if(d.ok && d.avatar) applyAvatar(d.avatar);
  }catch(e){ $('dot').style.background = '#ef4444'; $('who').textContent = 'offline'; }
}
if (window.visualViewport) {
  const vv = window.visualViewport;
  const keepVisible = () => { log.scrollTop = log.scrollHeight; };
  vv.addEventListener('resize', keepVisible);
}
loadVoices();
loadJarvisVoices();
ping(); setInterval(ping, 5000);
updateConvoBtn();
if(!/[?&]chat=1/.test(location.search)){ setTimeout(function(){ if($('jarvisScreen').hidden) openJarvis(); }, 200); }
})();
</script>
</body>
</html>
"""


class PhoneServer:
    """Serve the phone chat page on the local Wi-Fi. Protected by a short code. Optional HTTPS for voice and install."""

    def __init__(self, app, port=None, code=None, bind=None, https_port=None, cert_folder=None):
        try:
            port = int(port if port is not None else app.cfg.get("phone_port", DEFAULT_PORT))
        except (TypeError, ValueError):
            port = DEFAULT_PORT
        if https_port is None:
            try:
                https_port = int(app.cfg.get("phone_https_port", DEFAULT_HTTPS_PORT))
            except (TypeError, ValueError, AttributeError):
                https_port = DEFAULT_HTTPS_PORT
        self.app = app
        self.port = port
        self.https_port = int(https_port or 0)
        self.cert_folder = cert_folder
        self.code = str(code if code is not None else app.cfg.get("phone_code", "") or "").strip().upper()
        self.bind = bind
        self.server = None
        self.https_server = None
        self.thread = None
        self.https_thread = None
        self.url = ""
        self.secure_url = ""
        self._phone_lock = threading.Lock()
        self._phone_pending = None

    def start(self):
        if self.port <= 0:
            return
        code = self.code or make_code()
        self.code = code
        app = self.app

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _raw(self, status, data, ctype, cache="no-store"):
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", cache)
                self.end_headers()
                self.wfile.write(data)

            def _json(self, status, payload):
                self._raw(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

            def _token(self, query, body):
                token = ""
                if isinstance(body, dict):
                    token = body.get("code", "")
                if not token:
                    token = (parse_qs(query).get("code") or [""])[0]
                if not token:
                    token = self.headers.get("X-Clicker-Code", "")
                return str(token or "").strip().upper()

            def _allowed(self, token):
                return bool(token) and token == self.server.clicker_code

            def _body(self):
                try:
                    length = int(self.headers.get("Content-Length", "0") or 0)
                except ValueError:
                    length = 0
                raw = self.rfile.read(length) if length > 0 else b""
                try:
                    data = json.loads(raw.decode("utf-8") or "{}")
                    return data if isinstance(data, dict) else {}
                except ValueError:
                    return {}

            def do_GET(self):
                url = urlparse(self.path)
                try:
                    from . import theme as theme_mod
                    pal = theme_mod.palette(getattr(getattr(self.server, "clicker_app", None), "cfg", None) or {})
                except Exception:
                    pal = None
                if url.path in ("/", "/index.html"):
                    app_obj = getattr(self.server, "clicker_app", None)
                    page = themed_page(getattr(self.server, "clicker_https_url", "") or "", pal,
                                       getattr(app_obj, "cfg", None) or {})
                    self._raw(200, page.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if url.path == "/manifest.webmanifest":
                    self._raw(200, json.dumps(manifest(pal)).encode("utf-8"), "application/manifest+json; charset=utf-8")
                    return
                if url.path == "/sw.js":
                    self._raw(200, SW_JS.encode("utf-8"), "application/javascript; charset=utf-8")
                    return
                if url.path == "/icon.svg":
                    self._raw(200, ICON_SVG.encode("utf-8"), "image/svg+xml", cache="public, max-age=86400")
                    return
                if url.path in ("/icon-192.png", "/icon-512.png"):
                    data = icon_png(192 if "192" in url.path else 512)
                    if not data:
                        self._json(404, {"ok": False, "error": "No icon"})
                        return
                    self._raw(200, data, "image/png", cache="public, max-age=86400")
                    return
                if url.path in ("/games", "/games/"):
                    code = (parse_qs(url.query).get("code") or [""])[0].strip().upper()
                    if code != self.server.clicker_code:
                        self._json(403, {"ok": False, "error": "Bad code"})
                        return
                    page = colorize_page(games_page_html(list_games(), code), pal)
                    self._raw(200, page.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if url.path in ("/workflows", "/workflows/"):
                    from . import workflows as workflows_mod
                    code = (parse_qs(url.query).get("code") or [""])[0].strip().upper()
                    if code != self.server.clicker_code:
                        self._json(403, {"ok": False, "error": "Bad code"})
                        return
                    app_obj = getattr(self.server, "clicker_app", None)
                    running_id = getattr(app_obj, "_workflow_id", "") if app_obj is not None else ""
                    page = colorize_page(workflows_page_html(workflows_mod.list_workflows(), code, running_id), pal)
                    self._raw(200, page.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if url.path in ("/schedule", "/schedule/"):
                    code = (parse_qs(url.query).get("code") or [""])[0].strip().upper()
                    if code != self.server.clicker_code:
                        self._json(403, {"ok": False, "error": "Bad code"})
                        return
                    tasks = []
                    store = getattr(self.server.clicker_app, "store", None)
                    if store is not None:
                        tasks = [r for r in store.list_reminders() if r.get("kind") == "routine"]
                    page = colorize_page(schedule_page_html(tasks, code), pal)
                    self._raw(200, page.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if url.path.startswith("/games/"):
                    parts = [unquote(p) for p in url.path.split("/") if p]
                    if len(parts) < 3 or parts[0] != "games" or parts[1].strip().upper() != self.server.clicker_code:
                        self._raw(403, b"Bad code", "text/plain; charset=utf-8")
                        return
                    root = games_root()
                    slug = parts[2]
                    available = {g["name"] for g in list_games(root)}
                    if slug not in available:
                        self._raw(404, b"Game not found", "text/plain; charset=utf-8")
                        return
                    folder = os.path.realpath(os.path.join(root, slug))
                    rel = parts[3:] or ["index.html"]
                    if rel == ["manifest.webmanifest"]:
                        title = next((g["title"] for g in list_games(root) if g["name"] == slug), slug)
                        data = json.dumps(game_manifest(parts[1].strip().upper(), slug, title))
                        self._raw(200, data.encode("utf-8"), "application/manifest+json; charset=utf-8")
                        return
                    if rel == ["sw.js"]:
                        self._raw(200, GAME_SW_JS.encode("utf-8"), "application/javascript; charset=utf-8")
                        return
                    target = os.path.realpath(os.path.join(folder, *rel))
                    if target != folder and not target.startswith(folder + os.sep):
                        self._raw(403, b"Not allowed", "text/plain; charset=utf-8")
                        return
                    if os.path.isdir(target):
                        target = os.path.join(target, "index.html")
                    if not os.path.isfile(target):
                        self._raw(404, b"File not found", "text/plain; charset=utf-8")
                        return
                    ctype = mimetypes.guess_type(target)[0] or "application/octet-stream"
                    if target.lower().endswith(".js"):
                        ctype = "application/javascript; charset=utf-8"
                    elif ctype.startswith("text/") and "charset" not in ctype:
                        ctype += "; charset=utf-8"
                    try:
                        with open(target, "rb") as f:
                            data = f.read()
                    except OSError:
                        self._raw(404, b"File not found", "text/plain; charset=utf-8")
                        return
                    if target.lower().endswith((".html", ".htm")):
                        title = next((g["title"] for g in list_games(root) if g["name"] == slug), slug)
                        text = inject_game_pwa(data.decode("utf-8", "replace"), parts[1].strip().upper(), slug, title)
                        data = text.encode("utf-8")
                        ctype = "text/html; charset=utf-8"
                        self._raw(200, data, ctype, cache="no-store")
                        return
                    self._raw(200, data, ctype)
                    return
                if url.path in ("/app.apk", "/clicker.apk"):
                    if not self._allowed(self._token(url.query, {})):
                        self._json(403, {"ok": False, "error": "Bad code"})
                        return
                    path = self.server.clicker_apk_path
                    if not path:
                        self._raw(404, b"Clicker.apk is not built yet. On the PC run: python make_apk.py",
                                  "text/plain; charset=utf-8")
                        return
                    try:
                        with open(path, "rb") as f:
                            data = f.read()
                    except OSError as exc:
                        self._json(404, {"ok": False, "error": "Could not read the app file: %s" % exc})
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/vnd.android.package-archive")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Content-Disposition", 'attachment; filename="Clicker.apk"')
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(data)
                    return
                if not self._allowed(self._token(url.query, {})):
                    self._json(403, {"ok": False, "error": "Bad code"})
                    return
                if url.path == "/api/status":
                    from . import personas as personas_mod
                    cfg_now = getattr(self.server.clicker_app, "cfg", None) or {}
                    self._json(200, {"ok": True, "busy": bool(getattr(self.server.clicker_app, "busy", False)),
                                      "name": "Clicker", "persona": personas_mod.persona_name(cfg_now),
                                      "voice": cfg_now.get("voice", "auto"),
                                      "avatar": config_mod.avatar_shape(cfg_now)})
                    return
                if url.path == "/api/mode":
                    cfg_now = getattr(self.server.clicker_app, "cfg", None) or {}
                    self._json(200, {"ok": True, "uncensored": bool(cfg_now.get("uncensored", False)),
                                      "provider": str(cfg_now.get("provider") or "free")})
                    return
                if url.path == "/api/ai":
                    from . import ai_accounts
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None) or {}
                    self._json(200, ai_accounts.model_catalog(cfg_now))
                    return
                if url.path == "/api/jarvis":
                    from . import agents as agents_mod, modes as modes_mod, suggestions as sug_mod
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None) or {}
                    agent_rows = []
                    try:
                        for agent in agents_mod.list_agents():
                            agent_rows.append({"name": agent.get("name", ""), "role": agent.get("role", ""),
                                               "instructions": agent.get("instructions", ""),
                                               "memory_count": len(agent.get("memory") or [])})
                    except Exception:
                        agent_rows = []
                    try:
                        sug_rows = [{"id": item.get("id", ""), "title": item.get("title", ""),
                                     "description": item.get("description", ""), "minutes": item.get("minutes", 5)}
                                    for item in sug_mod.generate(cfg=cfg_now) if not item.get("accepted")]
                    except Exception:
                        sug_rows = []
                    self._json(200, {
                        "ok": True,
                        "settings": {"action_mode": modes_mod.current_mode(cfg_now),
                                     "action_speed": modes_mod.current_speed(cfg_now),
                                     "safety_gate": bool(cfg_now.get("safety_gate", True))},
                        "agents": agent_rows,
                        "suggestions": sug_rows,
                    })
                    return
                if url.path == "/api/voices":
                    from . import personas as personas_mod
                    cfg_now = getattr(self.server.clicker_app, "cfg", None) or {}
                    choices = personas_mod.voice_choices(cfg_now, include_device=True)
                    self._json(200, {
                        "ok": True,
                        "voices": [{"key": k, "label": v} for k, v in choices.items()],
                        "builtin": [{"key": k, "label": v} for k, v in personas_mod.EDGE_VOICE_CHOICES.items()],
                        "selected": str(cfg_now.get("voice") or "auto"),
                        "persona": personas_mod.persona_name(cfg_now),
                        "persona_key": personas_mod.persona_key(cfg_now),
                        "personas": [{"key": k, "label": v["label"]} for k, v in personas_mod.PERSONAS.items()],
                        "custom": personas_mod.custom_voices(cfg_now),
                    })
                    return
                if url.path == "/api/anywhere":
                    from . import anywhere as anywhere_mod
                    st = anywhere_mod.get_status()
                    st.update({"ok": True, "url": anywhere_mod.public_url(self.server.clicker_code),
                               "has_helper": bool(anywhere_mod.find_cloudflared())})
                    self._json(200, st)
                    return
                if url.path == "/api/projects":
                    from . import github_tools
                    self._json(200, {"ok": True, "local": list_web_projects(),
                                      "published": github_tools.list_published()})
                    return
                if url.path == "/api/notebook":
                    from . import notebook as notebook_mod
                    self._json(200, {"ok": True, "notes": notebook_mod.list_notes(limit=100),
                                      "events": notebook_mod.list_events(limit=100),
                                      "missed": notebook_mod.missed_calls(limit=30),
                                      "unseen": len(notebook_mod.missed_calls(unseen_only=True, limit=100))})
                    return
                if url.path == "/api/phone/next":
                    phone_srv = getattr(self.server, "clicker_phone", None)
                    cmd = None
                    if phone_srv is not None:
                        with phone_srv._phone_lock:
                            pending = phone_srv._phone_pending
                            if pending is not None:
                                cmd = {"id": pending["id"], "action": pending["action"], "params": pending["params"]}
                    self._json(200, {"ok": True, "command": cmd})
                    return
                if url.path == "/api/workflows":
                    from . import workflows as workflows_mod
                    app_obj = getattr(self.server, "clicker_app", None)
                    running_id = getattr(app_obj, "_workflow_id", "") if app_obj is not None else ""
                    items = []
                    for item in workflows_mod.list_workflows():
                        row = dict(item)
                        row["running"] = bool(running_id and item.get("id") == running_id)
                        items.append(row)
                    self._json(200, {"ok": True, "workflows": items, "running": running_id})
                    return
                if url.path == "/api/tasks":
                    store = getattr(self.server.clicker_app, "store", None)
                    tasks = [r for r in store.list_reminders() if r.get("kind") == "routine"] if store is not None else []
                    self._json(200, {"ok": True, "tasks": [_task_json(t) for t in tasks]})
                    return
                if url.path == "/api/wake":
                    self._json(200, {
                        "ok": True,
                        "ip": get_lan_ip(),
                        "mac": get_mac(),
                        "port": self.server.clicker_port,
                        "steps": [
                            "Turn on Wake-on-LAN in the PC BIOS and in the network adapter: Device Manager > Network adapters > your adapter > Power Management > Allow this device to wake the computer.",
                            "Install a free Wake-on-LAN app on your phone (for example Wake On Lan by Mike Webb on Android) and enter the MAC address and IP shown here.",
                            "Make Clicker start with Windows: press Win+R, type shell:startup, press Enter, and put a shortcut to run.bat in that folder. Clicker starts again when the PC wakes.",
                            "Clicker answers only while it is running and the PC is on or awake. A fully shut-down PC needs the router or an always-on device to send the wake packet.",
                        ],
                    })
                    return
                self._json(404, {"ok": False, "error": "Unknown path"})

            def do_POST(self):
                url = urlparse(self.path)
                body = self._body()
                if not self._allowed(self._token(url.query, body)):
                    self._json(403, {"ok": False, "error": "Bad code"})
                    return
                if url.path == "/api/ask":
                    text = str(body.get("text", "")).strip()
                    if not text:
                        self._json(400, {"ok": False, "error": "Say something first."})
                        return
                    try:
                        if hasattr(app, "remote_ask"):
                            speaker = getattr(app, "speaker", None)
                            try:
                                reply = app.remote_ask(text, speaker=speaker)
                            except TypeError as exc:
                                if "speaker" not in str(exc):
                                    raise
                                reply = app.remote_ask(text)
                        else:
                            app.post(lambda t=text: app.request_from_bridge(t))
                            reply = "Sent to Clicker."
                    except Exception as exc:
                        self._json(500, {"ok": False, "error": str(exc)[:200]})
                        return
                    self._json(200, {"ok": True, "reply": reply})
                    return
                if url.path == "/api/workflows/add":
                    from . import workflows as workflows_mod
                    goal = str(body.get("goal", "")).strip()
                    if not goal:
                        self._json(400, {"ok": False, "error": "Tell Clicker what the workflow should do first."})
                        return
                    try:
                        entry = workflows_mod.create(goal, name=body.get("name", ""), repo=body.get("repo", ""),
                                                     folder=body.get("folder", ""))
                    except ValueError as exc:
                        self._json(400, {"ok": False, "error": str(exc)})
                        return
                    hook_app = getattr(self.server, "clicker_app", None)
                    if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "begin_workflow"):
                        hook_app.post(lambda w=entry["id"]: hook_app.begin_workflow(w))
                    self._json(200, {"ok": True, "workflow": entry})
                    return
                if url.path == "/api/workflows/control":
                    from . import workflows as workflows_mod
                    wid = str(body.get("id", "")).strip()
                    action = str(body.get("action", "")).strip().lower()
                    entry = workflows_mod.get(wid)
                    if not entry:
                        self._json(404, {"ok": False, "error": "No workflow has that id."})
                        return
                    hook_app = getattr(self.server, "clicker_app", None)
                    has_post = hook_app is not None and hasattr(hook_app, "post")
                    if action in ("run", "resume", "start"):
                        workflows_mod.update(wid, status="active", errors=0)
                        if has_post and hasattr(hook_app, "begin_workflow"):
                            hook_app.post(lambda w=wid: hook_app.begin_workflow(w))
                        message = "Workflow is active. It runs in turns with other active workflows."
                    elif action in ("pause", "hold"):
                        workflows_mod.set_status(wid, "paused", "Paused from phone.")
                        if has_post and hasattr(hook_app, "pause_workflow"):
                            hook_app.post(lambda w=wid: hook_app.pause_workflow(w))
                        message = "Workflow paused."
                    elif action in ("stop", "cancel"):
                        workflows_mod.set_status(wid, "stopped", "Stopped from phone.")
                        if has_post and hasattr(hook_app, "stop_workflow"):
                            hook_app.post(lambda w=wid: hook_app.stop_workflow(w))
                        message = "Workflow stopped."
                    elif action in ("delete", "remove"):
                        workflows_mod.delete(wid)
                        if has_post and hasattr(hook_app, "delete_workflow"):
                            hook_app.post(lambda w=wid: hook_app.delete_workflow(w))
                        self._json(200, {"ok": True, "message": "Workflow deleted.", "deleted": True})
                        return
                    else:
                        self._json(400, {"ok": False, "error": "Use run, pause, stop or delete."})
                        return
                    self._json(200, {"ok": True, "message": message, "workflow": workflows_mod.get(wid)})
                    return
                if url.path == "/api/tasks/add":
                    from . import memory as memory_mod
                    store = getattr(self.server.clicker_app, "store", None)
                    if store is None:
                        self._json(500, {"ok": False, "error": "Clicker is not ready."})
                        return
                    prompt = str(body.get("prompt", "")).strip()[:1200]
                    title = str(body.get("title", "")).strip()[:80]
                    time_text = str(body.get("time", "")).strip()
                    repeat = str(body.get("repeat", "daily")).strip().lower() or "daily"
                    date_text = str(body.get("date", "")).strip()
                    if not prompt and not title:
                        self._json(400, {"ok": False, "error": "Tell Clicker what to do first."})
                        return
                    if repeat not in ("daily", "weekdays", "weekly", "none"):
                        self._json(400, {"ok": False, "error": "Use daily, weekdays, weekly or once."})
                        return
                    try:
                        due = memory_mod.next_scheduled_due(time_text, repeat, date_text)
                        entry = store.add_reminder(title or prompt[:80], due.isoformat(), repeat,
                                                   kind="routine", prompt=prompt or title)
                    except Exception as exc:
                        self._json(400, {"ok": False, "error": str(exc)[:200]})
                        return
                    self._json(200, {"ok": True, "task": _task_json(entry)})
                    return
                if url.path == "/api/tasks/delete":
                    store = getattr(self.server.clicker_app, "store", None)
                    rid = str(body.get("id", "")).strip()
                    entry = store.get_reminder(rid) if store is not None else None
                    if not entry or entry.get("kind") != "routine":
                        self._json(404, {"ok": False, "error": "No scheduled task has that id."})
                        return
                    store.delete_reminder(rid)
                    self._json(200, {"ok": True})
                    return
                if url.path == "/api/tasks/run":
                    hook_app = self.server.clicker_app
                    store = getattr(hook_app, "store", None)
                    rid = str(body.get("id", "")).strip()
                    entry = store.get_reminder(rid) if store is not None else None
                    if not entry or entry.get("kind") != "routine":
                        self._json(404, {"ok": False, "error": "No scheduled task has that id."})
                        return
                    if not (hasattr(hook_app, "post") and hasattr(hook_app, "start_routine")):
                        self._json(500, {"ok": False, "error": "Clicker cannot start tasks right now."})
                        return
                    hook_app.post(lambda e=entry: hook_app.start_routine(e))
                    self._json(200, {"ok": True})
                    return
                if url.path == "/api/make_game":
                    idea = str(body.get("idea", "")).strip()
                    title = str(body.get("title", "")).strip()
                    if not idea:
                        self._json(400, {"ok": False, "error": "Tell Clicker your game idea first."})
                        return
                    try:
                        info = make_game_from_phone(idea, title)
                    except Exception as exc:
                        self._json(500, {"ok": False, "error": "Could not make the game: %s" % str(exc)[:160]})
                        return
                    base = "/games/%s/%s/" % (quote(self.server.clicker_code, safe=""), quote(info["name"], safe=""))
                    self._json(200, {"ok": True, "game": {
                        "name": info["name"], "title": info["title"], "folder": info["folder"],
                        "open": base + "index.html", "install": base + "index.html?install=1",
                    }})
                    return
                if url.path == "/api/games/remake":
                    source = str(body.get("source", "")).strip()
                    title = str(body.get("title", "")).strip()
                    idea = str(body.get("idea", "")).strip()
                    if not source:
                        self._json(400, {"ok": False, "error": "Pick a game to remake first."})
                        return
                    try:
                        info = remake_game_from_phone(source, title, idea)
                    except ValueError as exc:
                        self._json(400, {"ok": False, "error": str(exc)[:200]})
                        return
                    except Exception as exc:
                        self._json(500, {"ok": False, "error": "Could not remake the game: %s" % str(exc)[:160]})
                        return
                    base = "/games/%s/%s/" % (quote(self.server.clicker_code, safe=""), quote(info["name"], safe=""))
                    self._json(200, {"ok": True, "game": {
                        "name": info["name"], "title": info["title"], "folder": info["folder"],
                        "source": info.get("source", ""), "levels": info.get("levels", 0),
                        "open": base + "index.html", "install": base + "index.html?install=1",
                    }})
                    return
                if url.path == "/api/tts":
                    text = str(body.get("text", "")).strip()
                    if not text:
                        self._json(400, {"ok": False, "error": "No text to speak."})
                        return
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None) or {}
                    voice = str(body.get("voice") or cfg_now.get("voice") or "auto").strip().lower()
                    try:
                        audio = synth_voice(text, voice, cfg_now)
                    except Exception as exc:
                        self._json(500, {"ok": False, "error": str(exc)[:180]})
                        return
                    self._raw(200, audio, "audio/mpeg", cache="no-store")
                    return
                if url.path == "/api/notebook":
                    from . import notebook as notebook_mod
                    self._json(200, {"ok": True, "notes": notebook_mod.list_notes(limit=100),
                                      "events": notebook_mod.list_events(limit=100),
                                      "missed": notebook_mod.missed_calls(limit=30),
                                      "unseen": len(notebook_mod.missed_calls(unseen_only=True, limit=100))})
                    return
                if url.path == "/api/notes/add":
                    from . import notebook as notebook_mod
                    try:
                        entry = notebook_mod.add_note(body.get("text", ""), kind=body.get("kind", "note"), source="phone")
                    except ValueError as exc:
                        self._json(400, {"ok": False, "error": str(exc)})
                        return
                    self._json(200, {"ok": True, "note": entry})
                    return
                if url.path == "/api/notes/delete":
                    from . import notebook as notebook_mod
                    self._json(200, {"ok": notebook_mod.delete_note(body.get("id", "")), "deleted": True})
                    return
                if url.path == "/api/events/add":
                    from . import notebook as notebook_mod
                    try:
                        entry = notebook_mod.add_event(body.get("title", ""), body.get("start", ""),
                                                       body.get("end", ""), body.get("location", ""), body.get("notes", ""))
                    except ValueError as exc:
                        self._json(400, {"ok": False, "error": str(exc)})
                        return
                    self._json(200, {"ok": True, "event": entry})
                    return
                if url.path == "/api/events/delete":
                    from . import notebook as notebook_mod
                    self._json(200, {"ok": notebook_mod.delete_event(body.get("id", "")), "deleted": True})
                    return
                if url.path == "/api/missed/sync":
                    from . import notebook as notebook_mod
                    calls = body.get("calls")
                    if not isinstance(calls, list):
                        self._json(400, {"ok": False, "error": "Give a list of missed calls."})
                        return
                    added = 0
                    for call in calls[:100]:
                        if not isinstance(call, dict):
                            continue
                        try:
                            _, is_new = notebook_mod.add_missed_call(call.get("number", ""), call.get("name", ""),
                                                                    call.get("when", call.get("date", "")), source="phone")
                            if is_new:
                                added += 1
                        except ValueError:
                            continue
                    self._json(200, {"ok": True, "added": added, "unseen": len(notebook_mod.missed_calls(unseen_only=True, limit=100))})
                    return
                if url.path == "/api/missed/seen":
                    from . import notebook as notebook_mod
                    ids = body.get("ids") if isinstance(body.get("ids"), list) else None
                    self._json(200, {"ok": True, "marked": notebook_mod.mark_missed_seen(ids)})
                    return
                if url.path == "/api/avatar":
                    shape = str(body.get("avatar") or "").strip().lower()
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None)
                    if not isinstance(cfg_now, dict):
                        self._json(500, {"ok": False, "error": "Clicker config is not ready."})
                        return
                    if shape not in config_mod.AVATAR_SHAPES:
                        self._json(400, {"ok": False, "error": "Pick orb, hexagon, diamond, star, shield or robot."})
                        return
                    cfg_now["avatar"] = shape
                    try:
                        config_mod.save_config(cfg_now)
                    except OSError as exc:
                        self._json(500, {"ok": False, "error": "Could not save avatar: %s" % exc})
                        return
                    app_obj = getattr(self.server, "clicker_app", None)
                    pet = getattr(app_obj, "pet", None)
                    if pet is not None and hasattr(pet, "set_shape"):
                        try:
                            pet.set_shape(shape)
                        except Exception:
                            pass
                    self._json(200, {"ok": True, "avatar": shape})
                    return
                if url.path == "/api/device/status":
                    from . import devices as devices_mod
                    try:
                        data_now = dict(body.get("data")) if isinstance(body.get("data"), dict) else {}
                        data_now["ip"] = str(getattr(self, "client_address", [""])[0] or "")
                        entry = devices_mod.report_device(
                            body.get("device_id") or body.get("id") or "phone", body.get("name", ""),
                            body.get("kind", "phone"), body.get("platform", ""), data_now)
                    except ValueError as exc:
                        self._json(400, {"ok": False, "error": str(exc)})
                        return
                    self._json(200, {"ok": True, "device": entry})
                    return
                if url.path == "/api/voices/select":
                    from . import personas as personas_mod
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None)
                    if not isinstance(cfg_now, dict):
                        self._json(500, {"ok": False, "error": "Clicker config is not ready."})
                        return
                    voice = str(body.get("voice") or "auto").strip().lower()
                    if voice not in personas_mod.voice_choices(cfg_now, include_device=True):
                        self._json(400, {"ok": False, "error": "That voice is not in the list."})
                        return
                    cfg_now["voice"] = voice
                    try:
                        config_mod.save_config(cfg_now)
                    except OSError as exc:
                        self._json(500, {"ok": False, "error": "Could not save voice: %s" % exc})
                        return
                    self._json(200, {"ok": True, "selected": voice})
                    return
                if url.path == "/api/voices/save":
                    from . import personas as personas_mod
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None)
                    if not isinstance(cfg_now, dict):
                        self._json(500, {"ok": False, "error": "Clicker config is not ready."})
                        return
                    name = str(body.get("name", "")).strip()
                    base = str(body.get("base") or "auto").strip().lower()
                    try:
                        key, label = personas_mod.add_custom_voice(cfg_now, name, base, body.get("rate", 1.0), body.get("pitch", 0))
                        config_mod.save_config(cfg_now)
                    except ValueError as exc:
                        self._json(400, {"ok": False, "error": str(exc)})
                        return
                    except OSError as exc:
                        self._json(500, {"ok": False, "error": "Could not save voice: %s" % exc})
                        return
                    self._json(200, {"ok": True, "key": key, "label": label,
                                      "custom": personas_mod.custom_voices(cfg_now)})
                    return
                if url.path == "/api/persona":
                    from . import personas as personas_mod
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None)
                    if not isinstance(cfg_now, dict):
                        self._json(500, {"ok": False, "error": "Clicker config is not ready."})
                        return
                    key = str(body.get("persona") or "").strip().lower()
                    if key not in personas_mod.PERSONAS:
                        self._json(400, {"ok": False, "error": "That assistant style is not in the list."})
                        return
                    cfg_now["persona"] = key
                    try:
                        config_mod.save_config(cfg_now)
                    except OSError as exc:
                        self._json(500, {"ok": False, "error": "Could not save assistant style: %s" % exc})
                        return
                    info = personas_mod.PERSONAS[key]
                    self._json(200, {"ok": True, "persona": key, "name": info["name"], "label": info["label"]})
                    return
                if url.path == "/api/mode":
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None)
                    if not isinstance(cfg_now, dict):
                        self._json(500, {"ok": False, "error": "Clicker config is not ready."})
                        return
                    value = body.get("uncensored", False)
                    if isinstance(value, str):
                        value = value.strip().lower() in ("1", "true", "yes", "on")
                    cfg_now["uncensored"] = bool(value)
                    try:
                        config_mod.save_config(cfg_now)
                    except OSError as exc:
                        self._json(500, {"ok": False, "error": "Could not save mode: %s" % exc})
                        return
                    self._json(200, {"ok": True, "uncensored": bool(cfg_now["uncensored"]),
                                      "message": ("Uncensored mode saved: ON. Provider filters can still refuse some things; "
                                                  "use Ollama uncensored on your PC for the least filtered help. "
                                                  "Hard safety limits remain.")})
                    return
                if url.path == "/api/theme":
                    from . import theme as theme_mod
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None)
                    if not isinstance(cfg_now, dict):
                        self._json(500, {"ok": False, "error": "Clicker config is not ready."})
                        return
                    key = theme_mod.normalize_key(body.get("accent"))
                    if not key:
                        self._json(400, {"ok": False, "error": "Pick a color like #ff8800 or a named theme."})
                        return
                    cfg_now["accent"] = key
                    try:
                        config_mod.save_config(cfg_now)
                    except OSError as exc:
                        self._json(500, {"ok": False, "error": "Could not save color: %s" % exc})
                        return
                    pal = theme_mod.set_accent(cfg_now)
                    try:
                        from . import overlay as overlay_mod, panel as panel_mod
                        overlay_mod.apply_theme(pal)
                        panel_mod.apply_theme(pal)
                        app_obj = getattr(self.server, "clicker_app", None)
                        bar = getattr(app_obj, "bar", None)
                        if bar is not None and hasattr(bar, "apply_theme"):
                            bar.apply_theme(pal)
                    except Exception:
                        pass
                    self._json(200, {"ok": True, "accent": key, "palette": pal})
                    return
                if url.path == "/api/phone/done":
                    phone_srv = getattr(self.server, "clicker_phone", None)
                    cid = str(body.get("id") or "")
                    result = str(body.get("result") or "")[:20000]
                    matched = False
                    event = None
                    if phone_srv is not None:
                        with phone_srv._phone_lock:
                            pending = phone_srv._phone_pending
                            if pending is not None and pending["id"] == cid:
                                pending["result"] = result
                                event = pending["event"]
                                matched = True
                    if matched:
                        event.set()
                        self._json(200, {"ok": True})
                    else:
                        self._json(404, {"ok": False, "error": "No matching phone command."})
                    return
                if url.path == "/api/anywhere/start":
                    from . import anywhere as anywhere_mod
                    port = getattr(self.server, "clicker_port", 0) or self.server.server_address[1]
                    st = anywhere_mod.start_tunnel(port)
                    st.update({"ok": True, "url": anywhere_mod.public_url(self.server.clicker_code)})
                    self._json(200, st)
                    return
                if url.path == "/api/anywhere/stop":
                    from . import anywhere as anywhere_mod
                    anywhere_mod.stop_tunnel()
                    self._json(200, {"ok": True, "status": "stopped", "url": ""})
                    return
                if url.path == "/api/projects/publish":
                    from . import github_tools
                    cfg_now = getattr(getattr(self.server, "clicker_app", None), "cfg", None) or {}
                    if not cfg_now.get("allow_commands", True):
                        self._json(403, {"ok": False, "message": "Running commands is turned off in Clicker settings. Turn it on to use GitHub."})
                        return
                    raw_folder = str(body.get("folder") or "").strip()
                    real = os.path.realpath(raw_folder) if raw_folder else ""
                    allowed = [os.path.realpath(games_root()), os.path.realpath(projects_root())]
                    if not real or not any(real == r or real.startswith(r + os.sep) for r in allowed) or not os.path.isdir(real):
                        self._json(400, {"ok": False, "message": "Pick one of your projects or games from the list."})
                        return
                    try:
                        result = github_tools.publish_phone_project(
                            real, repo=str(body.get("repo") or "").strip(),
                            title=str(body.get("title") or "").strip()[:60], confirm=lambda _m: True)
                    except Exception as exc:
                        self._json(500, {"ok": False, "message": "Publish problem: %s" % str(exc)[:200]})
                        return
                    self._json(200 if result.get("ok") else 400, result)
                    return
                if url.path == "/api/ai/select":
                    from . import ai_accounts
                    app_obj = getattr(self.server, "clicker_app", None)
                    cfg_now = getattr(app_obj, "cfg", None)
                    if not isinstance(cfg_now, dict):
                        self._json(500, {"ok": False, "error": "Clicker config is not ready.", "message": "Clicker config is not ready."})
                        return
                    provider = str(body.get("provider") or "").strip().lower()
                    model = str(body.get("model") or "").strip()
                    surface = str(body.get("surface") or "pc").strip().lower()
                    if surface not in ("pc", "phone"):
                        surface = "pc"
                    result = ai_accounts.switch_model(cfg_now, provider, model, surface=surface)
                    if not result.get("ok"):
                        msg = result.get("message") or "Could not switch the model."
                        self._json(400, {"ok": False, "error": msg, "message": msg})
                        return
                    try:
                        catalog = ai_accounts.model_catalog(cfg_now)
                    except Exception:
                        catalog = {}
                    self._json(200, {"ok": True, "provider": result.get("provider"), "model": result.get("model"),
                                      "message": result.get("message"), "catalog": catalog})
                    return
                if url.path == "/api/ai/login":
                    from . import ai_accounts
                    provider = str(body.get("provider") or "").strip().lower()
                    result = ai_accounts.start_login(provider)
                    msg = result.get("message") or ""
                    if not result.get("ok"):
                        self._json(400, {"ok": False, "error": msg, "message": msg})
                        return
                    self._json(200, {"ok": True, "message": msg})
                    return
                if url.path == "/api/ai/key":
                    from . import ai_accounts
                    app_obj = getattr(self.server, "clicker_app", None)
                    cfg_now = getattr(app_obj, "cfg", None)
                    if not isinstance(cfg_now, dict):
                        self._json(500, {"ok": False, "error": "Clicker config is not ready.", "message": "Clicker config is not ready."})
                        return
                    result = ai_accounts.save_gemini_key(cfg_now, body.get("api_key", ""))
                    msg = result.get("message") or ""
                    if not result.get("ok"):
                        self._json(400, {"ok": False, "error": msg, "message": msg})
                        return
                    self._json(200, {"ok": True, "message": msg})
                    return
                if url.path == "/api/jarvis/settings":
                    from . import modes as modes_mod
                    app_obj = getattr(self.server, "clicker_app", None)
                    cfg_now = getattr(app_obj, "cfg", None)
                    if not isinstance(cfg_now, dict):
                        self._json(500, {"ok": False, "error": "Clicker config is not ready."})
                        return
                    mode = body.get("action_mode", modes_mod.current_mode(cfg_now))
                    fresh_mode = modes_mod.normalize_mode(mode)
                    speed = str(body.get("action_speed", modes_mod.current_speed(cfg_now)) or "").strip().lower()
                    if speed not in modes_mod.SPEEDS:
                        self._json(400, {"ok": False, "error": "Use deliberate, balanced or fast for the action speed."})
                        return
                    gate = body.get("safety_gate", cfg_now.get("safety_gate", True))
                    if isinstance(gate, str):
                        gate = gate.strip().lower() in ("1", "true", "yes", "on")
                    cfg_now["action_mode"] = fresh_mode
                    cfg_now["action_speed"] = speed
                    cfg_now["safety_gate"] = bool(gate)
                    try:
                        config_mod.save_config(cfg_now)
                    except OSError as exc:
                        self._json(500, {"ok": False, "error": "Could not save settings: %s" % exc})
                        return
                    msg = ("Jarvis settings saved. Mode: %s. Speed: %s. Safety gate: %s."
                           % (fresh_mode, speed, "on" if cfg_now["safety_gate"] else "off"))
                    self._json(200, {"ok": True, "settings": {"action_mode": fresh_mode, "action_speed": speed,
                                                              "safety_gate": cfg_now["safety_gate"]}, "message": msg})
                    return
                if url.path == "/api/jarvis/agents":
                    from . import agents as agents_mod
                    app_obj = getattr(self.server, "clicker_app", None)
                    cfg_now = getattr(app_obj, "cfg", None) or {}
                    action = str(body.get("action") or "list").strip().lower()
                    name = str(body.get("name") or body.get("id") or "").strip()
                    if action in ("create", "add", "new"):
                        try:
                            agent = agents_mod.create_agent(body.get("name", ""), body.get("instructions", ""),
                                                            body.get("role", ""), body.get("color", ""), cfg=cfg_now)
                        except ValueError as exc:
                            self._json(400, {"ok": False, "error": str(exc)})
                            return
                        self._json(200, {"ok": True, "message": "Created agent %s." % agent.get("name", ""),
                                          "agent": {"name": agent.get("name", ""), "role": agent.get("role", ""), "memory_count": 0}})
                        return
                    if action in ("remember", "memory"):
                        try:
                            agents_mod.remember(name, body.get("text", ""))
                        except ValueError as exc:
                            self._json(400, {"ok": False, "error": str(exc)})
                            return
                        self._json(200, {"ok": True, "message": "Saved a memory for %s." % name})
                        return
                    if action in ("delete", "remove"):
                        removed = agents_mod.delete_agent(name)
                        if not removed:
                            self._json(404, {"ok": False, "error": "No agent has that name."})
                            return
                        self._json(200, {"ok": True, "message": "Deleted agent %s." % removed.get("name", name)})
                        return
                    if action in ("ask", "chat", "talk"):
                        agent = agents_mod.get_agent(name)
                        if not agent:
                            self._json(404, {"ok": False, "error": "No agent has that name."})
                            return
                        text = str(body.get("text") or body.get("message") or "").strip()
                        if not text:
                            self._json(400, {"ok": False, "error": "Type a message first."})
                            return
                        agent_name = agent.get("name", name)
                        prompt = ("Talk to my named agent %s. Use agents action get with name %s and action recall to load its instructions and memory. "
                                  "Follow its role and instructions. Answer my message below in its voice. Then save our turn with agents action log "
                                  "(name %s, question and answer).\n\nMy message: %s") % (agent_name, agent_name, agent_name, text)
                        try:
                            if hasattr(app_obj, "remote_ask"):
                                try:
                                    reply = app_obj.remote_ask(prompt, speaker=getattr(app_obj, "speaker", None))
                                except TypeError as exc:
                                    if "speaker" not in str(exc):
                                        raise
                                    reply = app_obj.remote_ask(prompt)
                            else:
                                self._json(200, {"ok": True, "reply": prompt})
                                return
                        except Exception as exc:
                            self._json(500, {"ok": False, "error": str(exc)[:200]})
                            return
                        self._json(200, {"ok": True, "reply": reply})
                        return
                    rows = [{"name": a.get("name", ""), "role": a.get("role", ""),
                             "memory_count": len(a.get("memory") or [])} for a in agents_mod.list_agents()]
                    self._json(200, {"ok": True, "agents": rows})
                    return
                if url.path == "/api/jarvis/suggestions":
                    from . import suggestions as sug_mod
                    app_obj = getattr(self.server, "clicker_app", None)
                    cfg_now = getattr(app_obj, "cfg", None) or {}
                    action = str(body.get("action") or "list").strip().lower()
                    sid = str(body.get("id") or "").strip()
                    if action in ("do", "accept", "run", "start"):
                        item = sug_mod._find(sid)
                        if item is None:
                            sug_mod.generate(cfg=cfg_now)
                            item = sug_mod._find(sid)
                        if item is None:
                            self._json(404, {"ok": False, "error": "No suggestion has that id."})
                            return
                        sug_mod.accept(sid, cfg=cfg_now)
                        prompt = item.get("prompt") or item.get("title", "")
                        if app_obj is not None and hasattr(app_obj, "post") and hasattr(app_obj, "start_task"):
                            app_obj.post(lambda p=prompt: app_obj.start_task(p, prompt_bar=False))
                            msg = "Started suggestion: %s." % item.get("title", "")
                        else:
                            msg = "Suggestion is ready: %s" % item.get("title", "")
                        self._json(200, {"ok": True, "message": msg})
                        return
                    if action in ("adjust", "change", "edit"):
                        item = sug_mod.adjust(sid, body.get("change", "") or body.get("text", ""))
                        if item is None:
                            self._json(404, {"ok": False, "error": "No suggestion has that id."})
                            return
                        self._json(200, {"ok": True, "message": "Adjusted suggestion: %s" % item.get("description", "")})
                        return
                    if action in ("dismiss", "nah", "no", "skip"):
                        item = sug_mod.dismiss(sid)
                        if item is None:
                            self._json(404, {"ok": False, "error": "No suggestion has that id."})
                            return
                        self._json(200, {"ok": True, "message": "Dismissed suggestion: %s." % item.get("title", "")})
                        return
                    if action in ("reset", "clear"):
                        msg = sug_mod.execute_suggestions({"action": "reset"}, cfg=cfg_now)
                        self._json(200, {"ok": True, "message": msg})
                        return
                    rows = [{"id": i.get("id", ""), "title": i.get("title", ""), "description": i.get("description", ""),
                             "minutes": i.get("minutes", 5)} for i in sug_mod.generate(cfg=cfg_now) if not i.get("accepted")]
                    self._json(200, {"ok": True, "suggestions": rows})
                    return
                if url.path == "/api/stop":
                    app.post(app.cancel_running)
                    self._json(200, {"ok": True})
                    return
                if url.path == "/api/panel":
                    app.post(app.open_panel)
                    self._json(200, {"ok": True})
                    return
                self._json(404, {"ok": False, "error": "Unknown path"})

        ip = self.bind or get_lan_ip() or "127.0.0.1"
        if ip.startswith("127."):
            ip = "127.0.0.1"
        host = "127.0.0.1" if ip == "127.0.0.1" else ip
        try:
            server = ThreadingHTTPServer((ip, self.port), Handler)
        except OSError as exc:
            print("Phone remote is off:", exc)
            self.server = None
            return
        self.server = server
        server.handle_error = lambda request, client_address: None
        server.clicker_code = code
        server.clicker_app = app
        server.clicker_phone = self
        server.clicker_port = server.server_address[1]
        server.clicker_https_url = ""
        server.clicker_apk_path = apk_path()
        self.port = server.server_address[1]
        self.url = "http://%s:%d/?code=%s" % (host, self.port, code)

        try:
            https_port = int(self.https_port or 0)
        except (TypeError, ValueError):
            https_port = 0
        if https_port > 0 and https_port != self.port:
            cert = ensure_cert(ip, self.cert_folder)
            if cert is None:
                print("Phone secure link is off: openssl was not found.")
            else:
                hserver = None
                try:
                    hserver = ThreadingHTTPServer((ip, https_port), Handler)
                    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    ctx.load_cert_chain(cert[0], cert[1])
                    hserver.socket = ctx.wrap_socket(hserver.socket, server_side=True)
                except Exception as exc:
                    print("Phone secure link is off:", exc)
                    if hserver is not None:
                        try:
                            hserver.server_close()
                        except Exception:
                            pass
                    hserver = None
                if hserver is not None:
                    hserver.handle_error = lambda request, client_address: None
                    hserver.clicker_code = code
                    hserver.clicker_app = app
                    hserver.clicker_phone = self
                    hserver.clicker_port = self.port
                    hserver.clicker_https_url = "https://%s:%d/?code=%s" % (host, https_port, code)
                    hserver.clicker_apk_path = apk_path()
                    self.https_server = hserver
                    self.secure_url = hserver.clicker_https_url
                    server.clicker_https_url = self.secure_url
                    self.https_thread = threading.Thread(target=hserver.serve_forever, daemon=True)
                    self.https_thread.start()

        self.thread = threading.Thread(target=server.serve_forever, daemon=True)
        self.thread.start()
        print("Phone remote: %s (open this on your phone on the same Wi-Fi)" % self.url)
        if self.secure_url:
            print("Phone secure link (voice and app install, Android Chrome): %s" % self.secure_url)

    def phone_command(self, action, params=None, timeout=25):
        """Ask the connected Android phone to run one command and wait for its answer."""
        if self.server is None:
            return "The phone remote is off. Turn on the phone port in Clicker Settings."
        action = str(action or "status").strip().lower()
        try:
            timeout = max(5, min(60, int(timeout or 25)))
        except (TypeError, ValueError):
            timeout = 25
        pending = {"id": secrets.token_hex(6), "action": action, "params": dict(params or {}),
                   "event": threading.Event(), "result": None}
        with self._phone_lock:
            self._phone_pending = pending
        got = pending["event"].wait(timeout)
        with self._phone_lock:
            if self._phone_pending is pending:
                self._phone_pending = None
            result = pending.get("result")
        if got and result is not None:
            return str(result)
        return ("The phone did not answer. Keep the Clicker Android app open on the phone and connected to this PC. "
                "For tapping and reading screens, turn on Phone control (Accessibility) on the phone page.")

    def stop(self):
        try:
            from . import anywhere as anywhere_mod
            st = anywhere_mod.get_status()
            if st.get("port") == self.port and st.get("status") in ("starting", "running"):
                anywhere_mod.stop_tunnel()
        except Exception:
            pass
        for attr in ("https_server", "server"):
            server = getattr(self, attr, None)
            setattr(self, attr, None)
            if server is not None:
                try:
                    server.shutdown()
                    server.server_close()
                except Exception:
                    pass
