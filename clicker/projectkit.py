"""Create ready-to-use project folders with starter files, plans and AI helper files."""

import json
import os
import re
from pathlib import Path

from .config import output_dir

KINDS = {
    "ai": "AI app",
    "python": "Python project",
    "web": "Website",
    "node": "Node.js project",
    "automation": "Automation scripts",
    "docs": "Writing project",
    "game": "Game project",
}

KIND_WORDS = [
    ("ai", ("ai ", " a.i", "chatbot", "artificial intelligence", "machine learning", "llm",
            "ollama", "openai", "gpt", "neural", "chat bot", "ai app", "ai assistant",
            "ai agent", "ai tool", "ai project", "predict", "classifier")),
    ("game", ("game", "platformer", "shooter", "racer", "puzzle game")),
    ("web", ("website", "web site", "web app", "webapp", "landing page", "portfolio",
             "webpage", "web page", "html", "personal site", "blog")),
    ("node", ("node", "javascript", "express", "discord bot", "npm")),
    ("automation", ("automation", "automate", "batch", "rename files", "organize files",
                    "watch folder", "auto sort", "automatic")),
    ("python", ("python", "script", "scraper", "cli", "calculator", "desktop tool", "bot")),
    ("docs", ("document", "write a book", "writing", "outline", "notes", "essay", "story plan")),
]


def _clean(text, limit=500):
    return " ".join(str(text or "").split())[:limit].strip()


def _slug(text):
    slug = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:36].strip("-")
    return slug or "clicker-project"


def _title_from_idea(idea):
    words = [w for w in re.findall(r"[A-Za-z0-9]+", idea) if len(w) > 2][:5]
    return " ".join(w[:1].upper() + w[1:] for w in words) or "My Project"


def detect_kind(idea, kind="auto"):
    kind = str(kind or "auto").strip().lower()
    if kind and kind != "auto":
        if kind not in KINDS:
            raise ValueError("I do not know the project kind '%s'. Use auto, ai, python, web, node, automation, docs or game." % kind)
        return kind
    text = " " + _clean(idea).lower() + " "
    for candidate, words in KIND_WORDS:
        if any(word in text for word in words):
            return candidate
    return "python"


def _files_for(kind, title, idea, slug):
    idea_line = idea or title
    common = {
        "README.md": (
            "# %s\n\n"
            "## What this is\n%s\n\n"
            "## Run it\n%s\n\n"
            "## Files\n"
            "- `PLAN.md`: the goal, steps and milestones.\n"
            "- `TASKS.md`: a checklist to tick off as the work gets done.\n"
            "- `AGENTS.md`: instructions for Clicker or any AI helper that works on this project.\n\n"
            "## Notes\nThis project is yours. Keep your own ideas in `PLAN.md` and mark tasks done in `TASKS.md`.\n"
        ),
        "PLAN.md": (
            "# Plan: %s\n\n"
            "## Goal\n%s\n\n"
            "## Steps\n"
            "- [ ] Read the idea and write the main features.\n"
            "- [ ] Build the first working version.\n"
            "- [ ] Test it and fix what fails.\n"
            "- [ ] Add polish and your own ideas.\n\n"
            "## Ideas to try\n"
            "- Make the first feature work well before adding more.\n"
            "- Ask Clicker to add one feature at a time and test after each change.\n"
        ),
        "TASKS.md": (
            "# Tasks: %s\n\n"
            "- [ ] Build the main feature.\n"
            "- [ ] Test the project.\n"
            "- [ ] Fix any problems.\n"
            "- [ ] Add one extra feature from my idea: %s\n"
            "- [ ] Write short notes on how to use it.\n"
        ),
        "AGENTS.md": (
            "# Notes for AI helpers\n\n"
            "This folder is the project \"%s\".\n\n"
            "## What to do\n"
            "1. Read README.md, PLAN.md and TASKS.md first.\n"
            "2. Keep changes small and test after each change.\n"
            "3. Tick tasks in TASKS.md when they really work.\n"
            "4. Keep all keys and passwords out of the project. Use example config files only.\n"
            "5. Run the checks below before saying the work is done.\n\n"
            "## User idea\n%s\n"
        ),
        ".gitignore": "__pycache__/\n*.pyc\n.env\nconfig.json\nnode_modules/\ndata/private/\n",
    }
    common["PLAN.md"] = common["PLAN.md"] % (title, idea_line)
    common["TASKS.md"] = common["TASKS.md"] % (title, idea_line)
    common["AGENTS.md"] = common["AGENTS.md"] % (title, idea_line)
    files = {}

    if kind == "ai":
        files.update(common)
        files["README.md"] = (
            "# %s\n\n"
            "## What this is\nAn AI project starter for: %s\n\n"
            "## Run it\n"
            "1. Install Ollama from ollama.com and pull a model, for example `ollama pull llama3.1`.\n"
            "2. Optional: copy `config.example.json` to `config.json` and change the model name.\n"
            "3. Ask one question: `python app.py \"Hello, help me with my idea\"`\n"
            "4. Or chat: `python app.py`\n\n"
            "It uses only the Python standard library. It talks to a local Ollama server at "
            "`http://127.0.0.1:11434`. Keep API keys in `.env`, never in the project files.\n\n"
            "## Files\n"
            "- `app.py`: working starter chat app.\n"
            "- `prompts.py`: system prompt and prompt builder.\n"
            "- `config.example.json` and `.env.example`: safe example settings.\n"
            "- `tests/test_app.py`: tests that need no model.\n"
            "- `data/` and `docs/`: your own notes and inputs.\n"
            "- `PLAN.md`, `TASKS.md`, `AGENTS.md`: project plan and AI helper notes.\n\n"
            "## Check it\n`python -m unittest discover -s tests`\n"
        ) % (title, idea_line)
        files["prompts.py"] = (
            '"""Prompts for %s."""\n\n'
            "SYSTEM_PROMPT = (\n"
            "    \"You are a helpful, clear and honest AI assistant. \"\n"
            "    \"Answer in simple language. Say plainly when you are not sure.\"\n"
            ")\n\n"
            "USER_IDEA = %r\n\n\n"
            "def build_prompt(question):\n"
            "    \"\"\"Put the user's question together with the project idea.\"\"\"\n"
            "    question = str(question or \"\").strip()\n"
            "    return \"Project idea: \" + USER_IDEA + \"\\n\\nUser question: \" + question\n"
        ) % (title, idea_line)
        files["config.example.json"] = json.dumps({
            "provider": "ollama",
            "base_url": "http://127.0.0.1:11434",
            "model": "llama3.1",
            "temperature": 0.7,
            "timeout_seconds": 120,
        }, indent=2) + "\n"
        files[".env.example"] = (
            "# Copy to .env only if you need keys. Never share your .env file.\n"
            "CLICKER_AI_PROVIDER=ollama\n"
            "OLLAMA_BASE_URL=http://127.0.0.1:11434\n"
            "OLLAMA_MODEL=llama3.1\n"
            "# OPENAI_API_KEY=\n"
        )
        files["requirements.txt"] = "# Starter uses only Python standard library.\n"
        files["app.py"] = (
            '"""Starter AI chat app for %s."""\n\n'
            "import json\n"
            "import os\n"
            "import sys\n"
            "import urllib.error\n"
            "import urllib.request\n\n"
            "from prompts import SYSTEM_PROMPT, build_prompt\n\n"
            "DEFAULTS = {\n"
            "    \"provider\": \"ollama\",\n"
            "    \"base_url\": \"http://127.0.0.1:11434\",\n"
            "    \"model\": \"llama3.1\",\n"
            "    \"timeout_seconds\": 120,\n"
            "}\n\n\n"
            "def load_config(path=None):\n"
            "    \"\"\"Load config.json, or config.example.json, with safe defaults.\"\"\"\n"
            "    here = os.path.dirname(os.path.abspath(__file__))\n"
            "    target = path or os.path.join(here, \"config.json\")\n"
            "    example = os.path.join(here, \"config.example.json\")\n"
            "    config = dict(DEFAULTS)\n"
            "    for candidate in (target, example):\n"
            "        try:\n"
            "            with open(candidate, encoding=\"utf-8\") as f:\n"
            "                data = json.load(f)\n"
            "            if isinstance(data, dict):\n"
            "                config.update(data)\n"
            "            break\n"
            "        except (OSError, ValueError):\n"
            "            continue\n"
            "    if os.environ.get(\"OLLAMA_MODEL\"):\n"
            "        config[\"model\"] = os.environ[\"OLLAMA_MODEL\"]\n"
            "    if os.environ.get(\"OLLAMA_BASE_URL\"):\n"
            "        config[\"base_url\"] = os.environ[\"OLLAMA_BASE_URL\"]\n"
            "    return config\n\n\n"
            "def ask_ai(question, config=None):\n"
            "    \"\"\"Ask the local Ollama model one question and return its answer.\"\"\"\n"
            "    cfg = config or load_config()\n"
            "    base = str(cfg.get(\"base_url\") or DEFAULTS[\"base_url\"]).rstrip(\"/\")\n"
            "    url = base + \"/api/generate\"\n"
            "    payload = {\n"
            "        \"model\": str(cfg.get(\"model\") or DEFAULTS[\"model\"]),\n"
            "        \"prompt\": build_prompt(question),\n"
            "        \"system\": SYSTEM_PROMPT,\n"
            "        \"stream\": False,\n"
            "    }\n"
            "    request = urllib.request.Request(\n"
            "        url, data=json.dumps(payload).encode(\"utf-8\"),\n"
            "        headers={\"Content-Type\": \"application/json\"})\n"
            "    try:\n"
            "        with urllib.request.urlopen(request, timeout=float(cfg.get(\"timeout_seconds\", 120))) as response:\n"
            "            data = json.loads(response.read().decode(\"utf-8\", \"replace\"))\n"
            "    except (urllib.error.URLError, OSError, ValueError) as exc:\n"
            "        return (\"I could not reach the local AI model at %%s. Start Ollama, pull a model, \"\n"
            "                \"then try again. Details: %%s\" %% (url, exc))\n"
            "    answer = str(data.get(\"response\") or \"\").strip()\n"
            "    return answer or \"The model gave no answer.\"\n\n\n"
            "def main(argv=None):\n"
            "    argv = list(sys.argv[1:] if argv is None else argv)\n"
            "    if argv:\n"
            "        print(ask_ai(\" \".join(argv)))\n"
            "        return 0\n"
            "    print(\"Local AI project. Type a question, or quit.\")\n"
            "    while True:\n"
            "        try:\n"
            "            line = input(\"You: \").strip()\n"
            "        except (EOFError, KeyboardInterrupt):\n"
            "            break\n"
            "        if not line or line.lower() in (\"quit\", \"exit\"):\n"
            "            break\n"
            "        print(\"AI: \" + ask_ai(line))\n"
            "    return 0\n\n\n"
            "if __name__ == \"__main__\":\n"
            "    raise SystemExit(main())\n"
        ) % title
        files["tests/test_app.py"] = (
            "import os\nimport sys\nimport unittest\n\n"
            "sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))\n\n"
            "import app\nimport prompts\n\n\n"
            "class TestStarter(unittest.TestCase):\n"
            "    def test_prompt_has_question(self):\n"
            "        self.assertIn(\"hello\", prompts.build_prompt(\"hello\"))\n\n"
            "    def test_config_has_model(self):\n"
            "        config = app.load_config(\"missing-file.json\")\n"
            "        self.assertTrue(config.get(\"model\"))\n"
            "        self.assertTrue(config.get(\"base_url\"))\n\n\n"
            "if __name__ == \"__main__\":\n"
            "    unittest.main()\n"
        )
        files["data/README.md"] = "# Data\nPut your own input files here. Keep private data out of shared folders.\n"
        files["docs/IDEAS.md"] = "# Ideas for %s\n\n- Add a feature: %s\n" % (title, idea_line)
        return files

    if kind == "python":
        files.update(common)
        files["README.md"] = (
            "# %s\n\n## What this is\n%s\n\n## Run it\n`python main.py`\n\n## Check it\n`python -m unittest discover -s tests`\n\n"
            "## Files\n- `main.py`: starter program.\n- `tests/test_main.py`: starter tests.\n- `PLAN.md`, `TASKS.md`, `AGENTS.md`: plan and helper notes.\n"
        ) % (title, idea_line)
        files["main.py"] = (
            '"""%s - starter Python project."""\n\nimport sys\n\n\n'
            "def greet(name):\n"
            "    name = str(name or \"\").strip() or \"friend\"\n"
            "    return \"Hello, %%s! This is %%s.\" %% (name, %r)\n\n\n"
            "def main(argv=None):\n"
            "    argv = list(sys.argv[1:] if argv is None else argv)\n"
            "    print(greet(\" \".join(argv) if argv else \"\"))\n"
            "    return 0\n\n\n"
            "if __name__ == \"__main__\":\n"
            "    raise SystemExit(main())\n"
        ) % (title, title)
        files["tests/test_main.py"] = (
            "import os\nimport sys\nimport unittest\n\n"
            "sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))\n\n"
            "import main\n\n\n"
            "class TestMain(unittest.TestCase):\n"
            "    def test_greet_uses_name(self):\n"
            "        self.assertIn(\"Ada\", main.greet(\"Ada\"))\n\n"
            "    def test_greet_without_name(self):\n"
            "        self.assertIn(\"friend\", main.greet(\"\"))\n\n\n"
            "if __name__ == \"__main__\":\n"
            "    unittest.main()\n"
        )
        files["requirements.txt"] = "# Add packages here when you need them.\n"
        files["data/README.md"] = "# Data\nPut your input files here.\n"
        return files

    if kind == "web":
        files.update(common)
        files["README.md"] = (
            "# %s\n\n## What this is\n%s\n\n## Run it\nOpen `index.html` in a browser, or serve the folder with `python -m http.server 8000`.\n\n"
            "## Files\n- `index.html`, `style.css`, `app.js`: your website.\n- `assets/`: put your own images here.\n- `PLAN.md`, `TASKS.md`, `AGENTS.md`: plan and helper notes.\n"
        ) % (title, idea_line)
        files["index.html"] = (
            "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>%s</title>\n<link rel=\"stylesheet\" href=\"style.css\">\n</head>\n<body>\n"
            "<main>\n<h1>%s</h1>\n<p>%s</p>\n<button id=\"hello\" type=\"button\">Say hello</button>\n"
            "<p id=\"out\" role=\"status\"></p>\n</main>\n<script src=\"app.js\"></script>\n</body>\n</html>\n"
        ) % (title, title, idea_line)
        files["style.css"] = (
            ":root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;"
            "font-family:'Segoe UI',system-ui,Arial,sans-serif;background:radial-gradient(circle at 50% 0,#0e4a63,transparent 60%),#030a14;color:#e6fbff}\n"
            "main{width:min(680px,92vw);padding:32px;background:#0b1f33;border:1px solid rgba(34,211,238,.35);border-radius:20px}\n"
            "h1{color:#22d3ee;margin-top:0}button{background:#0e7490;color:#fff;border:0;border-radius:999px;padding:12px 18px;font-weight:700;cursor:pointer}\n"
        )
        files["app.js"] = (
            "var btn = document.getElementById('hello');\n"
            "var out = document.getElementById('out');\n"
            "btn.addEventListener('click', function(){ out.textContent = 'Hello from %s!'; });\n"
        ) % title.replace("'", "")
        files["assets/README.md"] = "# Assets\nPut your own pictures, icons and fonts here.\n"
        return files

    if kind == "node":
        files.update(common)
        safe = title.replace("`", "'").replace('"', "'")
        files["README.md"] = (
            "# %s\n\n## What this is\n%s\n\n## Run it\n`node index.js`\n\n## Check it\n`node test.js`\n\n"
            "## Files\n- `package.json`: project settings.\n- `index.js`: starter app.\n- `test.js`: starter check.\n"
        ) % (title, idea_line)
        files["package.json"] = json.dumps({
            "name": slug, "version": "1.0.0", "private": True, "description": idea_line,
            "main": "index.js", "scripts": {"start": "node index.js", "test": "node test.js"},
        }, indent=2) + "\n"
        files["index.js"] = (
            "\"use strict\";\nfunction greet(name) {\n  const who = String(name || '').trim() || 'friend';\n"
            "  return `Hello, ${who}! This is %s.`;\n}\n"
            "if (require.main === module) {\n  console.log(greet(process.argv.slice(2).join(' ')));\n}\nmodule.exports = { greet };\n"
        ) % safe
        files["test.js"] = (
            "const assert = require('assert');\nconst { greet } = require('./index.js');\n"
            "assert.ok(greet('Ada').includes('Ada'));\nassert.ok(greet('').includes('friend'));\nconsole.log('All starter checks passed.');\n"
        )
        files["data/README.md"] = "# Data\nPut your data files here.\n"
        return files

    if kind == "automation":
        files.update(common)
        files["README.md"] = (
            "# %s\n\n## What this is\n%s\n\n## Run it\n`python run_task.py`\n\n"
            "## Files\n- `run_task.py`: starter task runner.\n- `tasks.example.json`: example task list. Copy it to `tasks.json` and edit.\n"
        ) % (title, idea_line)
        files["tasks.example.json"] = json.dumps({
            "tasks": [{"name": "Example task", "action": "say", "message": idea_line}]
        }, indent=2) + "\n"
        files["run_task.py"] = (
            '"""%s - starter automation runner."""\n\nimport json\nimport sys\nfrom pathlib import Path\n\n\n'
            "def load_tasks(path=None):\n"
            "    here = Path(__file__).resolve().parent\n"
            "    target = Path(path) if path else (here / \"tasks.json\")\n"
            "    if not target.is_file():\n"
            "        target = here / \"tasks.example.json\"\n"
            "    with open(target, encoding=\"utf-8\") as f:\n"
            "        data = json.load(f)\n"
            "    return list(data.get(\"tasks\") or [])\n\n\n"
            "def run_tasks(tasks):\n"
            "    done = []\n"
            "    for task in tasks:\n"
            "        action = str(task.get(\"action\") or \"say\")\n"
            "        if action == \"say\":\n"
            "            print(task.get(\"message\") or task.get(\"name\") or \"Hello\")\n"
            "        else:\n"
            "            raise ValueError(\"Unknown task action: %%s\" %% action)\n"
            "        done.append(task.get(\"name\") or action)\n"
            "    return done\n\n\n"
            "def main():\n"
            "    done = run_tasks(load_tasks())\n"
            "    print(\"Done %%d task(s).\" %% len(done))\n"
            "    return 0\n\n\n"
            "if __name__ == \"__main__\":\n"
            "    raise SystemExit(main())\n"
        ) % title
        return files

    if kind == "docs":
        files.update(common)
        files["README.md"] = (
            "# %s\n\n## What this is\n%s\n\nOpen `OUTLINE.md`, then write in `DRAFT.md`.\n\n"
            "## Files\n- `OUTLINE.md`: sections to write.\n- `DRAFT.md`: your writing.\n- `PLAN.md`, `TASKS.md`, `AGENTS.md`: plan and helper notes.\n"
        ) % (title, idea_line)
        files["OUTLINE.md"] = (
            "# %s - Outline\n\n## Main idea\n%s\n\n## Sections\n1. Opening\n2. Main points\n3. Examples\n4. Ending\n\n## Notes\n- Add your own ideas here.\n"
        ) % (title, idea_line)
        files["DRAFT.md"] = "# %s\n\n%s\n\n" % (title, idea_line)
        return files

    files.update(common)
    files["README.md"] = "# %s\n\n## What this is\nA game project for: %s\n\nOpen `index.html` to play.\n" % (title, idea_line)
    return files


def create_project(idea, folder=None, title="", kind="auto", root=None):
    """Create a project folder with starter code, plan, tasks and AI helper files."""
    idea = _clean(idea, 600)
    title = _clean(title, 60)
    if not idea and not title:
        raise ValueError("Tell me your project idea first.")
    chosen = detect_kind(idea or title, kind)
    idea = idea or title
    title = title or _title_from_idea(idea)
    slug = _slug(title) if title else _slug(idea)
    if folder:
        target = Path(os.path.expandvars(os.path.expanduser(str(folder)))).resolve()
        if target.exists() and any(target.iterdir()):
            raise ValueError("That folder already has files. Give a new folder name: %s" % target)
    else:
        base = Path(os.path.expandvars(os.path.expanduser(str(root or output_dir("projects"))))).resolve()
        target = base / slug
        n = 2
        while target.exists() and any(target.iterdir()):
            target = base / ("%s-%d" % (slug, n))
            n += 1
    target.mkdir(parents=True, exist_ok=True)
    if chosen == "game":
        from . import gamekit
        if not (target / "index.html").is_file():
            gamekit.create_game_from_idea(idea, str(target), title=title)
        extra = {
            "PLAN.md": "# Plan: %s\n\n## Goal\n%s\n\n- [ ] Add my own levels and art.\n- [ ] Test on PC and phone.\n" % (title, idea),
            "TASKS.md": "# Tasks: %s\n\n- [ ] Play the starter game.\n- [ ] Add one new level with Clicker.\n- [ ] Install it on my phone.\n" % title,
            "AGENTS.md": "# Notes for AI helpers\n\nThis is the game project \"%s\".\n\n## User idea\n%s\n\nRead README.md, PLAN.md and TASKS.md. Edit levels.js and test after each change.\n" % (title, idea),
        }
        files = extra
        written = []
        for rel, content in files.items():
            path = target / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            written.append(rel)
        existing = sorted(p.name for p in target.iterdir())
        return {"name": target.name, "title": title, "folder": str(target), "kind": chosen,
                "kind_label": KINDS[chosen], "files": existing, "created": written, "idea": idea}

    files = _files_for(chosen, title, idea, slug)
    written = []
    for rel, content in files.items():
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        written.append(rel)
    for empty_dir in ("data", "assets", "docs"):
        marker = target / empty_dir / ".keep"
        if (target / empty_dir).exists() and not any((target / empty_dir).iterdir()):
            marker.write_text("", encoding="utf-8")
    if chosen == "automation":
        for extra_dir in ("input", "output"):
            (target / extra_dir).mkdir(exist_ok=True)
            (target / extra_dir / "README.md").write_text("# %s\nPut files here for the tasks.\n" % extra_dir.title(), encoding="utf-8")
    return {"name": target.name, "title": title, "folder": str(target), "kind": chosen,
            "kind_label": KINDS[chosen], "files": sorted(written), "idea": idea}


def format_project(info):
    run_hints = {
        "ai": "python app.py \"your question\"",
        "python": "python main.py",
        "web": "open index.html in a browser",
        "node": "node index.js",
        "automation": "python run_task.py",
        "docs": "open OUTLINE.md and write in DRAFT.md",
        "game": "open index.html in a browser",
    }
    kind = info.get("kind", "python")
    lines = [
        "Created your %s '%s' in %s." % (info.get("kind_label", "Project"), info.get("title", ""), info.get("folder", "")),
        "Files: %s" % ", ".join(info.get("files") or []),
        "Run it: %s" % run_hints.get(kind, "open the folder"),
        "The folder has README.md, PLAN.md, TASKS.md and AGENTS.md so Clicker or any AI helper can continue the work. Ask Clicker to add a feature, test the project, or fix a problem next.",
    ]
    if kind == "ai":
        lines.append("The AI starter talks to Ollama on your PC. It keeps keys in .env.example only; no secret is written into the project.")
    return "\n".join(lines)
