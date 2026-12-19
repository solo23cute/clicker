"""Unlimited account vault and Gmail helper for Clicker.

Accounts are stored in %APPDATA%\\Clicker\\accounts.json (or CLICKER_ACCOUNTS).
There is no limit on how many accounts you add. Passwords are encrypted with
Windows DPAPI for the current user when possible, and never printed back.
Gmail uses an app password with IMAP and SMTP, so it needs no paid API key.
"""

import base64
import ctypes
import email
import imaplib
import json
import os
import smtplib
import ssl
import urllib.parse
import webbrowser
from email.header import decode_header
from email.message import EmailMessage
from email.utils import parseaddr

SERVICE_URLS = {
    "gmail": "https://mail.google.com/",
    "google": "https://accounts.google.com/",
    "youtube": "https://studio.youtube.com/",
    "twitch": "https://dashboard.twitch.tv/",
    "tiktok": "https://www.tiktok.com/",
    "instagram": "https://www.instagram.com/",
    "x": "https://x.com/",
    "twitter": "https://x.com/",
    "discord": "https://discord.com/channels/@me",
    "github": "https://github.com/",
    "outlook": "https://outlook.live.com/mail/",
    "facebook": "https://www.facebook.com/",
    "reddit": "https://www.reddit.com/",
    "spotify": "https://open.spotify.com/",
    "notion": "https://www.notion.so/login",
    "slack": "https://app.slack.com/",
    "zoom": "https://zoom.us/signin",
    "teams": "https://teams.microsoft.com/",
    "microsoft teams": "https://teams.microsoft.com/",
    "microsoft": "https://account.microsoft.com/",
    "google drive": "https://drive.google.com/",
    "drive": "https://drive.google.com/",
    "google docs": "https://docs.google.com/",
    "docs": "https://docs.google.com/",
    "google sheets": "https://sheets.google.com/",
    "sheets": "https://sheets.google.com/",
    "google slides": "https://slides.google.com/",
    "google calendar": "https://calendar.google.com/",
    "calendar": "https://calendar.google.com/",
    "google photos": "https://photos.google.com/",
    "dropbox": "https://www.dropbox.com/login",
    "onedrive": "https://onedrive.live.com/",
    "box": "https://app.box.com/login",
    "trello": "https://trello.com/login",
    "asana": "https://app.asana.com/",
    "jira": "https://id.atlassian.com/login",
    "atlassian": "https://id.atlassian.com/login",
    "confluence": "https://id.atlassian.com/login",
    "linear": "https://linear.app/login",
    "figma": "https://www.figma.com/login",
    "canva": "https://www.canva.com/login/",
    "monday": "https://auth.monday.com/auth/login_monday",
    "clickup": "https://app.clickup.com/login",
    "basecamp": "https://launchpad.37signals.com/signin",
    "evernote": "https://www.evernote.com/Login.action",
    "obsidian": "https://obsidian.md/account",
    "todoist": "https://todoist.com/auth/login",
    "ticktick": "https://ticktick.com/signin",
    "airtable": "https://airtable.com/login",
    "salesforce": "https://login.salesforce.com/",
    "hubspot": "https://app.hubspot.com/login",
    "zendesk": "https://www.zendesk.com/login/",
    "intercom": "https://app.intercom.com/",
    "stripe": "https://dashboard.stripe.com/login",
    "paypal": "https://www.paypal.com/signin",
    "shopify": "https://accounts.shopify.com/store-login",
    "amazon": "https://www.amazon.com/a/signin",
    "ebay": "https://www.ebay.com/signin",
    "etsy": "https://www.etsy.com/signin",
    "linkedin": "https://www.linkedin.com/login",
    "pinterest": "https://www.pinterest.com/login/",
    "snapchat": "https://accounts.snapchat.com/",
    "threads": "https://www.threads.net/login",
    "bluesky": "https://bsky.app/",
    "mastodon": "https://mastodon.social/auth/sign_in",
    "telegram": "https://web.telegram.org/",
    "whatsapp": "https://web.whatsapp.com/",
    "signal": "https://signal.org/download/",
    "messenger": "https://www.messenger.com/login/",
    "skype": "https://web.skype.com/",
    "steam": "https://store.steampowered.com/login/",
    "epic games": "https://www.epicgames.com/account/login",
    "riot games": "https://auth.riotgames.com/login",
    "battle.net": "https://account.battle.net/login",
    "playstation": "https://www.playstation.com/acct/signin/",
    "xbox": "https://www.xbox.com/live",
    "nintendo": "https://accounts.nintendo.com/login",
    "netflix": "https://www.netflix.com/login",
    "hulu": "https://www.hulu.com/welcome",
    "disney plus": "https://www.disneyplus.com/login",
    "prime video": "https://www.amazon.com/ap/signin",
    "max": "https://auth.max.com/login",
    "audible": "https://www.audible.com/signin",
    "medium": "https://medium.com/m/signin",
    "substack": "https://substack.com/sign-in",
    "patreon": "https://www.patreon.com/login",
    "ko-fi": "https://ko-fi.com/login",
    "gumroad": "https://gumroad.com/login",
    "stackoverflow": "https://stackoverflow.com/users/login",
    "stack overflow": "https://stackoverflow.com/users/login",
    "gitlab": "https://gitlab.com/users/sign_in",
    "bitbucket": "https://bitbucket.org/account/signin/",
    "docker hub": "https://hub.docker.com/",
    "npm": "https://www.npmjs.com/login",
    "pypi": "https://pypi.org/account/login/",
    "vercel": "https://vercel.com/login",
    "netlify": "https://app.netlify.com/login",
    "cloudflare": "https://dash.cloudflare.com/login",
    "digitalocean": "https://cloud.digitalocean.com/login",
    "aws": "https://console.aws.amazon.com/",
    "azure": "https://portal.azure.com/",
    "google cloud": "https://console.cloud.google.com/",
    "openai": "https://platform.openai.com/",
    "anthropic": "https://console.anthropic.com/",
    "claude": "https://claude.ai/login",
    "chatgpt": "https://chatgpt.com/",
    "gemini": "https://gemini.google.com/",
    "huggingface": "https://huggingface.co/login",
    "kaggle": "https://www.kaggle.com/account/login",
    "colab": "https://colab.research.google.com/",
    "duolingo": "https://www.duolingo.com/",
    "khan academy": "https://www.khanacademy.org/login",
    "coursera": "https://www.coursera.org/?authMode=login",
    "udemy": "https://www.udemy.com/join/login-popup/",
    "canvas": "https://www.instructure.com/login/canvas",
    "google classroom": "https://classroom.google.com/",
    "blackboard": "https://www.blackboard.com/",
    "moodle": "https://moodle.org/login/index.php",
    "strava": "https://www.strava.com/login",
    "fitbit": "https://www.fitbit.com/global/us/login",
    "myfitnesspal": "https://www.myfitnesspal.com/account/login",
    "alltrails": "https://www.alltrails.com/login",
    "airbnb": "https://www.airbnb.com/login",
    "booking": "https://account.booking.com/sign-in",
    "uber": "https://auth.uber.com/login/",
    "lyft": "https://www.lyft.com/login",
    "doordash": "https://www.doordash.com/account/login",
    "instacart": "https://www.instacart.com/accounts/login",
    "walmart": "https://www.walmart.com/account/login",
    "target": "https://www.target.com/account",
    "best buy": "https://www.bestbuy.com/identity/global/signin",
    "costco": "https://www.costco.com/LoginForm?URL=/",
    "venmo": "https://venmo.com/",
    "cash app": "https://cash.app/login",
    "wise": "https://wise.com/login",
    "revolut": "https://www.revolut.com/",
    "turbotax": "https://myturbotax.intuit.com/",
    "chase": "https://www.chase.com/",
    "bank of america": "https://www.bankofamerica.com/",
    "wells fargo": "https://www.wellsfargo.com/",
    "capital one": "https://www.capitalone.com/",
}

GMAIL_HELP = (
    "How to connect any Google or Gmail account (no limit on accounts):\n"
    "1. Open https://myaccount.google.com/apppasswords and sign in to that Google account.\n"
    "2. Turn on 2-Step Verification if Google asks. Wait a few minutes after turning it on.\n"
    "3. Type any name, like Clicker, and click Create. Google shows a 16-letter app password.\n"
    "4. Tell Clicker: 'Connect my Gmail account NAME@GMAIL.COM with app password XXXX XXXX XXXX XXXX'.\n"
    "   Clicker calls the accounts tool with action add, service gmail, email and password.\n"
    "5. Clicker can then list, search, read and send mail for that account. Add as many Gmail accounts as you want.\n"
    "For other apps (Twitch, YouTube, TikTok, GitHub and more), use accounts action add with the service and your username or email. "
    "Clicker saves the notes and can open the right website for you."
)


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.c_void_p)]


def _protect(text):
    """Encrypt a secret for this Windows user. Fall back to base64 elsewhere."""
    text = str(text or "")
    if not text:
        return ""
    if os.name == "nt":
        try:
            data = text.encode("utf-8")
            buf = ctypes.create_string_buffer(data, len(data))
            blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.c_void_p))
            blob_out = _Blob()
            if ctypes.windll.crypt32.CryptProtectData(ctypes.byref(blob_in), None, None, None, None, 0,
                                                       ctypes.byref(blob_out)):
                raw = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                ctypes.windll.kernel32.LocalFree(blob_out.pbData)
                return "dpapi:" + base64.b64encode(raw).decode("ascii")
        except Exception:
            pass
    return "b64:" + base64.b64encode(text.encode("utf-8")).decode("ascii")


def _unprotect(token):
    token = str(token or "")
    if not token:
        return ""
    try:
        if token.startswith("dpapi:") and os.name == "nt":
            raw = base64.b64decode(token[6:])
            buf = ctypes.create_string_buffer(raw, len(raw))
            blob_in = _Blob(len(raw), ctypes.cast(buf, ctypes.c_void_p))
            blob_out = _Blob()
            if ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0,
                                                         ctypes.byref(blob_out)):
                out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                ctypes.windll.kernel32.LocalFree(blob_out.pbData)
                return out.decode("utf-8", "replace")
        if token.startswith("b64:"):
            return base64.b64decode(token[4:]).decode("utf-8", "replace")
    except Exception:
        return ""
    return ""


def accounts_path():
    custom = os.environ.get("CLICKER_ACCOUNTS")
    if custom:
        return custom
    folder = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Clicker")
    return os.path.join(folder, "accounts.json")


def load_accounts():
    path = accounts_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    items = data.get("accounts", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        rec = {k: v for k, v in item.items() if k not in ("secret", "password")}
        rec["password"] = _unprotect(item.get("secret", ""))
        out.append(rec)
    return out


def save_accounts(accounts):
    path = accounts_path()
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    safe = []
    for acc in accounts:
        rec = {k: v for k, v in acc.items() if k not in ("secret", "password")}
        rec["secret"] = _protect(acc.get("password", ""))
        safe.append(rec)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "accounts": safe}, f, indent=2)
    os.replace(tmp, path)
    return path


def _clean_service(service):
    s = str(service or "").strip().lower()
    return s or "account"


def _find(accounts, query):
    q = str(query or "").strip().lower()
    if not q:
        return None
    for acc in accounts:
        if q in (str(acc.get("id", "")).lower(), str(acc.get("label", "")).lower(),
                 str(acc.get("email", "")).lower(), str(acc.get("service", "")).lower()):
            return acc
    for acc in accounts:
        blob = " ".join(str(acc.get(k, "")) for k in ("service", "email", "label", "notes")).lower()
        if q in blob:
            return acc
    return None


def add_account(service, email="", label="", password="", notes="", imap_host="", smtp_host=""):
    accounts = load_accounts()
    email = str(email or "").strip()
    label = str(label or "").strip()
    service = _clean_service(service)
    if not (email or label):
        raise ValueError("Give an email or a name for the account.")
    for acc in accounts:
        if email and acc.get("email", "").lower() == email.lower() and acc.get("service") == service:
            return "That %s account (%s) is already connected. Use action update to change it." % (service, email)
    acc = {
        "id": "acc%d" % (len(accounts) + 1),
        "service": service,
        "email": email,
        "label": label or email,
        "password": str(password or "").strip(),
        "notes": str(notes or "").strip(),
        "imap_host": str(imap_host or "").strip(),
        "smtp_host": str(smtp_host or "").strip(),
    }
    existing_ids = {str(a.get("id")) for a in accounts}
    n = len(accounts) + 1
    while acc["id"] in existing_ids:
        n += 1
        acc["id"] = "acc%d" % n
    accounts.append(acc)
    save_accounts(accounts)
    ready = " Gmail is ready." if acc["password"] and service in ("gmail", "google") else ""
    return "Connected %s account %s (%s). Total accounts: %d.%s" % (
        service, acc["label"], acc["email"] or "no email", len(accounts), ready)


def list_accounts():
    accounts = load_accounts()
    if not accounts:
        return "No accounts are connected yet. There is no limit. Use accounts action add to connect Gmail, Google, Twitch, YouTube, TikTok or any service."
    lines = ["Connected accounts (%d, no limit):" % len(accounts)]
    for acc in accounts:
        extra = ""
        if acc.get("password"):
            extra = " [password saved]" if acc.get("service") not in ("gmail", "google") else " [Gmail ready]"
        notes = (" - " + acc["notes"][:80]) if acc.get("notes") else ""
        lines.append("- %s | %s | %s | %s%s%s" % (acc.get("id"), acc.get("service"), acc.get("label"),
                                                acc.get("email") or "no email", extra, notes))
    return "\n".join(lines)


def update_account(query, service="", email="", label="", password="", notes="", imap_host="", smtp_host=""):
    accounts = load_accounts()
    acc = _find(accounts, query)
    if acc is None:
        return "No connected account matches '%s'. Use accounts action list to see them." % query
    if service:
        acc["service"] = _clean_service(service)
    if email:
        acc["email"] = str(email).strip()
    if label:
        acc["label"] = str(label).strip()
    if password:
        acc["password"] = str(password).strip()
    if notes != "" and notes is not None:
        acc["notes"] = str(notes).strip()
    if imap_host:
        acc["imap_host"] = str(imap_host).strip()
    if smtp_host:
        acc["smtp_host"] = str(smtp_host).strip()
    save_accounts(accounts)
    return "Updated account %s (%s)." % (acc.get("label"), acc.get("service"))


def remove_account(query):
    accounts = load_accounts()
    acc = _find(accounts, query)
    if acc is None:
        return "No connected account matches '%s'. Use accounts action list to see them." % query
    accounts = [a for a in accounts if a is not acc]
    save_accounts(accounts)
    return "Removed account %s (%s). Total accounts: %d." % (acc.get("label"), acc.get("service"), len(accounts))


def open_account(query):
    accounts = load_accounts()
    acc = _find(accounts, query)
    if acc is None:
        return "No connected account matches '%s'. Use accounts action list to see them." % query
    service = acc.get("service", "")
    url = SERVICE_URLS.get(service)
    if not url and acc.get("email"):
        domain = acc["email"].split("@")[-1] if "@" in acc["email"] else ""
        url = "https://" + domain if domain else ""
    if not url:
        return "I do not know the website for %s. Open it yourself and sign in, then tell me what to do." % service
    webbrowser.open(url)
    return "Opened %s for account %s (%s) in the browser. Sign in there if needed; I cannot type your password into websites." % (
        url, acc.get("label"), acc.get("email") or "no email")


def accounts_tool(action="list", **args):
    action = str(action or "list").strip().lower()
    if action in ("add", "connect", "save"):
        return add_account(args.get("service", ""), args.get("email", ""), args.get("label", ""),
                           args.get("password", ""), args.get("notes", ""), args.get("imap_host", ""),
                           args.get("smtp_host", ""))
    if action in ("list", "show", "all"):
        return list_accounts()
    if action in ("remove", "delete", "disconnect"):
        return remove_account(args.get("query") or args.get("email") or args.get("label") or "")
    if action in ("update", "edit"):
        return update_account(args.get("query") or args.get("email") or args.get("label") or "",
                              args.get("service", ""), args.get("email", ""), args.get("label", ""),
                              args.get("password", ""), args.get("notes", ""), args.get("imap_host", ""),
                              args.get("smtp_host", ""))
    if action in ("open", "signin", "sign_in"):
        return open_account(args.get("query") or args.get("email") or args.get("label") or "")
    if action in ("help", "howto", "how_to", "gmail"):
        return GMAIL_HELP
    if action in ("apps", "catalog", "services"):
        names = sorted(SERVICE_URLS.keys())
        return ("Connected app catalog: %d apps and services. Add an account with accounts action add and service name. "
                "Popular: gmail, google, youtube, github, notion, slack, teams, outlook, drive, figma, steam, paypal, "
                "discord, twitch, tiktok, instagram, linkedin, amazon and more. All names: %s" % (len(names), ", ".join(names)))
    return list_accounts()


# --- Gmail through IMAP and SMTP with an app password ---

def _decode_header(value):
    if not value:
        return ""
    out = []
    for part, enc in decode_header(str(value)):
        if isinstance(part, bytes):
            try:
                out.append(part.decode(enc or "utf-8", "replace"))
            except Exception:
                out.append(part.decode("utf-8", "replace"))
        else:
            out.append(part)
    return "".join(out).strip()


def _gmail_account(query=""):
    accounts = load_accounts()
    candidates = [a for a in accounts if a.get("password") and
                  (a.get("service") in ("gmail", "google") or "gmail" in str(a.get("email", "")).lower()
                   or a.get("imap_host"))]
    if not candidates:
        raise ValueError("No Gmail account is connected with an app password. Tell the user to connect one with the accounts tool (action help shows the steps).")
    if query:
        acc = _find(candidates, query)
        if acc is None:
            raise ValueError("No connected Gmail account matches '%s'. Connected: %s" % (
                query, ", ".join(a.get("label", "") for a in candidates)))
        return acc
    if len(candidates) == 1:
        return candidates[0]
    raise ValueError("More than one Gmail account is connected. Say which account: %s" % (
        ", ".join("%s (%s)" % (a.get("label"), a.get("email")) for a in candidates)))


def _imap_connect(acc):
    host = acc.get("imap_host") or "imap.gmail.com"
    conn = imaplib.IMAP4_SSL(host, 993, ssl_context=ssl.create_default_context())
    email_addr = acc.get("email")
    if not email_addr:
        conn.logout()
        raise ValueError("This account has no email address saved. Update it with accounts action update.")
    conn.login(email_addr, acc.get("password", ""))
    conn.select("INBOX")
    return conn


def _search_uids(conn, text="", unread_only=False, limit=10):
    text = str(text or "").strip()
    if text:
        safe = text.replace('"', " ").replace("\\", " ")
        criteria = ['TEXT', '"%s"' % safe]
    else:
        criteria = []
    if unread_only:
        criteria = ["UNSEEN"] + criteria
    if not criteria:
        criteria = ["ALL"]
    status, data = conn.uid("search", None, *criteria)
    if status != "OK" or not data or not data[0]:
        return []
    uids = data[0].split()
    uids = [u.decode("ascii", "replace") if isinstance(uids[0], bytes) else str(u) for u in uids]
    return uids[-max(1, int(limit or 10)):]


def _fetch_header(conn, uid):
    status, data = conn.uid("fetch", uid, "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
    flags = ""
    raw = b""
    if status == "OK" and data:
        for part in data:
            if isinstance(part, tuple):
                meta, payload = part[0], part[1]
                meta_text = meta.decode("ascii", "replace") if isinstance(meta, bytes) else str(meta)
                if "FLAGS" in meta_text:
                    start = meta_text.find("FLAGS (")
                    if start >= 0:
                        flags = meta_text[start + 7:meta_text.find(")", start)]
                if isinstance(payload, bytes):
                    raw = payload
            elif isinstance(part, bytes) and b"FLAGS" in part and not raw:
                meta_text = part.decode("ascii", "replace")
                start = meta_text.find("FLAGS (")
                if start >= 0:
                    flags = meta_text[start + 7:meta_text.find(")", start)]
    msg = email.message_from_bytes(raw)
    return {
        "uid": str(uid),
        "from": _decode_header(msg.get("From", "")),
        "subject": _decode_header(msg.get("Subject", "(no subject)")),
        "date": _decode_header(msg.get("Date", "")),
        "unread": "\\Seen" not in flags,
    }


def _fetch_body(conn, uid):
    status, data = conn.uid("fetch", uid, "(RFC822)")
    raw = b""
    if status == "OK" and data:
        for part in data:
            if isinstance(part, tuple) and isinstance(part[1], bytes):
                raw = part[1]
                break
    msg = email.message_from_bytes(raw)
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition", "")):
                payload = part.get_payload(decode=True) or b""
                body = payload.decode(part.get_content_charset() or "utf-8", "replace")
                break
    else:
        payload = msg.get_payload(decode=True) or b""
        body = payload.decode(msg.get_content_charset() or "utf-8", "replace")
    return {
        "uid": str(uid),
        "from": _decode_header(msg.get("From", "")),
        "to": _decode_header(msg.get("To", "")),
        "subject": _decode_header(msg.get("Subject", "(no subject)")),
        "date": _decode_header(msg.get("Date", "")),
        "body": (body or "").strip()[:6000],
    }


def gmail_inbox(account="", limit=10, unread_only=False, text=""):
    acc = _gmail_account(account)
    conn = _imap_connect(acc)
    try:
        uids = _search_uids(conn, text=text, unread_only=unread_only, limit=limit)
        if not uids:
            return "No messages found in %s (%s)." % (acc.get("label"), acc.get("email"))
        lines = ["Mail for %s (%s), newest %d:" % (acc.get("label"), acc.get("email"), len(uids))]
        for index, uid in enumerate(reversed(uids), 1):
            head = _fetch_header(conn, uid)
            flag = "[UNREAD] " if head["unread"] else ""
            lines.append("%d. uid %s %sFrom: %s | Subject: %s | %s" % (
                index, head["uid"], flag, head["from"][:80], head["subject"][:120], head["date"][:40]))
        lines.append("Use gmail action read with the uid and account to read one. Use action send to reply after the user confirms.")
        return "\n".join(lines)
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def gmail_search(account="", text="", limit=10, unread_only=False):
    return gmail_inbox(account, limit=limit, unread_only=unread_only, text=text)


def gmail_read(account="", uid=""):
    uid = str(uid or "").strip()
    if not uid:
        raise ValueError("Give the uid of the message to read. Get it from gmail action inbox.")
    acc = _gmail_account(account)
    conn = _imap_connect(acc)
    try:
        mail = _fetch_body(conn, uid)
        return "From: %s\nTo: %s\nSubject: %s\nDate: %s\n\n%s" % (
            mail["from"], mail["to"], mail["subject"], mail["date"], mail["body"] or "(no text body)")
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def gmail_send(account="", to="", subject="", body="", cc=""):
    to = str(to or "").strip()
    if not to:
        raise ValueError("Give the email address to send to.")
    acc = _gmail_account(account)
    if not acc.get("email"):
        raise ValueError("This account has no email address saved.")
    msg = EmailMessage()
    msg["From"] = acc["email"]
    msg["To"] = to
    if cc:
        msg["Cc"] = str(cc).strip()
    msg["Subject"] = str(subject or "").strip() or "(no subject)"
    msg.set_content(str(body or ""))
    host = acc.get("smtp_host") or "smtp.gmail.com"
    smtp = smtplib.SMTP_SSL(host, 465, context=ssl.create_default_context())
    try:
        smtp.login(acc["email"], acc.get("password", ""))
        recipients = [addr for _name, addr in [parseaddr(x) for x in ([to] + ([cc] if cc else []))] if addr]
        smtp.send_message(msg, from_addr=acc["email"], to_addrs=recipients)
    finally:
        try:
            smtp.quit()
        except Exception:
            pass
    return "Sent email from %s to %s with subject '%s'." % (acc["email"], to, msg["Subject"])


def gmail_tool(action="inbox", **args):
    action = str(action or "inbox").strip().lower()
    account = args.get("account") or args.get("query") or ""
    if action in ("help", "howto", "how_to"):
        return GMAIL_HELP
    if action in ("inbox", "list", "unread"):
        return gmail_inbox(account, int(args.get("limit") or 10),
                           bool(args.get("unread_only")) or action == "unread", args.get("text", ""))
    if action in ("search", "find"):
        return gmail_search(account, args.get("text") or args.get("query_text") or "", int(args.get("limit") or 10),
                            bool(args.get("unread_only")))
    if action in ("read", "open"):
        return gmail_read(account, args.get("uid", ""))
    if action in ("send", "reply"):
        return gmail_send(account, args.get("to", ""), args.get("subject", ""), args.get("body", ""), args.get("cc", ""))
    if action == "accounts":
        return list_accounts()
    return gmail_inbox(account, int(args.get("limit") or 10), bool(args.get("unread_only")), args.get("text", ""))
