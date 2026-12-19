"""Safe GitHub steps: check git login, create or update a repo, check the result.

Uses only git and GitHub's REST API. The GitHub token from the PC's git credential
store is used in memory for API calls and is never printed, saved or logged.
"""

import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"
UA = "Clicker"

_SECRET_NAMES = {
    ".env", ".netrc", ".npmrc", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
    "credentials.json", "secrets.json", "token.json", "service-account.json",
}
_SECRET_EXTS = (".pem", ".key", ".p12", ".pfx", ".keystore", ".jks")
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build"}
_MAX_FILE_MB = 90


class GitHubProblem(Exception):
    """A problem with a clear message for the user."""


def _run(cmd, cwd=None, timeout=90, input_text=None):
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    try:
        return subprocess.run(
            cmd, cwd=str(cwd) if cwd else None, input=input_text, capture_output=True,
            text=True, timeout=timeout, env=env,
        )
    except FileNotFoundError:
        raise GitHubProblem("Git is not installed on this PC. Install Git from https://git-scm.com/download/win, then try again.")
    except subprocess.TimeoutExpired:
        raise GitHubProblem("The git command took too long. Check the internet connection and try again.")


def _git(args, cwd=None, timeout=90, input_text=None):
    return _run(["git"] + list(args), cwd=cwd, timeout=timeout, input_text=input_text)


def _git_available():
    return bool(shutil.which("git"))


def parse_repo_ref(text, login=""):
    """Turn 'name', 'owner/name', a GitHub URL or an SSH remote into (owner, name)."""
    raw = str(text or "").strip()
    if not raw:
        return "", ""
    raw = raw.split("?")[0].split("#")[0].rstrip("/")
    match = re.search(r"github\.com[/:]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", raw)
    if not match:
        match = re.match(r"^([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)$", raw)
    if match:
        owner, name = match.group(1), match.group(2)
    else:
        owner, name = "", raw
    if name.lower().endswith(".git"):
        name = name[:-4]
    name = re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-.")
    owner = re.sub(r"[^A-Za-z0-9_.-]+", "-", owner).strip("-.")
    if not owner and login:
        owner = login
    return owner, name


def github_token():
    """Read the signed-in GitHub token from git's credential store. Never print it."""
    if not _git_available():
        return "", ""
    try:
        proc = _git(["credential", "fill"], input_text="protocol=https\nhost=github.com\n\n", timeout=25)
    except GitHubProblem:
        return "", ""
    if proc.returncode != 0:
        return "", ""
    username = token = ""
    for line in (proc.stdout or "").splitlines():
        if line.startswith("username="):
            username = line[9:].strip()
        elif line.startswith("password="):
            token = line[9:].strip()
    return username, token


def api_request(method, path, token, payload=None, timeout=30):
    """Call the GitHub API. Return (status_code, json_dict). Never include the token in errors."""
    url = API + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": "Bearer " + str(token or ""),
        "User-Agent": UA,
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
    }
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8", "replace"))
        except Exception:
            body = {}
        return exc.code, body if isinstance(body, dict) else {}
    except Exception as exc:
        return 0, {"message": "Could not reach GitHub (%s). Check the internet connection." % str(exc)[:100]}


def _api_error_text(code, body, action="working with GitHub"):
    message = str((body or {}).get("message") or "").strip()[:180]
    if code == 401:
        return ("GitHub login is needed. Run: git credential-manager github login, then sign in in the browser. "
                "After that, ask again.")
    if code == 403:
        extra = (" Details: %s" % message) if message else ""
        return ("GitHub permission is needed for this action (403). Use an account that can write to the repo, "
                "or ask the repo owner to give you access.%s" % extra)
    if code == 404:
        return ("GitHub could not find that repo, or the signed-in account has no permission to see it (404). "
                "Check the owner and repo name, sign in to the right account, or ask for access.")
    if code == 422:
        if "already exists" in message.lower():
            return "GitHub says a repo with that name already exists. Use action update for it, or choose another name."
        return "GitHub refused the request (422): %s" % (message or "check the repo name and details.")
    if code == 429:
        return "GitHub is rate-limiting requests right now. Wait a minute and try again."
    if code == 0:
        return message or "Could not reach GitHub. Check the internet connection."
    return "GitHub returned error %d%s." % (code, (": " + message) if message else "")


def check_login():
    """Return {'ok', 'login', 'token', 'error'}. Keep the token internal."""
    username, token = github_token()
    if not token:
        return {
            "ok": False, "login": username, "token": "",
            "error": ("GitHub is not signed in for git on this PC. Run: git credential-manager github login, "
                      "then sign in in the browser. Or install GitHub CLI and run: gh auth login. After that, ask again."),
        }
    code, body = api_request("GET", "/user", token)
    if code == 200 and body.get("login"):
        return {"ok": True, "login": body["login"], "token": token, "error": ""}
    return {"ok": False, "login": username, "token": "", "error": _api_error_text(code, body, "checking the GitHub login")}


def _is_repo(folder):
    proc = _git(["rev-parse", "--is-inside-work-tree"], folder)
    return proc.returncode == 0 and (proc.stdout or "").strip().lower() == "true"


def _current_branch(folder):
    proc = _git(["branch", "--show-current"], folder)
    branch = (proc.stdout or "").strip()
    if proc.returncode == 0 and branch:
        return branch
    proc = _git(["rev-parse", "--abbrev-ref", "HEAD"], folder)
    branch = (proc.stdout or "").strip()
    return branch if proc.returncode == 0 and branch and branch != "HEAD" else ""


def _origin_url(folder):
    proc = _git(["remote", "get-url", "origin"], folder)
    return (proc.stdout or "").strip() if proc.returncode == 0 else ""


def _local_head(folder):
    proc = _git(["rev-parse", "HEAD"], folder)
    return (proc.stdout or "").strip() if proc.returncode == 0 else ""


def _remote_sha(folder, branch):
    proc = _git(["ls-remote", "origin", "refs/heads/%s" % branch], folder, timeout=60)
    if proc.returncode != 0:
        raise GitHubProblem(_git_error(proc, "checking the remote"))
    parts = (proc.stdout or "").split()
    return parts[0] if parts else ""


def _git_error(proc, action="git"):
    text = ((proc.stderr or "") + " " + (proc.stdout or "")).strip()
    low = text.lower()
    if any(word in low for word in ("authentication failed", "could not read username", "terminal prompts disabled",
                                    "permission denied", "not authorized", "repository not found", "403",
                                    "requested url returned error: 401", "invalid username or password")):
        return ("GitHub login or permission is needed. Run: git credential-manager github login, sign in with the "
                "account that owns the repo, and check that the account can write to it. Details: %s" % text[-240:])
    if any(word in low for word in ("non-fast-forward", "fetch first", "rejected", "updates were rejected")):
        return ("GitHub refused the push because the remote has newer changes. Clicker will not force push. "
                "Pull or merge those changes first, then ask again. Details: %s" % text[-240:])
    return "Git %s failed: %s" % (action, (text[-300:] or "no details"))


def _secret_issues(folder, entries=None):
    issues = []
    if entries is None:
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
            for name in files:
                path = os.path.join(root, name)
                rel = os.path.relpath(path, folder).replace("\\", "/")
                if _secret_path(rel):
                    issues.append("private file: %s" % rel)
                try:
                    if os.path.getsize(path) > _MAX_FILE_MB * 1024 * 1024:
                        issues.append("large file: %s (%.1f MB)" % (rel, os.path.getsize(path) / 1048576.0))
                except OSError:
                    pass
        return issues
    for rel in entries:
        if _secret_path(rel):
            issues.append("private file: %s" % rel)
        path = os.path.join(folder, rel)
        try:
            if os.path.isfile(path) and os.path.getsize(path) > _MAX_FILE_MB * 1024 * 1024:
                issues.append("large file: %s (%.1f MB)" % (rel, os.path.getsize(path) / 1048576.0))
        except OSError:
            pass
    return issues


def _secret_path(rel):
    base = os.path.basename(str(rel).replace("\\", "/")).lower()
    if base in _SECRET_NAMES:
        return True
    if base.startswith(".env.") and base not in (".env.example", ".env.sample", ".env.template"):
        return True
    if base.startswith("id_rsa") or base.startswith("id_ed25519"):
        return True
    return base.endswith(_SECRET_EXTS)


def _status_entries(folder):
    proc = _git(["status", "--porcelain", "-uall"], folder)
    if proc.returncode != 0:
        raise GitHubProblem(_git_error(proc, "status"))
    entries = []
    for line in (proc.stdout or "").splitlines():
        if len(line) < 4:
            continue
        path = line[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        entries.append(path.strip('"'))
    return entries


def _ensure_identity(folder, login):
    name = (_git(["config", "user.name"], folder).stdout or "").strip()
    if not name:
        _git(["config", "user.name", login or "Clicker User"], folder)
    email = (_git(["config", "user.email"], folder).stdout or "").strip()
    if not email:
        _git(["config", "user.email", "%s@users.noreply.github.com" % (login or "clicker")], folder)


def _precheck_folder(folder):
    folder = Path(os.path.abspath(os.path.expandvars(os.path.expanduser(str(folder or "")))))
    if not str(folder) or not folder.is_dir():
        raise GitHubProblem("That project folder does not exist: %s" % folder)
    return folder


def _commit_changes(folder, message, login):
    entries = _status_entries(folder)
    if not entries:
        return [], "No new local changes to commit."
    secrets = _secret_issues(folder, entries)
    if secrets:
        raise GitHubProblem(
            "Stopped before commit. These files look private or too large for GitHub: %s. "
            "Move them out of the folder, or add them to .gitignore, then ask again." % ", ".join(secrets[:6])
        )
    _ensure_identity(folder, login)
    add = _git(["add", "-A"], folder, timeout=120)
    if add.returncode != 0:
        raise GitHubProblem(_git_error(add, "add"))
    commit = _git(["commit", "-m", message], folder, timeout=120)
    if commit.returncode != 0:
        text = ((commit.stderr or "") + " " + (commit.stdout or "")).lower()
        if "nothing to commit" not in text:
            raise GitHubProblem(_git_error(commit, "commit"))
    return entries, "Committed %d changed file(s)." % len(entries)


def github_status(folder=""):
    """Show git install, GitHub login, git identity, and repo state. No changes."""
    lines = []
    if not _git_available():
        lines.append("Git is not installed on this PC. Install Git from https://git-scm.com/download/win.")
    else:
        version = _run(["git", "--version"], timeout=15)
        lines.append("Git is installed: %s" % ((version.stdout or "git").strip()))
    auth = check_login()
    if auth["ok"]:
        lines.append("GitHub login: signed in as %s." % auth["login"])
    else:
        lines.append("GitHub login: NOT READY. %s" % auth["error"])
    if _git_available():
        name = (_git(["config", "user.name"]).stdout or "").strip()
        email = (_git(["config", "user.email"]).stdout or "").strip()
        if name and email:
            lines.append("Git name: %s <%s>." % (name, email))
        else:
            lines.append("Git name or email is not set. Set it with: git config --global user.name \"Your Name\" and git config --global user.email \"you@example.com\".")
    if folder:
        path = _precheck_folder(folder)
        if not _is_repo(path):
            lines.append("Folder: %s (not a git repo yet; create will set it up)." % path)
        else:
            branch = _current_branch(path) or "(detached)"
            entries = _status_entries(path)
            origin = _origin_url(path) or "none"
            lines.append("Folder: %s" % path)
            lines.append("Branch: %s. Remote origin: %s." % (branch, origin))
            lines.append("Changes waiting: %d file(s)%s." % (
                len(entries), (": " + ", ".join(entries[:8])) if entries else ""))
    else:
        lines.append("Give a folder to check a project, or use action create or update.")
    return "\n".join(lines)


def github_create(folder, repo, visibility="private", message="", description="", branch="main", confirm=None):
    """Create a new GitHub repo and push a local folder. Asks confirm before any change."""
    if not _git_available():
        raise GitHubProblem("Git is not installed on this PC. Install Git from https://git-scm.com/download/win first.")
    path = _precheck_folder(folder)
    auth = check_login()
    if not auth["ok"]:
        return "I cannot create the repo yet. %s" % auth["error"]
    login, token = auth["login"], auth["token"]
    owner, name = parse_repo_ref(repo, login)
    if not name:
        return "Give a repo name, like my-game or owner/my-game."
    if not re.match(r"^[A-Za-z0-9._-]+$", name):
        return "That repo name is not allowed. Use letters, numbers, dots, dashes or underscores."
    branch = str(branch or "main").strip()
    if not re.match(r"^[A-Za-z0-9._/-]+$", branch) or ".." in branch or branch.startswith("/"):
        return "That branch name is not allowed. Use a simple name like main."
    private = str(visibility or "private").strip().lower() != "public"
    try:
        items = [x for x in path.iterdir() if x.name != ".git"]
    except OSError as exc:
        return "Could not read that folder: %s" % exc
    if not items:
        return "That folder is empty. Add your project files first, then ask again."
    secrets = _secret_issues(path)
    if secrets:
        return ("Stopped before creating the repo. These files look private or too large for GitHub: %s. "
                "Move them out, or add them to .gitignore, then ask again." % ", ".join(secrets[:6]))
    origin = _origin_url(path) if _is_repo(path) else ""
    if origin:
        old_owner, old_name = parse_repo_ref(origin)
        if (old_owner.lower(), old_name.lower()) != (owner.lower(), name.lower()):
            return ("This folder already pushes to %s. Use action update for that repo, or remove its origin "
                    "remote first to create a new one." % origin)
    summary = (
        "Create a new GitHub repo and push this folder?\n\n"
        "Repo: %s/%s (%s)\nAccount: %s\nFolder: %s\nBranch: %s\n"
        "Clicker will create the repo on GitHub, commit the files and push them. It will not force push."
        % (owner, name, "private" if private else "public", login, path, branch)
    )
    if confirm is None or not confirm(summary):
        return "The user did not confirm creating the GitHub repo, so nothing was changed."
    if owner.lower() == login.lower():
        api_path = "/user/repos"
    else:
        api_path = "/orgs/%s/repos" % urllib.parse.quote(owner)
    payload = {"name": name, "private": private, "description": str(description or "")[:300]}
    code, body = api_request("POST", api_path, token, payload)
    if code not in (200, 201):
        return "Could not create the repo %s/%s. %s" % (owner, name, _api_error_text(code, body, "creating the repo"))
    url = body.get("html_url") or ("https://github.com/%s/%s" % (owner, name))
    if not _is_repo(path):
        init = _git(["init", "-b", branch], path)
        if init.returncode != 0:
            branch = _current_branch(path) or "main"
            if not branch:
                init = _git(["init"], path)
                _git(["checkout", "-b", "main"], path)
        if init.returncode != 0:
            return "The repo %s was created at %s, but git init failed: %s" % (url, url, _git_error(init, "init"))
    else:
        current = _current_branch(path)
        if current:
            branch = current
    if not _origin_url(path):
        add = _git(["remote", "add", "origin", "https://github.com/%s/%s.git" % (owner, name)], path)
        if add.returncode != 0:
            return "The repo %s was created at %s, but adding the origin remote failed: %s" % (url, url, _git_error(add, "remote"))
    commit_message = str(message or "").strip() or "Initial commit from Clicker"
    try:
        entries, note = _commit_changes(path, commit_message, login)
    except GitHubProblem as exc:
        return "The repo %s was created at %s, but the local commit stopped: %s" % (url, url, exc)
    push = _git(["push", "-u", "origin", branch], path, timeout=240)
    if push.returncode != 0:
        return "The repo %s was created at %s, but the push failed. %s" % (url, url, _git_error(push, "push"))
    local = _local_head(path)
    remote = _remote_sha(path, branch)
    if local and remote and local.lower() == remote.lower():
        return "Created GitHub repo %s and pushed branch %s. Checked: the local commit %s matches GitHub. %s" % (
            url, branch, local[:8], note)
    return "Created GitHub repo %s and pushed branch %s, but the check did not match (local %s, GitHub %s). Open the repo to check." % (
        url, branch, (local[:8] or "none"), (remote[:8] or "none"))


def github_update(folder, repo="", message="", confirm=None):
    """Commit local changes and push to an existing GitHub repo. Asks confirm before any change."""
    if not _git_available():
        raise GitHubProblem("Git is not installed on this PC. Install Git from https://git-scm.com/download/win first.")
    path = _precheck_folder(folder)
    if not _is_repo(path):
        return "That folder is not a git repo yet. Use action create for a new GitHub repo, or open a repo folder first."
    auth = check_login()
    if not auth["ok"]:
        return "I cannot update the repo yet. %s" % auth["error"]
    login, token = auth["login"], auth["token"]
    branch = _current_branch(path)
    if not branch:
        return "This repo is not on a branch. Check it out on a branch (like main) first."
    origin = _origin_url(path)
    if repo:
        owner, name = parse_repo_ref(repo, login)
        if not name:
            return "Give a repo link or owner/name, or leave repo empty to use origin."
        if origin:
            old_owner, old_name = parse_repo_ref(origin)
            if (old_owner.lower(), old_name.lower()) != (owner.lower(), name.lower()):
                return ("This folder already pushes to %s, not %s/%s. Change the origin remote first if you want "
                        "a different repo." % (origin, owner, name))
        else:
            return ("This folder has no origin remote. Ask Clicker to create the repo, or add origin with git remote add "
                    "origin https://github.com/%s/%s.git first." % (owner, name))
    else:
        if not origin:
            return ("This folder has no GitHub remote yet. Give repo like owner/name, or use action create to make a new repo.")
        owner, name = parse_repo_ref(origin)
        if not owner or not name:
            return "The origin remote is not a GitHub repo link: %s. Set a GitHub remote first." % origin
    code, body = api_request("GET", "/repos/%s/%s" % (owner, name), token)
    if code != 200:
        return "I cannot update %s/%s. %s" % (owner, name, _api_error_text(code, body, "checking the repo"))
    try:
        entries = _status_entries(path)
    except GitHubProblem as exc:
        return str(exc)
    secrets = _secret_issues(path, entries)
    if secrets:
        return ("Stopped before commit. These files look private or too large for GitHub: %s. "
                "Move them out, or add them to .gitignore, then ask again." % ", ".join(secrets[:6]))
    commit_message = str(message or "").strip() or "Update from Clicker"
    summary = (
        "Update GitHub repo %s/%s?\n\nAccount: %s\nBranch: %s\nLocal changes: %d file(s)%s\nCommit message: %s\n"
        "Clicker will commit local changes and push the branch. It will not force push."
        % (owner, name, login, branch, len(entries),
           (": " + ", ".join(entries[:8])) if entries else "", commit_message)
    )
    if confirm is None or not confirm(summary):
        return "The user did not confirm the GitHub update, so nothing was changed."
    try:
        changed, note = _commit_changes(path, commit_message, login)
    except GitHubProblem as exc:
        return str(exc)
    push = _git(["push", "-u", "origin", branch], path, timeout=240)
    if push.returncode != 0:
        return _git_error(push, "push")
    local = _local_head(path)
    try:
        remote = _remote_sha(path, branch)
    except GitHubProblem as exc:
        return "Pushed %d file(s) to %s/%s branch %s, but could not check the remote: %s" % (
            len(changed), owner, name, branch, exc)
    if local and remote and local.lower() == remote.lower():
        suffix = (" " + note) if changed else " There were no local changes; the repo was already up to date."
        return "Updated GitHub repo %s/%s on branch %s. Checked: local commit %s matches GitHub.%s" % (
            owner, name, branch, local[:8], suffix)
    return ("Push finished for %s/%s branch %s, but the check did not match (local %s, GitHub %s). "
            "Open the repo on GitHub to check." % (owner, name, branch, (local[:8] or "none"), (remote[:8] or "none")))


def _published_file():
    from . import config as config_mod
    folder = os.path.dirname(os.path.abspath(config_mod.config_path()))
    return os.path.join(folder, "published.json")


def list_published():
    """Projects published to GitHub Pages from Clicker, newest first."""
    try:
        with open(_published_file(), encoding="utf-8") as f:
            items = json.load(f)
        return [x for x in items if isinstance(x, dict)][:30] if isinstance(items, list) else []
    except Exception:
        return []


def remember_published(entry):
    """Save one published project link for the phone page."""
    items = list_published()
    key = (str(entry.get("repo") or "").lower(), str(entry.get("folder") or "").lower())
    items = [x for x in items if (str(x.get("repo") or "").lower(), str(x.get("folder") or "").lower()) != key]
    items.insert(0, dict(entry))
    try:
        path = _published_file()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(items[:30], f, indent=2)
    except OSError:
        pass
    return items[:30]


def publish_phone_project(folder, repo="", title="", message="", confirm=None):
    """Publish a web project to GitHub with GitHub Pages so it can be installed on a phone from anywhere.

    Returns a dict with ok, url, repo, title and message. Raises GitHubProblem for setup problems.
    """
    from .phoneinstall import prepare_phone_install
    if not _git_available():
        raise GitHubProblem("Git is not installed on this PC. Install Git from https://git-scm.com/download/win first.")
    path = str(_precheck_folder(folder))
    try:
        install = prepare_phone_install(path, title)
    except ValueError as exc:
        raise GitHubProblem(str(exc))
    auth = check_login()
    if not auth["ok"]:
        return {"ok": False, "message": "I cannot publish yet. %s" % auth["error"]}
    login, token = auth["login"], auth["token"]
    is_repo = _is_repo(path)
    origin = _origin_url(path) if is_repo else ""
    if repo:
        owner, name = parse_repo_ref(repo, login)
    elif origin:
        owner, name = parse_repo_ref(origin)
    else:
        owner = login
        owner, name = parse_repo_ref(os.path.basename(path.rstrip("\\/")), login)
    if not owner:
        owner = login
    if not name:
        return {"ok": False, "message": "Give a repo name, like my-game or yourname/my-game."}
    if not re.match(r"^[A-Za-z0-9._-]+$", name):
        return {"ok": False, "message": "That repo name is not allowed. Use letters, numbers, dots, dashes or underscores."}
    if is_repo and origin:
        old_owner, old_name = parse_repo_ref(origin)
        if repo and (old_owner.lower(), old_name.lower()) != (owner.lower(), name.lower()):
            return {"ok": False, "message": "This folder already pushes to %s, not %s/%s. Change its origin remote first." % (origin, owner, name)}
    code, repobody = api_request("GET", "/repos/%s/%s" % (owner, name), token)
    if code not in (200, 404):
        return {"ok": False, "message": "I cannot check %s/%s. %s" % (owner, name, _api_error_text(code, repobody, "checking the repo"))}
    exists = code == 200
    if exists and repobody.get("private"):
        return {"ok": False, "message": "%s/%s is private. GitHub Pages on a free account needs a public repo. Make it public on GitHub, or publish to a new public repo name." % (owner, name)}
    branch = (_current_branch(path) if is_repo else "") or "main"
    commit_message = str(message or "").strip() or ("Publish %s from Clicker" % install["title"])
    summary = (
        "Publish this project to GitHub Pages so you can install it on your phone from anywhere?\n\n"
        "Project: %s\nFolder: %s\nRepo: %s/%s (%s)\nAccount: %s\nBranch: %s\n"
        "Clicker adds phone install files (manifest, service worker, icons, Install button) when missing, "
        "commits and pushes the folder, and turns on GitHub Pages. It will not force push.\n"
        "Phone link after GitHub finishes (about a minute): https://%s.github.io/%s/"
        % (install["title"], path, owner, name, "existing public repo" if exists else "new public repo",
           login, branch, owner.lower(), name.lower())
    )
    if confirm is None or not confirm(summary):
        return {"ok": False, "message": "The user did not confirm publishing the project, so nothing was changed."}
    if not exists:
        payload = {"name": name, "private": False, "description": ("%s - made with Clicker" % install["title"])[:300]}
        apath = "/user/repos" if owner.lower() == login.lower() else "/orgs/%s/repos" % urllib.parse.quote(owner)
        code, body = api_request("POST", apath, token, payload)
        if code not in (200, 201):
            return {"ok": False, "message": "Could not create the public repo %s/%s. %s" % (owner, name, _api_error_text(code, body, "creating the repo"))}
    if not is_repo:
        init = _git(["init", "-b", branch], path)
        if init.returncode != 0:
            init = _git(["init"], path)
            if init.returncode == 0:
                _git(["checkout", "-b", branch], path)
        if init.returncode != 0:
            return {"ok": False, "message": "Could not set up git in that folder: %s" % _git_error(init, "init")}
    elif not branch:
        branch = "main"
    if not _origin_url(path):
        add = _git(["remote", "add", "origin", "https://github.com/%s/%s.git" % (owner, name)], path)
        if add.returncode != 0:
            return {"ok": False, "message": "Could not add the GitHub remote: %s" % _git_error(add, "remote")}
    try:
        changed, note = _commit_changes(path, commit_message, login)
    except GitHubProblem as exc:
        return {"ok": False, "message": str(exc)}
    push = _git(["push", "-u", "origin", branch], path, timeout=240)
    if push.returncode != 0:
        return {"ok": False, "message": _git_error(push, "push")}
    local = _local_head(path)
    try:
        remote = _remote_sha(path, branch)
    except GitHubProblem as exc:
        return {"ok": False, "message": "Pushed the project, but could not check GitHub: %s" % exc}
    if not (local and remote and local.lower() == remote.lower()):
        return {"ok": False, "message": "Push finished, but the check did not match (local %s, GitHub %s). Open the repo to check." % (local[:8] or "none", remote[:8] or "none")}
    code, pbody = api_request("POST", "/repos/%s/%s/pages" % (owner, name), token,
                             {"source": {"branch": branch, "path": "/"}})
    if code == 409:
        code, pbody = api_request("GET", "/repos/%s/%s/pages" % (owner, name), token)
    pages_url = str((pbody or {}).get("html_url") or "").strip() if isinstance(pbody, dict) else ""
    if not pages_url:
        special = name.lower() == (owner.lower() + ".github.io")
        pages_url = "https://%s.github.io/" % owner.lower() if special else "https://%s.github.io/%s/" % (owner.lower(), name.lower())
    repo_url = "https://github.com/%s/%s" % (owner, name)
    if code not in (200, 201, 204):
        msg = _api_error_text(code, pbody, "turning on GitHub Pages")
        return {"ok": False, "url": pages_url, "repo": "%s/%s" % (owner, name),
                "message": "Pushed the project to %s, but GitHub Pages did not turn on yet: %s Open the repo on GitHub, then Settings > Pages, pick branch %s and folder /root." % (repo_url, msg, branch)}
    entry = {"title": install["title"], "folder": path, "repo": "%s/%s" % (owner, name),
             "url": pages_url, "updated": time.strftime("%Y-%m-%d %H:%M")}
    remember_published(entry)
    message = (
        "Published %s to %s with GitHub Pages. Phone install link: %s\n"
        "GitHub takes about a minute to put it online the first time. "
        "On Android Chrome tap Install app or Add to Home screen; on iPhone Safari tap Share > Add to Home screen. "
        "The link works from anywhere, even on mobile data. %s"
        % (install["title"], repo_url, pages_url, note)
    )
    return {"ok": True, "url": pages_url, "repo": "%s/%s" % (owner, name), "title": install["title"],
            "changed": changed, "message": message}


def github_publish_phone(folder, repo="", title="", message="", confirm=None):
    """Tool helper: publish a web project to GitHub Pages and return a clear message."""
    try:
        result = publish_phone_project(folder, repo=repo, title=title, message=message, confirm=confirm)
        return result.get("message") or str(result)
    except GitHubProblem as exc:
        return str(exc)
    except Exception as exc:
        return "Publish problem: %s" % str(exc)[:200]


def github_tool(action="status", folder="", repo="", visibility="private", message="", description="", branch="main", confirm=None, title=""):
    """Tool entry point used by Clicker."""
    action = str(action or "status").strip().lower()
    try:
        if action in ("status", "check"):
            return github_status(folder)
        if action in ("create", "new"):
            return github_create(folder, repo, visibility=visibility, message=message, description=description,
                                 branch=branch, confirm=confirm)
        if action in ("update", "push"):
            return github_update(folder, repo=repo, message=message, confirm=confirm)
        if action in ("publish", "phone", "pages", "publish_phone"):
            return github_publish_phone(folder, repo=repo, title=title, message=message, confirm=confirm)
        return "Unknown GitHub action '%s'. Use status, create, update or publish." % action
    except GitHubProblem as exc:
        return str(exc)
    except Exception as exc:
        return "GitHub helper problem: %s" % str(exc)[:200]
