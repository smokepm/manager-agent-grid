#!/usr/bin/env python3
"""spawn --web: agent-grid as a page in the browser, for people who'd rather not use a terminal.

It drives the same tmux panes as the terminal version, so both can be used at once:
  - starting agents runs `spawn --detached`
  - status comes from the pane options agent-hook sets, plus `claude agents --json`
  - conversations are read from Claude's own transcripts
  - questions (permissions, choices, folder trust) are read off the pane and shown as buttons

Standard library only. It listens on 127.0.0.1, and every request needs the key that's in the
address spawn opens (kept in a cookie after that): the page can start agents, so other
websites and other people on the computer must not be able to use it.

Usage: server.py [--port N] [--no-open]
       server.py --icon [DIR]     put a Windows shortcut on the desktop (or in DIR)
"""
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SPAWN = str(ROOT / "bin" / "spawn")
CODE = hashlib.md5(str(HERE).encode() + Path(__file__).read_bytes()).hexdigest()[:12]      # which version is running
HOOK = str(ROOT / "bin" / "agent-hook")
HOME = Path.home()
CONF_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "agent-grid"
STATE = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "agent-grid"
WEB = STATE / "web"
PROJECTS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude") / "projects"
ON_WSL = bool(os.environ.get("WSL_DISTRO_NAME"))
os.environ["PATH"] = f"{HOME}/.local/bin:" + os.environ.get("PATH", "")

# Folders the picker never lists (the same ones spawn's own picker skips)
SKIP = {"__pycache__", "node_modules", "venv", "archive"}


class Problem(Exception):
    """Something to tell the person, in words they can act on."""


def run(cmd, timeout=15, data=None, cwd=None):
    try:
        return subprocess.run(cmd, input=data, capture_output=True, text=True, errors="replace",
                              timeout=timeout, cwd=cwd, stdin=None if data is not None else subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "timed out")
    except OSError as e:
        return subprocess.CompletedProcess(cmd, 127, "", str(e))


def tmux(*args, data=None):
    return run(["tmux", *args], data=data)


def config():
    """The settings the page needs, read the way spawn reads them (the file is shell)."""
    names = ["WIN_HOME", "WEB_PORT", "WEB_IDLE_MINUTES", "REVIEW_DEFAULT", "CONTEXT_WARN_K"]
    script = '[ -f "$1" ] && . "$1" >/dev/null 2>&1; ' + "; ".join(f'printf "%s\\0" "${n}"' for n in names)
    out = run(["bash", "-c", script, "bash", str(CONF_DIR / "config")]).stdout.split("\0")
    return dict(zip(names, out))


CFG = config()
WIN_HOME = CFG["WIN_HOME"].rstrip("/") if CFG["WIN_HOME"] and os.path.isdir(CFG["WIN_HOME"]) else ""


def number(text, default):
    try:
        return int(text)
    except (TypeError, ValueError):
        return default


# ---- Paths ---------------------------------------------------------------
def real(path):
    return os.path.realpath(path)


def pretty(path):
    """A path the way the person knows it: C:\\... on WSL, ~/... on Linux."""
    m = re.match(r"^/mnt/([a-z])(/.*)?$", path)
    if ON_WSL and m:
        return m.group(1).upper() + ":" + (m.group(2) or "/").replace("/", "\\")
    home = str(HOME)
    return "~" + path[len(home):] if path == home or path.startswith(home + "/") else path


def from_typed(text):
    """A folder someone typed or pasted: Windows paths, ~, and quotes all work."""
    text = text.strip().strip('"').strip("'")
    m = re.match(r"^([A-Za-z]):[\\/]*(.*)$", text)
    if m:
        text = f"/mnt/{m.group(1).lower()}/" + m.group(2).replace("\\", "/")
    m = re.match(r"^\\\\wsl(?:\.localhost|\$)\\[^\\]+\\(.*)$", text)
    if m:
        text = "/" + m.group(1).replace("\\", "/")
    return os.path.normpath(os.path.expanduser(text))


def folder_key(path):
    return hashlib.md5(path.encode()).hexdigest()[:12]


def places():
    out = []
    if WIN_HOME:
        base = Path(WIN_HOME)
        out.append(("Documents", base / "Documents"))
        try:
            out += [(p.name, p) for p in sorted(base.glob("OneDrive*")) if p.is_dir()]
        except OSError:
            pass
        out.append(("Desktop", base / "Desktop"))
    out.append(("Linux home" if ON_WSL else "Home", HOME))
    return [{"name": n, "path": str(p)} for n, p in out if p.is_dir()]


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def save_private(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + f".{os.getpid()}.{threading.get_ident()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def recents():
    """Folders used lately: started from the page, then the ones in the hook's log."""
    seen, out = set(), []
    names = list(load_json(WEB / "recent.json", []))
    try:
        lines = (STATE / "agent-hook.log").read_text(errors="replace").splitlines()
        for line in reversed(lines):
            part = line.split("  ")
            if len(part) > 2:
                names.append(part[1])
    except OSError:
        pass
    for p in names:
        p = os.path.expanduser(p)
        if p not in seen and os.path.isdir(p):
            seen.add(p)
            out.append(p)
        if len(out) >= 14:
            break
    return out


def remember(paths):
    old = [p for p in load_json(WEB / "recent.json", []) if p not in paths]
    save_private(WEB / "recent.json", json.dumps((list(paths) + old)[:40]))


def folder_row(path, open_dirs):
    ag = os.path.join(path, ".agent-grid")
    todo = sum(1 for t in read_queue(path)["tasks"] if not t["done"])
    return {"path": path, "name": os.path.basename(path) or path, "where": pretty(os.path.dirname(path)),
            "full": pretty(path), "open": open_dirs.get(real(path)), "todo": todo,
            "checks": os.path.isfile(os.path.join(ag, "checks.toml"))}


def subfolders(path):
    try:
        with os.scandir(path) as it:
            return sorted((e.path for e in it if not e.name.startswith((".", "$")) and e.name.lower() not in SKIP
                           and e.is_dir()), key=lambda p: os.path.basename(p).lower())
    except OSError as e:
        raise Problem(f"Can't open {pretty(path)}: {e.strerror}.")


def browse(path, search):
    open_dirs = {real(a["dir"]): a["id"] for a in GRID.snapshot()["agents"]}
    if not path:
        path = load_json(WEB / "prefs.json", {}).get("base") or (places()[0]["path"])
        if not os.path.isdir(path):
            path = str(HOME)
    else:
        path = from_typed(path)
        if not os.path.isdir(path):
            raise Problem(f"There's no folder at {pretty(path)}.")
        prefs = load_json(WEB / "prefs.json", {})
        if prefs.get("base") != path and not search:
            save_private(WEB / "prefs.json", json.dumps({**prefs, "base": path}))
    if search:
        # Breadth first, so near matches come first; it stops after a moment on big drives
        found, level, stop = [], [path], time.monotonic() + 1.5
        words = search.lower().split()
        for _ in range(4):
            deeper = []
            for d in level:
                if time.monotonic() > stop or len(found) >= 60:
                    break
                try:
                    kids = subfolders(d)
                except Problem:
                    continue
                deeper += kids
                found += [k for k in kids if all(w in os.path.basename(k).lower() for w in words)]
            level = deeper
        kids = found[:60]
    else:
        kids = subfolders(path)
    crumbs, p = [], path
    stops = {pl["path"]: pl["name"] for pl in places()}
    while True:
        crumbs.append({"name": stops.get(p) or os.path.basename(p) or "/", "path": p})
        if p in stops or p == "/":
            break
        p = os.path.dirname(p)
    return {"path": path, "full": pretty(path), "crumbs": crumbs[::-1], "here": folder_row(path, open_dirs),
            "folders": [folder_row(k, open_dirs) for k in kids], "places": places(),
            "recent": [] if search else [folder_row(r, open_dirs) for r in recents()]}


# ---- The queue -----------------------------------------------------------
TASK = re.compile(r"^[-*] \[([ xX])\] (.*)$")


def queue_file(path):
    return Path(path) / ".agent-grid" / "queue.md"


def queue_undo(path):
    """Remember a folder's queue before adding to it. Call the result once the tasks are in,
    and what that gives back puts the queue as it was, unless it has changed since."""
    f = queue_file(path)
    look = lambda: f.read_bytes() if f.is_file() else None
    had_folder, before = f.parent.is_dir(), look()

    def added():
        after = look()

        def undo():
            if look() != after:
                return
            if before is not None:
                f.write_bytes(before)
            else:
                f.unlink(missing_ok=True)
                if not had_folder and not any(f.parent.iterdir()):
                    f.parent.rmdir()
        return undo
    return added


def queue_blocks(path):
    """[[is_task, [lines]], ...] so the file can be rewritten without touching the rest."""
    try:
        lines = queue_file(path).read_text(errors="replace").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        if TASK.match(line):
            out.append([True, [line]])
        elif out and out[-1][0] and re.match(r"^(  |\t)", line):
            out[-1][1].append(line)
        else:
            out.append([False, [line]])
    return out


def read_queue(path):
    key = folder_key(real(path))
    try:
        cur = (STATE / f"queue-{key}.current").read_text().strip()
    except OSError:
        cur = ""
    tasks = []
    for is_task, lines in queue_blocks(path):
        if not is_task:
            continue
        m = TASK.match(lines[0])
        first = m.group(2).rstrip()
        done = m.group(1) != " "
        now = not done and bool(cur) and first == cur and not any(t["now"] for t in tasks)
        tasks.append({"done": done, "now": now, "text": "\n".join([first] + [x.strip() for x in lines[1:]])})
    return {"tasks": tasks, "paused": (STATE / f"queue-{key}.paused").exists(),
            "waiting": (STATE / f"queue-{key}.waiting").exists()}


def queue_text(text):
    """A task as the queue file wants it: later lines indented under the first."""
    lines = [x.strip() for x in text.strip().splitlines() if x.strip()]
    if not lines:
        raise Problem("Type the task first.")
    return "\n  ".join(lines)


def queue_do(path, action, text="", index=-1):
    if action == "remove":
        blocks, n = queue_blocks(path), -1
        for i, (is_task, _) in enumerate(blocks):
            n += is_task
            if is_task and n == index:
                task = read_queue(path)["tasks"][n]
                if task["text"] != text:
                    raise Problem("The list just changed. Try again.")
                if task["now"]:
                    raise Problem("That task is in progress.")
                del blocks[i]
                f = queue_file(path)
                tmp = f.with_name("queue.md.web-tmp")
                tmp.write_text("\n".join(x for b in blocks for x in b[1]) + "\n")
                os.replace(tmp, f)
                return "Removed."
        raise Problem("That task isn't in the list any more.")
    if action not in ("add", "pause", "resume", "next"):
        raise Problem("Unknown action.")
    if action == "add":
        text = queue_text(text)
    r = run([HOOK, "--queue", action, path, text], timeout=60)
    said = (r.stdout.strip() or r.stderr.strip()).splitlines()
    if r.returncode:
        raise Problem(re.sub(r"\s*Open one with:.*|\s*Add a task:.*", "", said[-1]) if said else "That didn't work.")
    return {"add": "Added.", "pause": "Paused after the current task.", "resume": "Resumed.", "next": "On to the next task."}[action]


# ---- What's on the pane --------------------------------------------------
RULE = re.compile(r"^\s*[─━═▔]{20,}\s*$")
DASHES = re.compile(r"^\s*[╌┄┈╍]{20,}\s*$")
FOOTER = re.compile(r"\b(esc|enter)\b[^·]*\bto (cancel|select|confirm|submit|exit|go back)\b|\bto navigate\b|\bto toggle\b", re.I)
CURSOR = re.compile(r"^(\s*)❯(\s+)(\S.*)$")
OPTION = re.compile(r"^(\s*(?:❯\s*)?)(\d{1,2})\.\s+(?:\[(.)\]\s+)?(\S.*)$")


def column(line):
    """Where a line's text starts, not counting the ❯ marker."""
    return len(line) - len(line.replace("❯", " ", 1).lstrip())


def capture(pane, color=False):
    r = tmux("capture-pane", "-p", *(["-e"] if color else []), "-t", pane)
    return r.stdout if r.returncode == 0 else ""


def read_menu(text):
    """The question Claude is showing (a permission, a choice, folder trust), or None.

    A question is a list with ❯ on one line and a "... to cancel" footer under it, with no
    ruled line between them (that would be the box you type messages in).
    """
    lines = [x.rstrip() for x in text.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    foot = next((i for i in range(len(lines) - 1, max(-1, len(lines) - 7), -1) if FOOTER.search(lines[i])), None)
    if foot is None:
        return None
    cur = next((i for i in range(foot - 1, -1, -1) if CURSOR.match(lines[i]) or RULE.match(lines[i])), None)
    if cur is None or RULE.match(lines[cur]):
        return None
    top = next((i for i in range(cur - 1, -1, -1) if RULE.match(lines[i])), -1)
    options, first, cursor = [], None, -1
    for i in range(top + 1, foot):
        m = OPTION.match(lines[i])
        if m and int(m.group(2)) == 1:
            options, first, cursor = [], i, -1      # a list earlier in the text wasn't the options
        if m and first is not None and int(m.group(2)) == len(options) + 1:
            options.append({"label": m.group(4).strip(), "note": "", "check": None if m.group(3) is None else m.group(3) != " ",
                            "col": len(m.group(1)) + len(m.group(2)) + 2, "act": False})
        elif options and lines[i].strip():
            col, body = column(lines[i]), lines[i].replace("❯", " ", 1).strip()
            multi = options[0]["check"] is not None
            if multi and col <= options[0]["col"]:
                options.append({"label": body, "note": "", "check": None, "col": col, "act": True})   # Next / Submit
            else:
                last = options[-1]
                last["note"] = (last["note"] + " " + body).strip()
                continue
        else:
            continue
        if CURSOR.match(lines[i]):
            cursor = len(options) - 1
    if cursor < 0:
        # No numbers (folder trust, some settings): the lines level with the marked one
        col, a, b = column(lines[cur]), cur, cur
        same = lambda i: top < i < foot and lines[i].strip() and column(lines[i]) == col
        while same(a - 1):
            a -= 1
        while same(b + 1):
            b += 1
        options = [{"label": lines[i].replace("❯", " ", 1).strip(), "note": "", "check": None, "act": False} for i in range(a, b + 1)]
        first, cursor = a, cur - a
    if len(options) < 2:
        return None
    body, code = [], False
    for x in lines[top + 1:first]:
        if DASHES.match(x):
            code = not code
        elif x.strip():
            if body and body[-1]["code"] == code:
                body[-1]["text"] += "\n" + x.rstrip()
            else:
                body.append({"code": code, "text": x.rstrip()})
    for b in body:
        rows = b["text"].split("\n")
        pad = min(len(r) - len(r.lstrip()) for r in rows)
        b["text"] = "\n".join(r[pad:] for r in rows)
    # Several questions at once come with a line of tabs, ticked as they're answered
    tabs = []
    if body and not body[0]["code"] and re.match(r"Ask(\s{2,}| · )", body[0]["text"]):
        head, _, rest = body[0]["text"].partition("\n")
        names = [x.strip() for x in re.split(r"\s{2,}| · ", head)[1:] if x.strip()]
        tabs = [{"name": n.rstrip("✔✓ ").strip(), "done": n.endswith(("✔", "✓"))} for n in names if not n.startswith("Submit")]
        body[0]["text"] = rest
    for o in options:
        o.pop("col", None)
        o["type"] = o["label"].lower().startswith("type something")
    mark = hashlib.md5(json.dumps([body, [(o["label"], o["act"]) for o in options]]).encode()).hexdigest()[:10]
    return {"id": mark, "body": body, "options": options, "cursor": cursor, "tabs": tabs if len(tabs) > 1 else [], "multi": any(o["check"] is not None for o in options)}


def composer(text):
    """What's sitting in Claude's message box, unsent. None when there's no box on screen."""
    lines = [x.rstrip() for x in text.split("\n")]
    rules = [i for i, x in enumerate(lines) if RULE.match(x)]
    if len(rules) < 2:
        return None
    box = lines[rules[-2] + 1:rules[-1]]
    if not box or not box[0].lstrip().startswith("❯"):
        return None
    return " ".join(x.replace("❯", " ", 1).strip() for x in box).strip()


# ---- Conversations -------------------------------------------------------
TAGS = re.compile(r"<(system-reminder|local-command-caveat|local-command-stdout|local-command-stderr|command-message|task-notification|"
                  r"ide_opened_file|ide_selection|command-contents)>.*?</\1>", re.S)
PASTED = re.compile(r"</?pasted_content\b[^>]*>\n?")
QUEUED = re.compile(r"^Task (\d+) of (\d+) from this folder's queue \(.*?\):\n\n(.*?)\n\nWhen this task is finished, .*", re.S)
HANDOFF = re.compile(r"^[\s*_>#`-]*handoff:.*$", re.I | re.M)


def step_words(name, d):
    """A tool call in plain words, and the detail behind it."""
    d = d if isinstance(d, dict) else {}
    s = lambda k: str(d.get(k) or "")
    f = os.path.basename(s("file_path") or s("notebook_path") or s("path"))
    if name == "Bash":
        return s("description") or "Ran a command", s("command")
    if name == "Read":
        return f"Read {f}", s("file_path")
    if name in ("Write",):
        return f"Wrote {f}", s("file_path")
    if name in ("Edit", "MultiEdit", "NotebookEdit"):
        return f"Edited {f}", s("file_path") or s("notebook_path")
    if name in ("Grep", "Glob"):
        return f"Searched for {s('pattern')[:80]}", s("path")
    if name == "WebFetch":
        return "Read a web page", s("url")
    if name == "WebSearch":
        return f"Searched the web for {s('query')[:80]}", ""
    if name in ("Agent", "Task"):
        return f"Asked a helper: {s('description')}", ""
    if name in ("TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"):
        return "Updated its to-do list", ""
    if name == "Skill":
        return f"Used the {s('skill')} skill", s("args")
    if name == "AskUserQuestion":
        return "Asked you a question", ""
    if name == "ExitPlanMode":
        return "Wrote a plan", ""
    if name.startswith("mcp__"):
        part = name.split("__")
        return f"Used {part[1].replace('claude_ai_', '').replace('_', ' ')}: {part[-1].replace('_', ' ')}", ""
    return f"Used {name}", ""


class Transcript:
    """One conversation file, read a piece at a time as it grows."""
    TAIL = 8_000_000      # a long conversation opens on its latest part

    def __init__(self, path):
        self.path, self.off, self.items, self.calls, self.cut, self.n = path, 0, [], {}, False, 0

    def add(self, **item):
        self.n += 1
        item["n"] = self.n
        self.items.append(item)
        if len(self.items) > 600:
            del self.items[:200]
            self.cut = True
        return item

    def refresh(self):
        try:
            size = os.path.getsize(self.path)
            if size < self.off:
                self.__init__(self.path)
            if size == self.off:
                return self
            with open(self.path, "rb") as f:
                if self.off == 0 and size > self.TAIL:
                    f.seek(size - self.TAIL)
                    f.readline()
                    self.off, self.cut = f.tell(), True
                f.seek(self.off)
                data = f.read(size - self.off)
        except OSError:
            return self
        end = data.rfind(b"\n") + 1
        self.off += end
        for line in data[:end].splitlines():
            if b'"user"' in line or b'"assistant"' in line:
                try:
                    self.take(json.loads(line))
                except (ValueError, AttributeError, TypeError, KeyError):
                    continue
        return self

    def take(self, r):
        kind, msg = r.get("type"), r.get("message") or {}
        if kind not in ("user", "assistant") or r.get("isSidechain"):
            return
        at, content = r.get("timestamp") or "", msg.get("content")
        blocks = content if isinstance(content, list) else [{"type": "text", "text": content or ""}]
        if kind == "assistant":
            for b in blocks:
                if b.get("type") == "text" and b.get("text", "").strip():
                    text = b["text"].strip()
                    over = bool(HANDOFF.search(text))
                    self.add(k="claude", t=HANDOFF.sub("", text).strip(), at=at, over=over)
                elif b.get("type") == "tool_use":
                    words, detail = step_words(b.get("name", ""), b.get("input"))
                    self.calls[b.get("id")] = self.add(k="step", t=words, d=detail[:1500], at=at, name=b.get("name", ""), ok=None)
            return
        texts, pictures = [], 0
        for b in blocks:
            if b.get("type") == "tool_result":
                self.result(b, r.get("toolUseResult"))
            elif b.get("type") == "text":
                texts.append(b.get("text") or "")
            elif b.get("type") == "image":
                pictures += 1
        text = TAGS.sub("", "\n".join(texts)).strip()
        pasted = bool(PASTED.search(text))      # Claude's own label; the page says so in words
        text = PASTED.sub("", text).strip()
        if r.get("isCompactSummary"):
            self.add(k="note", t="Claude summarized the earlier part of this conversation to keep going.", at=at)
        elif r.get("isMeta"):
            if text.startswith("Stop hook feedback"):
                self.add(k="manager", t=re.sub(r"^Stop hook feedback:\s*(\[.*?\]:\s*)?", "", text), at=at)
        elif text.startswith("[Request interrupted"):
            self.add(k="note", t="You stopped Claude here.", at=at)
        elif "<command-name>" in text:
            m = re.search(r"<command-name>/?(.*?)</command-name>(?:.*?<command-args>(.*?)</command-args>)?", text, re.S)
            word = m.group(1) if m else ""
            if word and word != "clear":
                said = {"handoff": "You handed this to the manager.", "compact": "You asked Claude to summarize the conversation."}
                self.add(k="note", t=said.get(word, f"You used /{word} {(m.group(2) or '').strip()}".strip()), at=at)
        elif text or pictures:
            m = QUEUED.match(text)
            label = ""
            if m:
                label, text = f"Task {m.group(1)} of {m.group(2)}", m.group(3)
            self.add(k="you", t=text or "(a picture)", at=at, label=label, pasted=pasted)

    def result(self, b, extra):
        step = self.calls.pop(b.get("tool_use_id"), None)
        if not step:
            return
        step["ok"] = not b.get("is_error")
        if step["name"] == "AskUserQuestion" and isinstance(extra, dict) and isinstance(extra.get("answers"), dict):
            step.update(k="answer", qa=[[str(q), str(a)] for q, a in extra["answers"].items()])
        elif b.get("is_error"):
            c = b.get("content")
            text = c if isinstance(c, str) else " ".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
            if text.startswith("The user doesn't want to"):
                step["no"] = True
            else:
                step["err"] = re.sub(r"</?tool_use_error>", "", text).strip()[:600]


def transcript_path(sid, folder):
    if sid:
        hits = list(PROJECTS.glob(f"*/{sid}.jsonl"))
        return str(hits[0]) if hits else ""
    return ""


# ---- The agents ----------------------------------------------------------
FIELDS = ["pane_id", "@agent", "@status", "@status_at", "@label", "pane_current_path", "@review", "@autopush", "@ctx",
          "@usage", "@checked", "pane_pid", "pane_current_command", "session_name", "window_index"]
SEP = "|~|"
SHELLS = {"bash", "zsh", "sh", "fish", "dash"}
WORDS = {"waiting": "Needs your answer", "decision": "Needs your decision", "failed": "Checks failed",
         "flagged": "The manager found a problem", "setup-ready": "Checks ready for you", "working": "Working",
         "checking": "Running your checks", "reviewing": "The manager is testing", "queued": "Waiting for Excel",
         "setup": "Setting up checks", "done": "Replied, not checked", "idle": "Ready", "starting": "Starting", "closed": "Not running"}
# A finished turn only means Claude stopped, so say what checked it (the hook's @checked)
CHECKED = {"tested": "Passed the manager's test", "verify": "Passed your checks", "read": "The manager read it, nothing was run",
           "same": "Replied, nothing new to check"}
GROUP = {"waiting": "you", "decision": "you", "failed": "you", "flagged": "you", "setup-ready": "you", "working": "work",
         "setup": "work", "starting": "work", "checking": "test", "reviewing": "test", "queued": "test", "done": "done",
         "idle": "idle", "closed": "off"}
ORDER = ["you", "done", "test", "work", "idle", "off"]


def parent(pid):
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


class Grid:
    def __init__(self):
        self.lock = threading.RLock()
        self.sessions, self.sessions_at = {}, 0.0
        self.files, self.started, self.seen = {}, {}, {}
        self.cache, self.cache_at = None, 0.0
        self.unread = {}      # panes with a question read_menu can't make out: when it was first seen
        self.typing = {}      # one lock per pane, so two clicks can't type into it at once
        self.last_visit = time.monotonic()

    def panes(self):
        r = tmux("list-panes", "-a", "-f", "#{@agent}", "-F", SEP.join("#{%s}" % f for f in FIELDS))
        rows = [line.split(SEP) for line in r.stdout.splitlines()]
        return [dict(zip(FIELDS, row)) for row in rows if len(row) == len(FIELDS)]

    def pane(self, pid):
        if not re.fullmatch(r"%\d+", pid or ""):
            raise Problem("That agent isn't open any more.")
        for p in self.panes():
            if p["pane_id"] == pid:
                return p
        raise Problem("That agent isn't open any more.")

    def read_sessions(self, force=False):
        """Claude's own list of sessions, matched to panes: {pane shell's pid: session}."""
        if not force and time.monotonic() - self.sessions_at < 1.8:
            return self.sessions
        r = run(["claude", "agents", "--json"], timeout=8)
        try:
            rows = json.loads(r.stdout)
        except ValueError:
            rows = None
        if isinstance(rows, list):
            found = {}
            for s in rows:
                if not isinstance(s, dict) or s.get("kind") != "interactive":
                    continue
                pid, hops = number(s.get("pid"), 0), 0
                while pid > 1 and hops < 12:
                    found.setdefault(pid, s)
                    pid, hops = parent(pid), hops + 1
            self.sessions = found
        self.sessions_at = time.monotonic()
        return self.sessions

    def transcript(self, sid, folder):
        path = transcript_path(sid, folder)
        if not path:
            return None
        if path not in self.files:
            self.files[path] = Transcript(path)
        return self.files[path].refresh()

    def describe(self, p, sessions):
        pid, folder = p["pane_id"], p["pane_current_path"]
        s = sessions.get(number(p["pane_pid"], -1))
        live = (s or {}).get("status")
        told = p["@status"] or "idle"
        menu = None
        if live == "waiting" or not s:
            menu = read_menu(capture(pid))
        if menu:
            status = "waiting"
        elif not s and p["pane_current_command"] in SHELLS:
            # The shell comes first while Claude is starting, so give it a moment
            status = "starting" if time.monotonic() - self.started.get(pid, -99) < 25 else "closed"
        elif not s:
            status = "starting" if told == "idle" or time.monotonic() - self.started.get(pid, -99) < 25 else told
        elif live == "busy":
            status = told if told in ("checking", "reviewing", "queued", "setup") else "working"
        elif live == "waiting":
            status = "waiting"
        else:
            # Idle: "working" and "checking" are leftovers from a turn someone stopped
            status = "idle" if told in ("working", "checking", "reviewing", "queued") else told
        # Waiting, with no question we can read and no message box: Claude has worded or drawn
        # it in a new way. A moment's grace, because a screen can be caught half drawn
        if status == "waiting" and not menu and composer(capture(pid)) is None:
            unread = time.monotonic() - self.unread.setdefault(pid, time.monotonic()) > 2
        else:
            unread = False
            self.unread.pop(pid, None)
        t = self.transcript((s or {}).get("sessionId"), folder)
        items = t.items if t else []
        asked = next((i for i in reversed(items) if i["k"] == "you"), None)
        said = next((i for i in reversed(items) if i["k"] == "claude" and i["t"]), None)
        doing = items[-1] if items and items[-1]["k"] == "step" else None
        q = read_queue(folder)
        left = [x for x in q["tasks"] if not x["done"]]
        ctx = number(p["@ctx"], 0)
        name = p["@label"] or os.path.basename(folder) or folder
        words = CHECKED.get(p["@checked"], WORDS["done"]) if status == "done" else WORDS.get(status, status)
        return {"id": pid, "name": name, "dir": folder, "full": pretty(folder), "status": status, "words": words,
                "checked": status == "done" and p["@checked"] in ("tested", "verify"),
                "group": GROUP.get(status, "idle"), "at": p["@status_at"], "menu": menu, "unread": unread, "manager": p["@review"] == "1",
                "push": p["@autopush"] == "1", "tokens": p["@usage"], "ctx": ctx if ctx >= number(CFG["CONTEXT_WARN_K"], 200) else 0,
                "asked": asked["t"][:300] if asked else "", "said": said["t"][:600] if said else "", "since": asked["at"] if asked else "",
                "doing": doing["t"] if doing and status == "working" else "",
                "tasks": {"total": len(q["tasks"]), "done": len(q["tasks"]) - len(left), "paused": q["paused"]} if left else None}

    def snapshot(self, fresh=False):
        with self.lock:
            if not fresh and self.cache and time.monotonic() - self.cache_at < 0.7:
                return self.cache
            panes = self.panes()
            sessions = self.read_sessions(fresh) if panes else {}
            agents = [self.describe(p, sessions) for p in panes]
            agents.sort(key=lambda a: (ORDER.index(a["group"]), a["name"].lower()))
            self.cache = {"agents": agents}
            self.cache_at = time.monotonic()
            return self.cache

    def detail(self, pid, view):
        """Everything the open agent's page shows."""
        p = self.pane(pid)
        with self.lock:
            s = self.read_sessions().get(number(p["pane_pid"], -1)) or {}
            t = self.transcript(s.get("sessionId"), p["pane_current_path"])
            out = {"id": pid, "session": s.get("sessionId", ""), "items": list(t.items[-300:]) if t else [],
                   "cut": bool(t and (t.cut or len(t.items) > 300))}
        folder = p["pane_current_path"]
        out["queue"] = read_queue(folder)
        out["findings"], out["results"] = findings(folder)
        out["checks"] = os.path.isfile(os.path.join(folder, ".agent-grid", "checks.toml"))
        if view == "screen":
            out["screen"] = capture(pid, color=True).rstrip()
        return out

    # -- Doing things ------------------------------------------------------
    def claude_here(self, p):
        """Is Claude what would receive typing? If not, text would run as a shell command."""
        return p["pane_current_command"] not in SHELLS and (
            p["pane_current_command"] == "claude" or bool(self.read_sessions(True).get(number(p["pane_pid"], -1))))

    def send(self, pid, text, careful=False):
        """Type a message into Claude and send it. careful (spawn --send, where nobody is
        looking at the screen) also refuses when a question might be open that read_menu
        can't make out: Enter would answer it."""
        text = text.replace("\r\n", "\n").strip()
        if not text:
            raise Problem("Type a message first.")
        p = self.pane(pid)
        if not self.claude_here(p):
            raise Problem("Claude isn't running here. Start it again first.")
        if read_menu(capture(pid)):
            raise Problem("Claude is asking you something. Answer that first.")
        waiting = (self.read_sessions(True).get(number(p["pane_pid"], -1)) or {}).get("status") == "waiting"
        if waiting and (careful or composer(capture(pid)) is None):
            raise Problem("Claude is waiting for your answer. Open the screen view to answer it first.")
        if careful:
            if composer(capture(pid)) is None:
                raise Problem("Its message box isn't on the screen, so it may be starting or asking you something.")
        if text.startswith("!"):
            text = " " + text        # a leading ! would run the message as a command
        with self.typing.setdefault(pid, threading.Lock()):
            left = composer(capture(pid))
            before = left or ""
            tmux("load-buffer", "-b", "spawn-web", "-", data=text)
            tmux("paste-buffer", "-p", "-d", "-b", "spawn-web", "-t", pid)
            # Claude can miss an Enter that comes too soon, so check the box emptied
            for wait in (0.5, 0.8, 1.2, 1.5):
                time.sleep(wait)
                if read_menu(capture(pid)):      # a question that opened just now would take the Enter
                    raise Problem("Claude asked you something first. Answer that; the message is waiting in its box.")
                tmux("send-keys", "-t", pid, "Enter")
                for _ in range(8):
                    time.sleep(0.15)
                    box = composer(capture(pid))
                    if box is None or not still_there(box, text, before):
                        self.cache = None
                        return
        raise Problem("Claude didn't take the message. Open the screen view to see why.")

    def answer(self, pid, mark, index, text="", checks=None):
        self.pane(pid)

        def look():
            m = read_menu(capture(pid))
            if not m or m["id"] != mark:
                raise Problem("The question changed. Look again before answering.")
            return m

        def go(to):
            for _ in range(4):
                m = look()
                gap = to - m["cursor"]
                if gap == 0:
                    return
                for _ in range(abs(gap)):
                    tmux("send-keys", "-t", pid, "Down" if gap > 0 else "Up")
                    time.sleep(0.05)
                time.sleep(0.2)
            raise Problem("Couldn't select that answer. Open the screen view to answer there.")

        with self.typing.setdefault(pid, threading.Lock()):
            m = look()
            if not 0 <= index < len(m["options"]):
                raise Problem("That answer isn't there any more.")
            for i, want in enumerate(checks or []):
                if i < len(m["options"]) and m["options"][i]["check"] is not None and not m["options"][i]["type"] \
                        and m["options"][i]["check"] != bool(want):
                    go(i)
                    tmux("send-keys", "-t", pid, "Space")
                    time.sleep(0.2)
                    if look()["options"][i]["check"] != bool(want):
                        raise Problem("Couldn't tick that box. Open the screen view to answer there.")
            go(index)
            if m["options"][index]["type"]:
                text = " ".join(text.split())
                if not text:
                    raise Problem("Type your answer first.")
                tmux("send-keys", "-t", pid, "-l", "--", text)
                time.sleep(0.4)
            tmux("send-keys", "-t", pid, "Enter")
            time.sleep(0.35)
            self.cache = None

    KEYS = {"Enter", "Escape", "Up", "Down", "Left", "Right", "Tab", "BTab", "Space", "BSpace", "DC", "Home", "End", "PPage",
            "NPage", "C-c", "C-d", "C-o", "C-r", "C-u"}

    def key(self, pid, keys):
        self.pane(pid)
        for k in keys[:80]:
            if k.get("text"):
                tmux("send-keys", "-t", pid, "-l", "--", str(k["text"])[:4000])
            elif k.get("key") in self.KEYS:
                tmux("send-keys", "-t", pid, k["key"])
        self.cache = None

    def act(self, pid, what, idle=False):
        p = self.pane(pid)
        self.cache = None
        if what == "stop":
            if not self.claude_here(p):
                raise Problem("Claude isn't running here.")
            tmux("send-keys", "-t", pid, "Escape")
            return "Stopped. Tell Claude what to do instead."
        if what in ("handoff", "clear", "exit"):
            self.send(pid, "/" + what)
            return {"handoff": "Handed to the manager.", "clear": "New conversation.", "exit": "Setup finished."}[what]
        if what == "restart":
            if p["pane_current_command"] not in SHELLS:
                raise Problem("Something is still running here. Open the screen view to see it.")
            self.started[pid] = time.monotonic()
            tmux("send-keys", "-t", pid, "claude --continue || claude", "Enter")
            return "Starting Claude again."
        if what == "close":
            # Asked to close one that had stopped: don't cut it off if it has started again
            if idle and self.describe(p, self.read_sessions(True))["group"] in ("work", "test"):
                raise Problem("It has gone back to work, so it was left open.")
            tmux("kill-pane", "-t", pid)
            return "Closed. The conversation is saved."
        if what == "folder":
            open_folder(p["pane_current_path"])
            return ""
        raise Problem("Unknown action.")

    def start(self, folders, manager, resume, setup):
        if not folders:
            raise Problem("Pick at least one folder.")
        if len(folders) > 12:
            raise Problem("That's a lot at once. Start 12 or fewer.")
        busy = {real(a["dir"]): a["name"] for a in self.snapshot(True)["agents"]}
        jobs, seen = [], set()
        for f in folders:
            path = real(from_typed(str(f.get("path") or "")))
            if not os.path.isdir(path):
                raise Problem(f"There's no folder at {pretty(path)}.")
            if path in busy:
                raise Problem(f"{busy[path]} is already open. Send it a message instead.")
            if path in seen:
                continue
            seen.add(path)
            jobs.append((path, [t.strip() for t in f.get("tasks") or [] if str(t).strip()]))
        opened, notes = [], []
        for path, tasks in jobs:
            cmd = [SPAWN, "--detached", "-t", "--no-sessions", "--manager" if manager else "--no-manager"]
            undo = None
            if len(tasks) > 1:
                # Several tasks are a queue: spawn starts the first and works through the rest
                undo = queue_undo(path)
                for t in tasks:
                    queue_do(path, "add", t)
                undo = undo()
                if resume or setup:
                    notes.append("The tasks are in the list. Press Resume there when Claude is ready.")
                line = "claude"
            elif tasks:
                f = WEB / "prompts" / f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(4)}.md"
                # A leading - would be read as an option
                save_private(f, ("\n" if tasks[0].startswith("-") else "") + tasks[0] + "\n")
                say = f'"$(cat {shlex.quote(str(f))})"'
                line = f"claude --continue {say} || claude {say}" if resume else f"claude {say}"
            else:
                line = "claude"
            if resume and len(tasks) != 1:
                line = "claude --continue || claude"
            if setup and not os.path.isfile(os.path.join(path, ".agent-grid", "checks.toml")):
                line = f"spawn --setup .; {line}"
            r = run([*cmd, "-c", line, path], timeout=60)
            got = re.findall(r"^pane\t(%\d+)\t", r.stdout, re.M)
            if not got:
                if undo:
                    undo()      # or pressing Start again would add the same tasks twice
                why = (r.stderr.strip() or r.stdout.strip()).splitlines()
                raise Problem(f"Couldn't start {os.path.basename(path)}: {why[-1] if why else 'spawn gave no reason'}")
            for g in got:
                self.started[g] = time.monotonic()
            opened += got
        remember([p for p, _ in jobs])
        self.cache = None
        return {"opened": opened, "note": " ".join(dict.fromkeys(notes))}


def send_many(ids, text):
    """spawn --send: the same message to several agents, skipping any that can't safely take it."""
    skipped = 0
    names = {p["pane_id"]: p["@label"] or os.path.basename(p["pane_current_path"]) for p in GRID.panes()}
    for pid in ids:
        name = names.get(pid, pid)
        try:
            GRID.send(pid, text, careful=True)
            print(f"  sent     {name}", flush=True)
        except Problem as e:
            skipped += 1
            print(f"  skipped  {name}: {e}", flush=True)
    print(f"Sent to {len(ids) - skipped} of {len(ids)} agent(s).")
    return 1 if skipped else 0


def still_there(box, text, before):
    """Is the message still in the box, unsent? (Long ones show as "[Pasted text ...]".)"""
    head = " ".join(text.split())[:24]
    flat = " ".join(box.split())
    return bool(head) and (head in flat or "[Pasted text" in flat) and flat != " ".join(before.split())


def findings(folder):
    """The manager's open findings, and its latest results, for a folder."""
    folder = real(folder)
    try:
        text = (STATE / f"rounds-{folder_key(folder)}.md").read_text(errors="replace").strip()
    except OSError:
        text = ""
    home, out = str(HOME), []
    mine = "~" + folder[len(home):] if folder.startswith(home) else folder
    try:
        for line in (STATE / "agent-hook.log").read_text(errors="replace").splitlines():
            part = line.split("  ", 2)
            if len(part) == 3 and part[1] == mine and part[2].startswith(("manager: ", "verify: ")) and "starting point set" not in part[2]:
                say = re.sub(r" See /\S*|\s*See ~\S*", "", part[2].split(": ", 1)[1])
                out.append({"at": part[0], "t": say[:1].upper() + say[1:]})
    except OSError:
        pass
    return text[:40000], out[-6:][::-1]


def open_folder(path):
    if ON_WSL:
        win = run(["wslpath", "-w", path]).stdout.strip()
        exe = "/mnt/c/Windows/explorer.exe"
        if win and os.path.exists(exe):
            subprocess.Popen([exe, win], cwd="/mnt/c", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    elif shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    raise Problem(f"Couldn't open it from here. The folder is {pretty(path)}.")


GRID = Grid()


# ---- The web server ------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "spawn"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    key = ""
    port = 0

    def log_message(self, *a):
        pass

    def reply(self, code, body, kind="application/json; charset=utf-8", extra=()):
        data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def known_host(self):
        # Another site could point its own name at 127.0.0.1; only our own names count
        return self.headers.get("Host", "") in (f"localhost:{self.port}", f"127.0.0.1:{self.port}")

    def signed_in(self):
        try:
            c = SimpleCookie(self.headers.get("Cookie", "")).get(f"spawn-{self.port}")
        except Exception:
            c = None
        given = c.value if c else self.headers.get("X-Spawn-Key", "")
        return hmac.compare_digest(given.encode(), self.key.encode())

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if not self.known_host():
            return self.reply(403, "Not here.", "text/plain")
        if url.path == "/" and "key" in q:
            if hmac.compare_digest(q["key"].encode(), self.key.encode()):
                cookie = f"spawn-{self.port}={self.key}; Path=/; HttpOnly; SameSite=Strict"
                return self.reply(303, "", "text/plain", [("Location", "/"), ("Set-Cookie", cookie)])
        if not self.signed_in():
            page = (HERE / "locked.html").read_bytes()
            return self.reply(401, page, "text/html; charset=utf-8")
        if url.path.startswith("/api/"):
            return self.api(url.path[5:], q)
        name = "index.html" if url.path == "/" else url.path.lstrip("/")
        f = HERE / name
        if "/" in name or name.startswith(".") or f.suffix not in (".html", ".css", ".js", ".svg", ".ico") or not f.is_file():
            return self.reply(404, "Not found.", "text/plain")
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if f.suffix == ".js":
            kind = "text/javascript"
        return self.reply(200, f.read_bytes(), kind + ("; charset=utf-8" if f.suffix != ".ico" else ""))

    def do_POST(self):
        size = number(self.headers.get("Content-Length"), 0)
        if size > 2_000_000:
            self.close_connection = True
            return self.reply(413, {"error": "That's too long."})
        raw = self.rfile.read(size)
        origin = self.headers.get("Origin", "")
        ours = origin in (f"http://localhost:{self.port}", f"http://127.0.0.1:{self.port}")
        if not self.known_host() or not ours or self.headers.get("X-Spawn") != "1" or not self.signed_in():
            return self.reply(403, {"error": "This page isn't connected any more. Open spawn again."})
        try:
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self.reply(400, {"error": "Bad request."})
        return self.api("do/" + urlparse(self.path).path.removeprefix("/api/"), body)

    def api(self, name, q):
        GRID.last_visit = time.monotonic()
        try:
            self.reply(200, self.route(name, q))
        except Problem as e:
            self.reply(409, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:      # never leave the page waiting
            print(f"spawn --web: {name}: {type(e).__name__}: {e}", file=sys.stderr)
            self.reply(500, {"error": "Something went wrong in spawn. Try again."})

    def route(self, name, q):
        if name == "ping":
            return {"spawn": True}
        if name == "state":
            out = dict(GRID.snapshot())
            if q.get("open"):
                try:
                    d = GRID.detail(q["open"], q.get("view"))
                    v = hashlib.md5(json.dumps(d).encode()).hexdigest()[:12]
                    out["open"] = {"id": q["open"], "v": v, "same": True} if v == q.get("v") else {**d, "v": v}
                except Problem:
                    out["open"] = {"id": q["open"], "gone": True}
            return out
        if name == "folders":
            return browse(q.get("path", ""), q.get("search", "").strip())
        if name == "about":
            return {"version": (ROOT / "VERSION").read_text().strip(), "manager": CFG["REVIEW_DEFAULT"] == "1", "wsl": ON_WSL}
        if name == "doctor":
            r = run([SPAWN, "--doctor"], timeout=60)
            return {"text": r.stdout + r.stderr}
        pid = str(q.get("id") or "")
        if name == "do/start":
            return GRID.start(q.get("folders") or [], bool(q.get("manager")), bool(q.get("resume")), bool(q.get("setup")))
        if name == "do/send":
            GRID.send(pid, str(q.get("text") or ""))
            return {}
        if name == "do/answer":
            GRID.answer(pid, str(q.get("question") or ""), number(q.get("index"), -1), str(q.get("text") or ""), q.get("checks"))
            return {}
        if name == "do/key":
            GRID.key(pid, q.get("keys") or [])
            return {}
        if name == "do/act":
            return {"said": GRID.act(pid, str(q.get("what") or ""), q.get("idle") is True)}
        if name == "do/queue":
            p = GRID.pane(pid)
            said = queue_do(p["pane_current_path"], str(q.get("action") or ""), str(q.get("text") or ""), number(q.get("index"), -1))
            GRID.cache = None
            return {"said": said}
        if name == "do/quit":
            threading.Thread(target=lambda: (time.sleep(0.3), os.kill(os.getpid(), signal.SIGTERM)), daemon=True).start()
            return {}
        raise Problem("Unknown request.")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


def open_browser(url, wait=False):
    if ON_WSL:
        exe = "/mnt/c/Windows/System32/rundll32.exe"
        if os.path.exists(exe):
            p = subprocess.Popen([exe, "url.dll,FileProtocolHandler", url], cwd="/mnt/c", stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            if wait:
                try:
                    p.wait(15)
                except subprocess.TimeoutExpired:
                    pass
            return True
    opener = shutil.which("xdg-open")
    if opener:
        subprocess.Popen([opener, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    return False


def already_running():
    """The address of a page that's already up, so a second click just opens it."""
    import urllib.request
    info = load_json(WEB / "server.json", {})
    if not info.get("port") or not info.get("key"):
        return None
    req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ping",
                                 headers={"X-Spawn-Key": info["key"], "Host": f"127.0.0.1:{info['port']}"})
    try:
        with urllib.request.urlopen(req, timeout=2) as r:
            up = json.load(r).get("spawn")
    except (OSError, ValueError):
        up = False
    if not up:
        return None
    # The page's files are read fresh, but the program behind them is the one that was started.
    # After an update the two don't match, so the old one is stopped and this one takes over.
    if info.get("code") != CODE and stop_page(info.get("pid")):
        print("spawn was updated, so its page was restarted. Your agents kept going.")
        return None
    return f"http://localhost:{info['port']}/?key={quote(info['key'])}"


def stop_page(pid):
    """End another copy of this program. True once it's gone."""
    here = Path(f"/proc/{number(pid, 0)}")
    try:
        if b"server.py" not in (here / "cmdline").read_bytes() or here.stat().st_uid != os.getuid():
            return False
        os.kill(int(pid), signal.SIGTERM)
    except (OSError, ValueError):
        return False
    for _ in range(60):
        if not here.exists():
            return True
        time.sleep(0.1)
    return False


def make_icon(where):
    """A Windows shortcut that opens the page with no terminal window."""
    if not ON_WSL:
        raise Problem("--web-icon makes a Windows shortcut, so it only works on WSL.")
    ps = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
    if not WIN_HOME or not os.path.exists(ps):
        raise Problem("Couldn't find your Windows home folder. Run install.sh again to set WIN_HOME.")
    local = Path(WIN_HOME) / "AppData/Local/spawn"
    local.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / "spawn.ico", local / "spawn.ico")
    ico = run(["wslpath", "-w", str(local / "spawn.ico")]).stdout.strip()
    dest = run(["wslpath", "-w", os.path.abspath(where)]).stdout.strip() if where else ""
    q = lambda s: "'" + s.replace("'", "''") + "'"
    linux = str(HOME / ".local/bin/spawn")
    if not (os.path.exists(linux) and real(linux) == real(SPAWN)):
        linux = SPAWN
    # wslg.exe starts a Linux program with no console window; older WSL only has wsl.exe
    script = f"""
      $dir = {q(dest)}; if (-not $dir) {{ $dir = [Environment]::GetFolderPath('Desktop') }}
      $exe = Join-Path $env:ProgramFiles 'WSL\\wslg.exe'; $style = 1
      if (-not (Test-Path $exe)) {{ $exe = Join-Path $env:SystemRoot 'System32\\wsl.exe'; $style = 7 }}
      $path = Join-Path $dir 'spawn.lnk'
      $s = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
      $s.TargetPath = $exe
      $s.Arguments = {q(f'-d {os.environ["WSL_DISTRO_NAME"]} --cd ~ -- "{linux}" --web')}
      $s.IconLocation = {q(ico)}; $s.WindowStyle = $style
      $s.Description = 'Open spawn: run Claude in your folders'
      $s.Save(); Write-Output $path
    """
    r = run([ps, "-NoProfile", "-NonInteractive", "-Command", script], timeout=60, cwd="/mnt/c")
    if r.returncode or not r.stdout.strip():
        raise Problem("Windows didn't make the shortcut: " + (r.stderr.strip().splitlines() or ["no reason given"])[0])
    print(f"Made {r.stdout.strip().splitlines()[-1]}")


def tidy():
    """Task text can hold client data, so what was typed to start an agent isn't kept."""
    for f in (WEB / "prompts").glob("*.md"):
        try:
            if time.time() - f.stat().st_mtime > 86400:
                f.unlink()
        except OSError:
            pass


def main():
    args = sys.argv[1:]
    if args[:1] == ["--icon"]:
        return make_icon(args[1] if len(args) > 1 else "")
    if args[:1] == ["--send"]:
        return sys.exit(send_many(args[1:], sys.stdin.read()))
    for tool in ("tmux", "claude"):
        if not shutil.which(tool):
            raise Problem(f"spawn --web needs {tool}. Run spawn --doctor to see what's missing.")
    show = "--no-open" not in args
    url = already_running()
    if url:
        # From the desktop icon, WSL shuts down as soon as this ends, and the request to open
        # the browser is lost with it, so wait until Windows has it
        if not show or not open_browser(url, wait=True):
            print(f"spawn is already open at {url}")
        return
    port = number(args[args.index("--port") + 1] if "--port" in args[:-1] else CFG["WEB_PORT"], 7788)
    key, httpd = secrets.token_urlsafe(24), None
    for n in range(port, port + 20):
        try:
            httpd = Server(("127.0.0.1", n), Handler)
            break
        except OSError:
            continue
    if not httpd:
        raise Problem(f"Ports {port} to {port + 19} are all in use. Set WEB_PORT in {CONF_DIR}/config.")
    port = httpd.server_address[1]
    Handler.key, Handler.port = key, port
    save_private(WEB / "server.json", json.dumps({"port": port, "key": key, "pid": os.getpid(), "code": CODE}))
    url = f"http://localhost:{port}/?key={key}"
    tidy()

    idle = number(CFG["WEB_IDLE_MINUTES"], 30)

    def close_when_idle():
        # Started from an icon there's no window to close, so it ends itself once nobody
        # has the page open and no agents are running
        while True:
            time.sleep(60)
            tidy()
            if idle > 0 and time.monotonic() - GRID.last_visit > idle * 60 and not GRID.panes():
                os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=close_when_idle, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    opened = show and open_browser(url)
    print(f"spawn is {'open in your browser' if opened else 'ready'}: {url}\nKeep this running while you use the page. Ctrl+C stops it; your agents keep going.", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        info = load_json(WEB / "server.json", {})
        if info.get("pid") == os.getpid():
            (WEB / "server.json").unlink(missing_ok=True)
        print("\nspawn's page is closed. Agents that were running still are.")


if __name__ == "__main__":
    try:
        main()
    except Problem as e:
        sys.exit(str(e))
