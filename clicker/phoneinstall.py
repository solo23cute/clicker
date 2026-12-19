"""Make a web project installable on a phone (PWA manifest, service worker and Install button)."""

import html
import json
import os
import re

PWA_SW = """const CACHE = 'clicker-project-v1';
self.addEventListener('install', (e) => { self.skipWaiting(); });
self.addEventListener('activate', (e) => { e.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  e.respondWith(
    fetch(req).then((res) => {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
      return res;
    }).catch(() => caches.match(req))
  );
});
"""

PWA_JS = r"""(function(){
if ('serviceWorker' in navigator) { try { navigator.serviceWorker.register('sw.js').catch(function(){}); } catch(e){} }
if (document.getElementById('clicker-install-bar')) return;
var promptEvent = null;
var bar = document.createElement('div');
bar.id = 'clicker-install-bar';
bar.style.cssText = 'position:fixed;right:10px;bottom:10px;z-index:99999;display:flex;gap:8px;align-items:center;font-family:Segoe UI,Arial,sans-serif';
var btn = document.createElement('button');
btn.id = 'clicker-install';
btn.type = 'button';
btn.textContent = 'Install app';
btn.style.cssText = 'background:#0e7490;color:#fff;border:1px solid #22d3ee;border-radius:999px;padding:10px 14px;font-size:14px;font-weight:700;box-shadow:0 4px 14px rgba(0,0,0,.35)';
bar.appendChild(btn);
function addBar(){ if (!document.body.contains(bar)) document.body.appendChild(bar); }
if (document.body) addBar(); else document.addEventListener('DOMContentLoaded', addBar);
function help(){
  alert('Install this project on your phone:\n\nAndroid Chrome: tap the three dots, then Install app or Add to Home screen.\niPhone Safari: tap Share, then Add to Home Screen.');
}
btn.addEventListener('click', function(){
  if (promptEvent) { promptEvent.prompt(); promptEvent = null; return; }
  help();
});
window.addEventListener('beforeinstallprompt', function(e){
  e.preventDefault();
  promptEvent = e;
  btn.textContent = 'Install app';
  btn.style.background = '#16a34a';
});
window.addEventListener('appinstalled', function(){ btn.textContent = 'Installed'; bar.style.display = 'none'; });
})();
"""


def _title_from_index(page, fallback):
    match = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
    if match:
        title = re.sub(r"\s+", " ", match.group(1)).strip()
        if title:
            return title[:60]
    return (fallback or "My project")[:60]


def _make_icons(folder):
    try:
        from . import phone as phone_mod
        for size in (192, 512):
            data = phone_mod.icon_png(size)
            if data:
                with open(os.path.join(folder, "icon-%d.png" % size), "wb") as f:
                    f.write(data)
    except Exception:
        pass
    return os.path.isfile(os.path.join(folder, "icon-192.png")) and os.path.isfile(os.path.join(folder, "icon-512.png"))


def prepare_phone_install(folder, title=""):
    """Add manifest, service worker, icons and an Install button to a web project folder.

    Returns {'folder','title','changed','manifest'} or raises ValueError when there is no index.html.
    """
    folder = os.path.abspath(str(folder or ""))
    if not os.path.isdir(folder):
        raise ValueError("That project folder does not exist: %s" % folder)
    index = os.path.join(folder, "index.html")
    if not os.path.isfile(index):
        raise ValueError("This project needs an index.html web page at the top of its folder to install on a phone. "
                         "Ask Clicker to add one or make the project a web app.")
    try:
        with open(index, encoding="utf-8") as f:
            page = f.read()
    except OSError as exc:
        raise ValueError("Could not read index.html: %s" % exc)
    title = _title_from_index(page, title or os.path.basename(folder))
    has_manifest = bool(re.search(r"<link[^>]+rel=[\"'][^\"']*manifest", page, re.I))
    changed = False
    if not has_manifest:
        icons_ok = _make_icons(folder)
        manifest = {
            "name": title,
            "short_name": title[:12],
            "description": title + " - made with Clicker",
            "start_url": "./",
            "scope": "./",
            "display": "standalone",
            "orientation": "any",
            "background_color": "#04121f",
            "theme_color": "#04121f",
        }
        if icons_ok:
            manifest["icons"] = [
                {"src": "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
            ]
        with open(os.path.join(folder, "manifest.webmanifest"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        with open(os.path.join(folder, "sw.js"), "w", encoding="utf-8") as f:
            f.write(PWA_SW)
        head = ('<link rel="manifest" href="manifest.webmanifest">'
                '<meta name="theme-color" content="#04121f">'
                '<meta name="mobile-web-app-capable" content="yes">'
                '<meta name="apple-mobile-web-app-capable" content="yes">')
        if icons_ok:
            head += '<link rel="apple-touch-icon" href="icon-192.png">'
        if "</head>" in page.lower():
            idx = page.lower().find("</head>")
            page = page[:idx] + head + page[idx:]
        else:
            page = head + page
        script = "<script>\n" + PWA_JS + "\n</script>\n"
        if "</body>" in page.lower():
            idx = page.lower().rfind("</body>")
            page = page[:idx] + script + page[idx:]
        else:
            page = page + script
        try:
            with open(index, "w", encoding="utf-8") as f:
                f.write(page)
        except OSError as exc:
            raise ValueError("Could not update index.html: %s" % exc)
        changed = True
    return {"folder": folder, "title": title, "changed": changed,
            "manifest": os.path.join(folder, "manifest.webmanifest")}
