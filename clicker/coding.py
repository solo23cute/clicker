"""Coding and game-dev help: map a project, search code, edit safely, run checks, write a game design doc."""

import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

from .config import output_dir

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv", "env", "dist", "build",
    ".idea", ".vscode", "site-packages", ".next", "coverage", ".pytest_cache",
}
CODE_EXTS = {
    ".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".html": "HTML", ".htm": "HTML",
    ".css": "CSS", ".json": "JSON", ".md": "Markdown", ".gd": "GDScript",
    ".cs": "C#", ".cpp": "C++", ".c": "C", ".h": "C/C++ header", ".java": "Java",
    ".rb": "Ruby", ".go": "Go", ".rs": "Rust", ".lua": "Lua", ".sh": "Shell",
    ".ps1": "PowerShell", ".bat": "Batch", ".sql": "SQL", ".yml": "YAML", ".yaml": "YAML",
}
TEXT_EXTS = set(CODE_EXTS) | {".txt", ".cfg", ".ini", ".toml", ".env"}
KEY_FILES = (
    "README.md", "README.txt", "package.json", "requirements.txt", "pyproject.toml",
    "setup.py", "index.html", "levels.js", "GAME_DESIGN.md", "Makefile", "Cargo.toml",
    "go.mod", ".gitignore",
)
ENTRY_NAMES = ("index.html", "main.py", "app.py", "main.js", "server.js", "main.gd")


def _walk(base):
    for root_dir, dirs, files in os.walk(str(base), onerror=lambda _e: None):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and (not d.startswith(".") or d == ".github")]
        yield root_dir, dirs, files


def _rel(base, path):
    try:
        return os.path.relpath(path, base).replace("\\", "/")
    except ValueError:
        return path


def _folder(path):
    raw = str(path or "").strip() or "~"
    return Path(os.path.abspath(os.path.expandvars(os.path.expanduser(raw))))


def project_overview(path):
    base = _folder(path)
    if not base.is_dir():
        return "That folder does not exist: %s" % base
    counts = {}
    total = 0
    key_found = []
    tests = []
    entries = []
    tree = []
    for root_dir, dirs, files in _walk(base):
        dirs.sort()
        files.sort()
        rel_root = _rel(base, root_dir)
        depth = 0 if rel_root == "." else rel_root.count("/") + 1
        if depth <= 1:
            for name in files[:25]:
                if len(tree) < 60:
                    tree.append((rel_root + "/" if rel_root != "." else "") + name)
        for name in files:
            total += 1
            ext = os.path.splitext(name)[1].lower()
            label = CODE_EXTS.get(ext)
            if label:
                counts[label] = counts.get(label, 0) + 1
            rel = _rel(base, os.path.join(root_dir, name))
            low = name.lower()
            if depth == 0 and name in KEY_FILES and name not in key_found:
                key_found.append(name)
            if (low.startswith(("test_", "test-")) or low.endswith(("_test.py", ".test.js", ".spec.js"))
                    or "_test." in low):
                tests.append(rel)
            if name in ENTRY_NAMES and depth <= 1 and len(entries) < 8:
                entries.append(rel)
    if total == 0:
        return "The folder %s is empty." % base
    lines = ["Project: %s" % base, "Files found: %d" % total]
    if counts:
        top = sorted(counts.items(), key=lambda kv: -kv[1])
        lines.append("Code: " + ", ".join("%s (%d)" % (k, v) for k, v in top[:10]))
    if key_found:
        lines.append("Key files: " + ", ".join(key_found))
    if entries:
        lines.append("Looks like entry files: " + ", ".join(entries))
    lines.append("Tests: " + (", ".join(tests[:10]) if tests else "none found"))
    if tree:
        lines.append("Top files and folders:")
        lines.extend("  " + item for item in tree[:45])
    return "\n".join(lines)


def search_in_files(folder, query, extensions="", limit=40):
    base = _folder(folder)
    if not base.is_dir():
        return "That folder does not exist: %s" % base
    query = str(query or "")
    if not query.strip():
        return "Give a word or piece of code to search for."
    exts = {("." + e.strip().lstrip(".")).lower() for e in str(extensions or "").replace(" ", ",").split(",") if e.strip()}
    try:
        limit = max(1, min(120, int(limit or 40)))
    except (TypeError, ValueError):
        limit = 40
    matches = []
    scanned = 0
    stop = False
    for root_dir, dirs, files in _walk(base):
        for name in sorted(files):
            ext = os.path.splitext(name)[1].lower()
            if ext not in TEXT_EXTS:
                continue
            if exts and ext not in exts:
                continue
            full = os.path.join(root_dir, name)
            try:
                if os.path.getsize(full) > 800000:
                    continue
                raw = open(full, "rb").read()
            except OSError:
                continue
            if b"\x00" in raw[:2000]:
                continue
            scanned += 1
            text = raw.decode("utf-8", "replace")
            for number, line in enumerate(text.splitlines(), 1):
                if query.lower() in line.lower():
                    matches.append("%s:%d: %s" % (_rel(base, full), number, line.strip()[:180]))
                    if len(matches) >= limit:
                        stop = True
                        break
            if stop:
                break
        if stop:
            break
    if not matches:
        return "No matches for '%s' in %s (%d text files checked)." % (query, base, scanned)
    return "Matches for '%s' in %s (%d found):\n%s" % (query, base, len(matches), "\n".join(matches))


def replace_in_file(path, find, replace, all_matches=False):
    raw = str(path or "").strip()
    if not raw:
        return "Give the path of the file to change."
    target = Path(os.path.abspath(os.path.expanduser(raw)))
    if not target.is_file():
        return "File not found: %s" % target
    text = target.read_text(encoding="utf-8", errors="replace")
    find = str(find if find is not None else "")
    if not find:
        return "Give the exact text to find."
    replace = str(replace if replace is not None else "")
    count = text.count(find)
    if count == 0:
        return "That text is not in %s. Read the file again and copy the exact text." % target.name
    if count > 1 and not all_matches:
        return "That text appears %d times in %s. Give more text to make it unique, or set all to true." % (count, target.name)
    if all_matches:
        text = text.replace(find, replace)
        target.write_text(text, encoding="utf-8")
        return "Changed %d places in %s." % (count, target)
    target.write_text(text.replace(find, replace, 1), encoding="utf-8")
    return "Changed 1 place in %s." % target


def _js_checker():
    env_bun = os.environ.get("FREEBUFF_BUN")
    for name in (env_bun, "bun", "node"):
        if name and (os.path.isfile(name) or shutil.which(name)):
            return shutil.which(name) or name
    return None


def _syntax_js(checker, code):
    tmp = tempfile.mkdtemp(prefix="clicker_js_")
    try:
        src = os.path.join(tmp, "check.js")
        with open(src, "w", encoding="utf-8") as f:
            f.write(code)
        if "bun" in os.path.basename(checker).lower():
            cmd = [checker, "build", src, "--outfile", os.path.join(tmp, "out.js")]
        else:
            cmd = [checker, "--check", src]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30, creationflags=CREATE_NO_WINDOW)
        except Exception as exc:
            return "could not run the checker: %s" % exc
        if res.returncode == 0:
            return ""
        rows = []
        for line in (res.stderr or res.stdout or "").strip().splitlines():
            if tmp in line:
                line = line.replace(tmp, "<code>").replace("\\", "/")
            rows.append(line.strip())
            if len(rows) >= 6:
                break
        return " ".join(rows)[:500]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _run(cmd, cwd, timeout):
    try:
        res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
        return res.returncode, (res.stdout or "") + "\n" + (res.stderr or "")
    except Exception as exc:
        return 1, str(exc)


def test_project(folder, run_tests=True, allow_commands=True):
    base = _folder(folder)
    if not base.is_dir():
        return "That folder does not exist: %s" % base
    lines = []
    failed = False
    py_files, js_files, html_files, json_files = [], [], [], []
    for root_dir, dirs, files in _walk(base):
        for name in files:
            full = os.path.join(root_dir, name)
            ext = os.path.splitext(name)[1].lower()
            if ext == ".py":
                py_files.append(full)
            elif ext in (".js", ".mjs"):
                js_files.append(full)
            elif ext in (".html", ".htm"):
                html_files.append(full)
            elif ext == ".json":
                json_files.append(full)

    py_bad = []
    for full in py_files[:200]:
        try:
            compile(open(full, encoding="utf-8", errors="replace").read(), full, "exec")
        except SyntaxError as exc:
            py_bad.append("%s line %s: %s" % (_rel(str(base), full), exc.lineno, exc.msg))
        except Exception as exc:
            py_bad.append("%s: %s" % (_rel(str(base), full), exc))
    if py_files:
        if py_bad:
            failed = True
            lines.append("Python syntax: FAIL (%d of %d files)" % (len(py_bad), len(py_files)))
            lines.extend("  " + item for item in py_bad[:8])
        else:
            lines.append("Python syntax: OK (%d files)" % min(len(py_files), 200))

    checker = _js_checker() if allow_commands else None
    js_bad = []
    js_checked = 0
    if js_files or html_files:
        if checker is None:
            lines.append("JavaScript syntax: skipped (needs the commands switch and bun or node).")
        else:
            for full in js_files[:40]:
                js_checked += 1
                err = _syntax_js(checker, open(full, encoding="utf-8", errors="replace").read())
                if err:
                    js_bad.append("%s: %s" % (_rel(str(base), full), err))
            for full in html_files[:16]:
                text = open(full, encoding="utf-8", errors="replace").read()
                for index, code in enumerate(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>\s*(.*?)</script>", text, re.S | re.I)):
                    if not code.strip():
                        continue
                    js_checked += 1
                    err = _syntax_js(checker, code)
                    if err:
                        js_bad.append("%s script %d: %s" % (_rel(str(base), full), index + 1, err))
            if js_bad:
                failed = True
                lines.append("JavaScript syntax: FAIL (%d of %d checked)" % (len(js_bad), js_checked))
                lines.extend("  " + item for item in js_bad[:8])
            else:
                lines.append("JavaScript syntax: OK (%d checked)" % js_checked)

    json_bad = []
    for full in json_files[:60]:
        try:
            json.loads(open(full, encoding="utf-8", errors="replace").read())
        except Exception as exc:
            json_bad.append("%s: %s" % (_rel(str(base), full), str(exc)[:80]))
    if json_files:
        if json_bad:
            failed = True
            lines.append("JSON: FAIL (%d of %d files)" % (len(json_bad), len(json_files)))
            lines.extend("  " + item for item in json_bad[:5])
        else:
            lines.append("JSON: OK (%d files)" % min(len(json_files), 60))

    py_tests = [f for f in py_files if os.path.basename(f).lower().startswith("test_")
                or os.path.basename(f).lower().endswith("_test.py")]
    js_tests = [f for f in js_files if f.endswith((".test.js", ".spec.js"))]
    has_pkg_test = False
    pkg = base / "package.json"
    if pkg.is_file():
        try:
            has_pkg_test = bool(json.loads(pkg.read_text(encoding="utf-8", errors="replace")).get("scripts", {}).get("test"))
        except Exception:
            has_pkg_test = False

    if not run_tests:
        lines.append("Tests: skipped (run_tests is false).")
    elif not (py_tests or js_tests):
        note = " (package.json has a test script: run it with run_command)" if has_pkg_test else ""
        lines.append("Tests: no test files found%s. Only syntax checks ran." % note)
    elif not allow_commands:
        lines.append("Tests: skipped (needs the commands switch).")
    else:
        if py_tests:
            if importlib.util.find_spec("pytest") is not None:
                code, out = _run([sys.executable, "-m", "pytest", "-q"], base, 180)
                label = "pytest"
            else:
                code, out = _run([sys.executable, "-m", "unittest", "discover", "-q"], base, 180)
                label = "unittest"
            tail = [row for row in out.strip().splitlines() if row.strip()][-12:]
            if code == 0:
                lines.append("Tests: passed (%s, %d test files)" % (label, len(py_tests)))
            else:
                failed = True
                lines.append("Tests: FAILED (%s)" % label)
                lines.extend("  " + row[:200] for row in tail)
        if js_tests:
            if checker and "bun" in os.path.basename(checker).lower():
                code, out = _run([checker, "test"], base, 120)
                tail = [row for row in out.strip().splitlines() if row.strip()][-10:]
                if code == 0:
                    lines.append("Tests: passed (bun test, %d test files)" % len(js_tests))
                else:
                    failed = True
                    lines.append("Tests: FAILED (bun test)")
                    lines.extend("  " + row[:200] for row in tail)
            else:
                lines.append("Tests: %d JavaScript test files found. Run them with run_command." % len(js_tests))

    header = "Check of %s" % base
    if failed:
        footer = "Result: SOME CHECKS FAILED. Fix the problems shown and run test_project again."
    else:
        footer = "Result: ALL CHECKS PASSED."
    return "\n".join([header] + lines + [footer])


def repo_from_url(url):
    """Return (owner, repo) from a GitHub link or owner/repo text, or None."""
    raw = str(url or "").strip()
    if not raw:
        return None
    raw = raw.split("?")[0].split("#")[0].rstrip("/")
    match = re.search(r"github\.com[/:]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", raw)
    if not match:
        match = re.match(r"^([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)$", raw)
    if not match:
        return None
    owner, repo = match.group(1), match.group(2)
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if not owner or not repo or repo.lower() in ("blob", "tree", "issues", "pulls"):
        return None
    return owner, repo


def _download(url, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": "Clicker"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def get_repo(url, folder=None, branch=None, root=None):
    """Download a public GitHub repo zip into a folder so Clicker can read and improve it."""
    parsed = repo_from_url(url)
    if not parsed:
        return "That does not look like a GitHub repo link. Give a link like https://github.com/owner/repo."
    owner, repo = parsed
    raw = str(url or "")
    branches = [branch] if branch else []
    match = re.search(r"/tree/([A-Za-z0-9_.-]+)", raw)
    if match and not branch:
        branches.append(match.group(1))
    branches += ["main", "master"]
    data = None
    errors = []
    tried = set()
    for name in branches:
        if not name or name in tried:
            continue
        tried.add(name)
        try:
            data = _download("https://codeload.github.com/%s/%s/zip/refs/heads/%s" % (owner, repo, name))
            break
        except Exception as exc:
            errors.append("%s: %s" % (name, str(exc)[:60]))
    if data is None:
        return "I could not download %s/%s. Check the link and the internet. (%s)" % (owner, repo, "; ".join(errors[:2]))
    if folder:
        dest = _folder(folder)
    else:
        dest = Path(root or output_dir("projects")) / repo
    if dest.exists() and any(dest.iterdir()):
        dest = dest.with_name(dest.name + "_" + time.strftime("%Y%m%d_%H%M%S"))
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                parts = info.filename.replace("\\", "/").split("/", 1)
                if len(parts) < 2 or not parts[1]:
                    continue
                rel = parts[1]
                if ".." in rel.split("/") or rel.startswith("/"):
                    continue
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as out:
                    out.write(src.read())
                count += 1
    except zipfile.BadZipFile:
        return "The download from %s/%s was not a zip file." % (owner, repo)
    if count == 0:
        return "The download from %s/%s was empty." % (owner, repo)
    return ("Downloaded %s/%s to %s (%d files). Next: call project_overview on that folder, read the code, "
            "then improve it, check it with test_project, and zip or share the result." % (owner, repo, dest, count))


def _suggest_kind(idea):
    text = str(idea or "").lower()
    rules = (
        ("breakout", ("breakout", "brick", "paddle", "arkanoid")),
        ("shooter", ("shoot", "space", "spaceship", "alien", "galaga", "bullet", "invader")),
        ("runner", ("runner", "running", "endless", "dash", "obstacle", "jump over")),
        ("memory", ("memory", "match", "pairs", "cards", "matching")),
        ("3d_collect", ("3d", "coin", "collect", "maze", "dungeon", "explore")),
        ("platformer", ("platform", "jump", "mario", "adventure", "knight", "cat", "robot")),
    )
    for kind, words in rules:
        if any(word in text for word in words):
            return kind
    return "platformer"


def game_design_doc(title, idea, folder=None):
    title = str(title or "").strip() or "My Game"
    idea = str(idea or "").strip() or "A fun small game made with Clicker."
    kind = _suggest_kind(idea)
    if folder:
        target_dir = Path(os.path.abspath(os.path.expandvars(os.path.expanduser(str(folder)))))
    else:
        safe = "".join(ch for ch in title if ch.isalnum() or ch in " -_").strip().replace(" ", "_") or "MyGame"
        target_dir = Path(output_dir("games")) / safe
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / "GAME_DESIGN.md"
    doc = """# {title} - Game Design

## The dream
{idea}

## Genre and feel
- Best starting kind: {kind}
- One sentence pitch: {idea}
- Mood: bright, smooth and fun in short 5-minute sessions.

## Core loop
1. The player learns the controls in the first 5 seconds.
2. Each level adds one small new challenge.
3. The player earns a clear reward (coins, score, stars or a new stage).
4. A short win screen invites one more try.

## Controls
- Keyboard: arrow keys or WASD to move, Space to jump or act, R to restart.
- Mouse and touch: tap or drag, with big round buttons on phones.
- Show the controls on screen at the start of level 1.

## Levels
- Level 1: easy and welcoming. Teach one idea.
- Level 2: add one new danger or twist.
- Level 3: a fun final test with a clear goal.
- Keep all level data in levels.js so anyone can edit it.

## Art, sound and 3D
- Title text with the game name and accent color.
- Logo image with create_image, saved inside the game folder.
- Simple particles, glow and a few beeps for feedback.
- Optional 3D models with create_3d_model for pickups or heroes.

## Build plan (checklist)
- [ ] Make the game with make_game (kind: {kind}) or write a custom HTML5 game with write_file.
- [ ] Make a logo and any art with create_image and put the files in the game folder.
- [ ] Polish levels in levels.js and test all 3 levels.
- [ ] Run test_project on the game folder.
- [ ] Open the game in the browser and try it.
- [ ] Share it with share_folder (phone link and QR code) and zip_folder.

## Playtest questions
- Can a new player move and win without help?
- Is the first level fun in under 30 seconds?
- Does it work with touch on a small screen?
- What is the one thing to make better next?
""".format(title=title, idea=idea, kind=kind)
    path.write_text(doc, encoding="utf-8")
    return ("Wrote the game design doc to %s. Suggested kind: %s. Next: build it with make_game or write a custom "
            "game, make a logo with create_image, check it with test_project, open it, and share it with share_folder." % (path, kind))
