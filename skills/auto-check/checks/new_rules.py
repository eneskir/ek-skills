"""An open chat keeps following the rules it read at its start, so it is told when they change.

Watches the instruction files of the AI tool and of the project, the files they bring in with @path, and those under "rules" in config.json.
"""
import glob
import hashlib
import os
import re
from pathlib import Path

WHEN = ["prompt", "stop"]
OWN = {"claude": [".claude/CLAUDE.md"], "codex": [".codex/AGENTS.md"], "gemini": [".gemini/GEMINI.md"], "antigravity": [".gemini/GEMINI.md"],
       "opencode": [".config/opencode/AGENTS.md"]}
NAMES = {"claude": ["CLAUDE.md", "CLAUDE.local.md"], "gemini": ["GEMINI.md"], "antigravity": ["GEMINI.md", "AGENTS.md"]}
BROUGHT = re.compile(r"^@(\S+)\s*$", re.M)
LINE, ALL = 1000, 4000  # characters shown of one line and of everything


def text(path):
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None


def files(e):
    """The instruction files this chat follows, each once."""
    user, found = e.home.parent, []
    here = Path(e.cwd) if e.cwd else None
    todo = [user / f for f in OWN.get(e.ai, [])]
    todo += [folder / n for folder in ([here, *here.parents] if here else []) for n in NAMES.get(e.ai, ["AGENTS.md"])]
    todo += [Path(p) for pattern in e.config.get("rules", []) for p in sorted(glob.glob(os.path.expanduser(pattern)))]
    while todo and len(found) < 60:
        path = Path(os.path.abspath(todo.pop(0)))
        said = text(path) if path not in found else None
        if said is not None:
            found.append(path)
            todo += [path.parent / Path(p).expanduser() for p in BROUGHT.findall(said)]
    return found


def marks(said):
    """A short mark for each line that says something."""
    lines = [line.strip() for line in said.splitlines()]
    return {hashlib.sha1(line.encode()).hexdigest()[:8]: line for line in lines if re.search(r"\w", line)}


def check(e):
    before = e.state.get("files")
    if e.when == "stop":  # what this chat wrote itself is not news to it
        own = {os.path.normcase(os.path.abspath(x["v"])) for x in e.turn.lines if x["k"] == "edit"}
        for path in before or ():
            if os.path.normcase(os.path.abspath(path)) in own:
                before[path] = list(marks(text(Path(path)) or ""))
        return None
    now = {p.as_posix(): marks(text(p) or "") for p in files(e)}
    e.state["files"] = {path: list(lines) for path, lines in now.items()}
    if before is None:
        return None
    news, left = [], ALL
    for path, lines in now.items():
        if path not in before:
            continue  # the chat moved to another folder: its tool reads those files itself
        new = [line for mark, line in lines.items() if mark not in before[path]]
        gone = len(set(before[path]) - set(lines))
        if not new and not gone:
            continue
        news.append("%s:" % path)
        for i, line in enumerate(new):
            line = line if len(line) <= LINE else line[:LINE] + " [...]"
            if len(line) > left:
                news.append("(%d more new lines: read the file)" % (len(new) - i))
                break
            news.append(line)
            left -= len(line)
        if gone:
            news.append("(%d older line%s in it %s taken out or reworded and no longer count%s.)" % (gone, "" if gone == 1 else "s", "was" if gone == 1 else "were", "s" if gone == 1 else ""))
    if not news:
        return None
    return "Your instructions changed after this chat read them. The new lines count from now on, below what the user says in this chat:\n" + "\n".join(news)
