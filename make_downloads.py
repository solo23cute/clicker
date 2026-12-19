"""Build the GitHub Pages download pages and QR codes for Clicker.

Run: python make_downloads.py
Writes docs/ (for GitHub Pages) and copy QR images into the repo root and dist/.
"""

import base64
import html
import io
import json
import os

from clicker import phone

BASE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(BASE, "docs")
DIST = os.path.join(BASE, "dist")
REPO = "https://github.com/solo23cute/clicker"
PAGES = "https://solo23cute.github.io/clicker/"
APK_URL = REPO + "/raw/main/downloads/Clicker.apk"
IOS_URL = PAGES + "ios.html"
MAC_URL = REPO + "#run-clicker-on-mac-from-github"
SOURCE_ZIP = REPO + "/archive/refs/heads/main.zip"
EXT_ZIP = REPO + "/raw/main/downloads/ClickerChromeExtension.zip"


def qr(data, path, box_size=8):
    raw = phone.qr_png(data, box_size=box_size, border=3)
    if not raw:
        raise SystemExit("The qrcode package is missing. Run: python -m pip install qrcode pillow")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(raw)
    return raw


def index_page():
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="canonical" href="__IOS__">
<title>Download Clicker for Android, iPhone and Mac</title>
<style>
*{box-sizing:border-box}body{margin:0;padding:20px;font-family:'Segoe UI',system-ui,Arial,sans-serif;
background:radial-gradient(circle at 50% -10%,#0e4a63 0,transparent 55%),#030a14;color:#e6fbff;min-height:100vh}
main{max-width:860px;margin:auto}h1{color:#22d3ee;font-size:28px;margin:6px 0}h2{color:#22d3ee;font-size:20px;margin-top:0}
p,li{color:#c7f4ff;line-height:1.55}.card{background:#0b1f33;border:1px solid rgba(34,211,238,.35);border-radius:18px;padding:18px;margin:14px 0}
.row{display:flex;flex-wrap:wrap;gap:16px;align-items:center}.qr{background:#fff;padding:10px;border-radius:12px;display:inline-block}
.qr img{display:block;width:190px;height:190px;image-rendering:pixelated}.btn{display:inline-block;background:#0e7490;color:#fff;
border-radius:999px;padding:12px 18px;font-weight:700;text-decoration:none;margin:6px 8px 6px 0}.btn.alt{background:#164e63}
code{background:#04121f;padding:2px 6px;border-radius:6px;color:#a5f3fc}.small{color:#7dd3fc;font-size:14px}
.badge{display:inline-block;background:#164e63;border:1px solid rgba(34,211,238,.4);border-radius:999px;padding:4px 10px;font-size:12px;color:#a5f3fc;margin-right:6px}
</style></head><body><main>
<h1>Clicker downloads</h1>
<p>Clicker is a free AI buddy. Use it on Windows, on Android with the APK, on iPhone and iPad as a web app, or run the source on a Mac.</p>

<div class="card"><h2>Android: download Clicker.apk</h2>
<div class="row"><div class="qr"><img src="qr-android.png" alt="QR code for the Clicker Android APK"></div>
<div><p><b>Scan this QR code with your Android phone camera</b> to download <code>Clicker.apk</code>.</p>
<p>Or tap <a class="btn" href="__APK__">Download Clicker.apk</a></p>
<p class="small">Open the downloaded file and allow install from this source when Android asks. Then open Clicker, paste your PC phone link and code, and connect on the same Wi-Fi. The phone page has an <b>Install Android app</b> button too.</p></div></div></div>

<div class="card"><h2>iPhone and iPad: use Clicker from a QR code</h2>
<div class="row"><div class="qr"><img src="qr-ios.png" alt="QR code for Clicker on iPhone and iPad"></div>
<div><p><b>Scan this QR code with your iPhone or iPad camera.</b> It opens the Clicker iPhone page in Safari.</p>
<p>On that page, tap <b>Share</b>, then <b>Add to Home Screen</b>. Paste your PC phone link once, and the Clicker icon opens your PC from the Home Screen.</p>
<p><a class="btn" href="ios.html">Open the iPhone and iPad page</a></p>
<p class="small">There is no App Store download. Apple needs a paid developer account and Mac to sign a native iOS app, so Clicker on iPhone uses Safari's Home Screen web app. Start Clicker on your Windows PC or Mac and keep both devices on the same Wi-Fi. In the PC Clicker window, the phone QR code opens the real Clicker page directly; on iPhone tap Share > Add to Home Screen there too.</p></div></div></div>

<div class="card"><h2>Chrome: Clicker for Chrome extension</h2>
<p><b>Send the current Chrome tab or selected text to Clicker, and let Clicker click, type, scroll and switch tabs in Chrome.</b></p>
<p><a class="btn" href="__EXT__">Download ClickerChromeExtension.zip</a> <a class="btn alt" href="__REPO__">Open chrome_extension folder on GitHub</a></p>
<ol><li>Unzip <code>ClickerChromeExtension.zip</code> to a folder on this PC.</li>
<li>Open <code>chrome://extensions</code> in Chrome and turn on <b>Developer mode</b>.</li>
<li>Click <b>Load unpacked</b>, pick the unzipped folder, and pin <b>Clicker for Chrome</b>.</li>
<li>Keep Clicker open on the PC. Click the Clicker icon on any normal web page to send the tab, send selected text, or ask Clicker.</li></ol>
<p class="small">Chrome does not install unpacked extensions from a zip directly, so unzip first. The extension talks only to <code>127.0.0.1:32123</code> on your own PC. It cannot read or control <code>chrome://</code> pages, the Chrome Web Store or other extensions' pages, and it is not on the Chrome Web Store.</p></div>

<div class="card"><h2 id="mac">Mac: run Clicker from GitHub</h2>
<p>Download the source from GitHub and run it on macOS:</p>
<ol><li>Download the <a href="__ZIP__">Clicker source zip</a>, or run <code>git clone https://github.com/solo23cute/clicker.git</code>.</li>
<li>Unzip it and open Terminal in the Clicker folder.</li>
<li>Run <code>chmod +x run_mac.command</code> and then <code>./run_mac.command</code>.</li></ol>
<p>The Mac launcher chats with AI, starts the phone server with QR codes, and builds games and projects. Mouse and keyboard control of the computer is a Windows feature and is not in the Mac launcher yet.</p>
<p><a class="btn" href="__MAC__">Mac steps in the repository</a></p></div>

<div class="card"><h2>Windows and source</h2>
<p><a class="btn" href="__REPO__">Open the Clicker repo on GitHub</a>
<a class="btn alt" href="__ZIP__">Download source zip</a></p>
<p class="small">Build the Windows app with <code>python make_exe.py</code> and the Android APK with <code>python make_apk.py</code>.</p></div>
</main></body></html>
""".replace("__APK__", APK_URL).replace("__EXT__", EXT_ZIP).replace("__ZIP__", SOURCE_ZIP).replace("__MAC__", MAC_URL).replace("__REPO__", REPO).replace("__IOS__", IOS_URL)


def ios_page():
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Clicker">
<meta name="theme-color" content="#04121f">
<link rel="manifest" href="ios-manifest.webmanifest">
<link rel="apple-touch-icon" href="icon-192.png">
<title>Clicker for iPhone and iPad</title>
<style>
*{box-sizing:border-box}body{margin:0;padding:20px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;
background:radial-gradient(circle at 50% -10%,#0e4a63 0,transparent 55%),#030a14;color:#e6fbff;min-height:100vh}
main{max-width:640px;margin:auto}h1{color:#22d3ee;font-size:26px;margin:6px 0}h2{color:#22d3ee;font-size:19px}
p,li{color:#c7f4ff;line-height:1.55}.card{background:#0b1f33;border:1px solid rgba(34,211,238,.35);border-radius:18px;padding:16px;margin:12px 0}
input{width:100%;background:#04121f;color:#e6fbff;border:1px solid rgba(34,211,238,.45);border-radius:12px;padding:13px;font-size:16px;margin:8px 0}
.btn{display:inline-block;width:100%;text-align:center;background:#0e7490;color:#fff;border:0;border-radius:999px;padding:14px 18px;font-size:16px;font-weight:700;cursor:pointer;text-decoration:none;margin:6px 0}
.btn.alt{background:#164e63}.small{color:#7dd3fc;font-size:14px}ol{padding-left:22px}
#saved{background:#164e63;border-radius:12px;padding:12px;margin:10px 0;display:none}
</style></head><body><main>
<h1>Clicker for iPhone and iPad</h1>
<p>Clicker runs on your computer. Your iPhone or iPad opens it over the same Wi-Fi and installs to the Home Screen like an app.</p>

<div class="card"><h2>1. Add Clicker to your Home Screen</h2>
<p>In Safari, tap the <b>Share</b> button (a square with an arrow). Scroll down and tap <b>Add to Home Screen</b>. Then tap <b>Add</b>.</p>
<p class="small">Tip: for the best result, open Clicker on your PC or Mac, tap Show phone link and code, and scan the iPhone QR code there with your iPhone camera. That opens the real Clicker page; tap Share > Add to Home Screen on that page.</p></div>

<div class="card"><h2>2. Connect to your computer</h2>
<p>Start Clicker on your Windows PC or Mac. Open <b>Show phone link and code</b> and copy the phone link. It looks like <code>https://192.168.1.20:8766/?code=ABCDEF</code>.</p>
<input id="link" type="url" inputmode="url" autocomplete="off" autocapitalize="off" placeholder="Paste your Clicker phone link here">
<button class="btn" id="save" type="button">Save link and open Clicker</button>
<div id="saved"><b>Saved.</b> Your Home Screen Clicker icon now opens this computer.</div>
<a class="btn alt" id="openBtn" href="#" style="display:none">Open Clicker now</a>
<p class="small">Both devices must be on the same Wi-Fi. If Safari warns about the certificate, tap Show Details > visit this website > Visit Website. Put your computer and iPhone on trusted home Wi-Fi only.</p></div>

<div class="card"><h2>Other downloads</h2>
<p><a href="index.html">Android APK, QR codes and Mac steps</a></p>
<p><a href="__REPO__">Clicker on GitHub</a></p>
<p class="small">Clicker on iPhone is a Safari Home Screen web app. Apple does not allow installing unsigned native iPhone apps without an App Store or Apple Developer account.</p></div>
</main>
<script>
var link = localStorage.getItem('clickerPhoneLink') || '';
var input = document.getElementById('link');
var openBtn = document.getElementById('openBtn');
function showLink(){ if(link){ openBtn.href = link; openBtn.style.display = 'block'; } }
if(link){ input.value = link; document.getElementById('saved').style.display = 'block'; }
showLink();
document.getElementById('save').addEventListener('click', function(){
  var value = input.value.trim();
  if(!/^https?:\\/\\//i.test(value)){ alert('Paste the full Clicker phone link that starts with http or https.'); return; }
  link = value; localStorage.setItem('clickerPhoneLink', value);
  openBtn.href = link; openBtn.style.display = 'block';
  document.getElementById('saved').style.display = 'block';
  window.location.href = link;
});
</script></body></html>
""".replace("__REPO__", REPO)


def main():
    os.makedirs(DOCS, exist_ok=True)
    os.makedirs(DIST, exist_ok=True)
    qr(APK_URL, os.path.join(DOCS, "qr-android.png"))
    qr(IOS_URL, os.path.join(DOCS, "qr-ios.png"))
    for folder in (os.path.join(BASE, "qr"), DIST):
        os.makedirs(folder, exist_ok=True)
        qr(APK_URL, os.path.join(folder, "qr_android_apk.png"))
        qr(IOS_URL, os.path.join(folder, "qr_ios_app.png"))
    with open(os.path.join(BASE, "qr_android_apk.png"), "wb") as f:
        f.write(phone.qr_png(APK_URL, box_size=8, border=3))
    with open(os.path.join(BASE, "qr_ios_install.png"), "wb") as f:
        f.write(phone.qr_png(IOS_URL, box_size=8, border=3))
    with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8") as f:
        f.write(index_page())
    with open(os.path.join(DOCS, "ios.html"), "w", encoding="utf-8") as f:
        f.write(ios_page())
    with open(os.path.join(DOCS, "ios-manifest.webmanifest"), "w", encoding="utf-8") as f:
        f.write(json.dumps({
            "name": "Clicker for iPhone", "short_name": "Clicker", "start_url": "ios.html",
            "scope": "./", "display": "standalone", "background_color": "#04121f",
            "theme_color": "#04121f", "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"}],
        }, indent=2))
    icon = phone.icon_png(192)
    if icon:
        with open(os.path.join(DOCS, "icon-192.png"), "wb") as f:
            f.write(icon)
    with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8") as f:
        f.write(index_page())
    apk_img = base64.b64encode(open(os.path.join(DIST, "qr_android_apk.png"), "rb").read()).decode("ascii")
    ios_img = base64.b64encode(open(os.path.join(DIST, "qr_ios_app.png"), "rb").read()).decode("ascii")
    local = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Clicker QR codes</title><style>body{font-family:'Segoe UI',Arial,sans-serif;background:#f8fafc;color:#0f172a;padding:24px;max-width:900px;margin:auto}
h1{color:#0e7490}.row{display:flex;flex-wrap:wrap;gap:24px}.card{border:1px solid #cbd5e1;border-radius:16px;padding:18px;background:#fff}
img{width:220px;height:220px;image-rendering:pixelated;display:block;margin:10px 0}code{word-break:break-all}a{color:#0e7490}</style></head><body>
<h1>Clicker QR codes</h1><div class="row">
<div class="card"><h2>Android APK</h2><img src="data:image/png;base64,__A__"><p><a href="__APK__">__APK__</a></p><p>Scan with an Android phone camera to download Clicker.apk.</p></div>
<div class="card"><h2>iPhone and iPad</h2><img src="data:image/png;base64,__I__"><p><a href="__IOS__">__IOS__</a></p><p>Scan with an iPhone or iPad camera. Open in Safari, then Share &gt; Add to Home Screen.</p></div>
</div><p>GitHub repository: <a href="__REPO__">__REPO__</a></p></body></html>"""
    local = (local.replace("__A__", apk_img).replace("__I__", ios_img).replace("__APK__", APK_URL)
             .replace("__IOS__", IOS_URL).replace("__REPO__", REPO))
    with open(os.path.join(DIST, "clicker_download_qr.html"), "w", encoding="utf-8") as f:
        f.write(local)
    print("Wrote docs/ pages and QR codes.")
    print("Android QR:", APK_URL)
    print("iOS QR:", IOS_URL)


if __name__ == "__main__":
    main()
