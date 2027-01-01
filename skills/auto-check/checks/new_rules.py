"""An open chat keeps following the rules it read at its start, so it is told when they change.

Watches common instruction files, Claude and Gemini imports and files under "rules" in config.json.
"""
import glob
import hashlib
import os
import re
from collections import Counter
from pathlib import Path

WHEN = ["prompt", "stop"]
NAMES = {"claude": ["CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md"], "gemini": ["GEMINI.md"],
         "antigravity": ["GEMINI.md", "AGENTS.md", ".agents/GEMINI.md", ".agents/AGENTS.md"]}
CODE = re.compile(r"(?ms)^[ \t]*(```|~~~).*?(?:^[ \t]*\1|\Z)|`[^`\n]*`")
BROUGHT = re.compile(r"(?<!\S)@((?:\\ |[^\s`])+)")
LINE, ALL = 1000, 4000  # characters shown of one line and of everything


def text(path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None


def sources(e, user, here):
    folders = [here, *here.parents] if here else []
    if e.ai == "cursor":
        # Cursor cannot receive prompt context. Do not read a different tool's rules.
        return
    if e.ai == "codex":
        home = Path(os.environ.get("CODEX_HOME") or user / ".codex")
        yield home / "AGENTS.override.md", home / "AGENTS.md"
    elif e.ai == "opencode":
        if os.environ.get("OPENCODE_DISABLE_PROJECT_CONFIG") in ("1", "true"):
            folders = []
        fallback = not any(os.environ.get(name) in ("1", "true") for name in
                           ("OPENCODE_DISABLE_CLAUDE_CODE", "OPENCODE_DISABLE_CLAUDE_CODE_PROMPT"))
        choices = (user / ".config/opencode/AGENTS.md", user / ".claude/CLAUDE.md")
        yield choices if fallback else choices[:1]
    elif e.ai == "claude":
        yield (Path(os.environ.get("CLAUDE_CONFIG_DIR") or user / ".claude") / "CLAUDE.md",)
        folders = folders[:-1]
    else:
        yield (user / ".gemini/GEMINI.md",)
        if e.ai == "antigravity":
            yield (user / ".gemini/AGENTS.md",)
            yield (user / ".gemini/config/AGENTS.md",)
            yield (user / ".gemini/config/GEMINI.md",)

    if e.ai == "opencode" and user in folders:
        folders = folders[:folders.index(user) + 1]
    elif e.ai in ("codex", "antigravity", "opencode"):
        root = next((i for i, folder in enumerate(folders) if (folder / ".git").exists()), 0)
        folders = folders[:root + 1]
    for folder in reversed(folders):
        if e.ai == "codex":
            yield folder / "AGENTS.override.md", folder / "AGENTS.md"
        elif e.ai == "opencode":
            choices = (folder / "AGENTS.md", folder / "CLAUDE.md")
            yield choices if fallback else choices[:1]
        else:
            for name in NAMES[e.ai]:
                yield (folder / name,)
    for pattern in e.config.get("rules", []):
        for path in sorted(glob.glob(os.path.expanduser(pattern), root_dir=here)):
            yield ((here or Path(".")) / path,)


def files(e):
    """Read each file once, including imports relative to the file that names them."""
    user = Path(os.environ.get("AUTO_CHECK_USER") or Path.home())
    cwd = e.cwd or e.state.get("cwd")
    here = Path(cwd).absolute() if cwd else None
    # Only the user file can import outside the workspace without Claude's approval.
    workspace = here.resolve() if here and e.ai == "claude" else None
    todo = [(choices, workspace if i else None) for i, choices in enumerate(sources(e, user, here))]
    seen = set()
    for choices, limit in todo:
        for path in choices:
            path = Path(os.path.abspath(path))
            if path in seen:
                break
            said = text(path)
            if said is None or (e.ai == "codex" and path.name == "AGENTS.override.md" and not said.strip()):
                continue
            seen.add(path)
            yield path.as_posix(), said
            if e.ai in ("claude", "gemini"):
                for name in BROUGHT.findall(CODE.sub(" ", said)):
                    child = path.parent / os.path.expanduser(name.replace("\\ ", " "))
                    if limit is None or child.resolve().is_relative_to(limit):
                        todo.append(((child,), limit))
            break


def marks(said):
    """Keep repeated lines in order."""
    for line in said.splitlines():
        line = line.strip()
        if re.search(r"\w", line):
            yield hashlib.sha1(line.encode()).hexdigest()[:8], line


def check(e):
    before = e.state.get("files")
    if e.when == "stop":  # what this chat wrote itself is not news to it
        folder = Path(e.cwd or e.state.get("cwd", ""))
        own = {Path(os.path.abspath(folder / x["v"])) for x in e.turn.lines if x["k"] == "edit"}
        if own and before is not None:
            for path, said in files(e):
                if Path(path) in own:
                    before[path] = [mark for mark, _ in marks(said)]
        return None
    moved = e.state.get("cwd", e.cwd) != e.cwd  # the tool reads the files of a new folder itself
    # A file can disappear briefly while an editor replaces it.
    saved = dict(before or {})
    news, left = [], ALL
    for path, said in files(e):
        read = before is None or moved and path not in saved
        old = Counter(saved.get(path, []))
        saved[path], new = [], []
        for mark, line in marks(said):
            saved[path].append(mark)
            if old[mark]:
                old[mark] -= 1
            else:
                new.append(line)
        gone = sum(old.values())
        if read or not new and not gone:
            continue
        news.append("%s:" % path)
        for i, line in enumerate(new):
            line = line if len(line) <= LINE else line[:LINE] + " [...]"
            if len(line) + 1 > left:
                news.append("(%d more new lines: read the file)" % (len(new) - i))
                break
            news.append(line)
            left -= len(line) + 1
        if gone:
            news.append("(%d older line%s in it %s taken out or reworded and no longer count%s.)" % (gone, "" if gone == 1 else "s", "was" if gone == 1 else "were", "s" if gone == 1 else ""))
    e.state.update(files=saved, cwd=e.cwd)
    if not news:
        return None
    return "Your instructions changed after this chat read them. The new lines count from now on, below what the user says in this chat:\n" + "\n".join(news)
