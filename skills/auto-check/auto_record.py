"""The record of a turn: what the user wrote, which files were changed, what was run, looked at and opened since then.

One line is added for each event, so tools that run at the same time cannot lose each other's lines.
"""
import json
import os
import re
from pathlib import Path

SCREEN = re.compile(r"\.(?:html?|css|scss|less|jsx|tsx|vue|svelte|astro|xaml|svg|dart|qml|swift|kt)$", re.I)
CODE = re.compile(r"\.(?:py|js|mjs|cjs|ts|cs|go|rs|java|c|cc|cpp|h|rb|php|lua|sh|ps1|sql|gd|glsl)$", re.I)
TEMPORARY = re.compile(os.environ.get("AUTO_CHECK_TEMPORARY") or r"/(?:temp|tmp|scratch|scratchpad|node_modules)/", re.I)
LOOKS = re.compile(r"screenshot|playwright|puppeteer|chrome|selenium|\bcdp\b|look\.py|\bshots?\b|\.png\b|\.jpe?g\b|\.webp\b|emulator|\badb\b", re.I)
CALLS = re.compile(r'"type": ?"(?:tool_use|function_call|custom_tool_call|local_shell_call)"|"tool_calls"')
AUTOMATIC = re.compile(r"\s*(?:<|\[|Another Claude session|This session is being continued)")
DONE = re.compile(
    r"\b(?:done|fixed|finished|completed?|(?:is|are|it['’]s|now) (?:live|ready|working)|works(?: now)?|all set|shipped)\b|\bi(?:['’]ve| have)? (?:also )?(?:made|built|created|added|changed|updated|replaced|rewrote|redid|set up)\b"
    r"|\b(?:bitti|bitirdim|tamamlandı|tamamladım|düzeldi|düzelttim|düzeltildi|yayında|canlıda|hazır|çalışıyor|eklendi|ekledim|yaptım|değiştirdim|güncelledim|oluşturdum|kaldırdım|çizdim)\b", re.I)
# A report from the middle of the work does not claim that it is done.
STILL_GOING = re.compile(
    r"\b(?:still (?:running|going)|is running|are running|in the background|(?:is|are) rendering|once it finishes|when it (?:finishes|is done)|"
    r"i(?:['’]m| am) waiting|waiting (?:on|for) (?:its|the))\b"
    r"|\b(?:arka planda|bekliyorum|sürüyor|sürerken|koşuyor|yeniden oluşuyor|bitince|geçince)\b", re.I)
READS = {"ls", "dir", "cat", "type", "head", "tail", "grep", "rg", "find", "wc", "echo", "printf", "pwd", "cd", "sed", "awk", "git", "gh",
         "stat", "file", "diff", "sort", "mkdir", "cp", "mv", "touch", "rm", "sleep", "date", "which", "test", "true", "export", "set",
         "get-content", "get-childitem", "select-string", "test-path", "get-item", "set-location", "copy-item", "move-item"}


HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n(.*?)(?:\n\s*\2(?=\s|$)|\Z)", re.S)
WRITES = re.compile(r"write_text\(|write_bytes\(|\.write\(|writeFile|\bjson\.dump\(|Set-Content|Out-File|\bsed\s+(?:-\w+\s+)*-i")
FILE = r"[\w@.:~$/{}\\ -]*?[\w-]\.(?:html?|css|scss|less|jsx?|tsx?|mjs|cjs|vue|svelte|astro|xaml|svg|dart|qml|swift|kt|py|cs|go|rs|java|cpp|c|h|rb|php|lua|sh|ps1|sql|gd|glsl|md|json|arb|po|strings|resx|ya?ml|txt)"


def bare(command):
    """A shell command without the texts inside it: heredocs and quoted words."""
    return re.sub(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"", "''", HEREDOC.sub(lambda m: "<<" + m[3], command))


def full(path, shell, folder):
    """The path of a file with its folder: the one after cd, or else the one the tool works in. Fills in shell variables."""
    values = dict(re.findall(r"(?:^|[\s;&(])(\w+)=[\"']?([^\s\"';&|()`]+)(?=[\s\"';&|]|$)", shell))
    moved = re.search(r"\bcd\s+[\"']?([^\"';&|()\n]+?)[\"']?\s*(?:&&|;|\n|$)", shell)

    def filled(text):
        for _ in range(3):  # a variable may stand in another one
            text = re.sub(r"\$\{?(\w+)\}?", lambda m: values.get(m[1], m[0]), text)
        return slashes(text)

    path, folder = filled(path), filled(moved[1] if moved else folder)
    return path if not folder or re.match(r"[/~$]|[A-Za-z]:", path) else folder.rstrip("/") + "/" + path


def written(command, folder=""):
    """The files that a shell command writes: after > and tee, with sed -i, and in a script that is typed into the command."""
    shell = HEREDOC.sub(lambda m: "<<" + m[3], command)
    found = re.findall(r"(?:>>?|\btee(?:\s+-a)?)\s*[\"']?(%s)(?=[\"'\s;&|)]|$)" % FILE.replace(" -]", "-]"), shell, re.I)
    if WRITES.search(command):
        found += re.findall(r"[\"'](%s)[\"']" % FILE, command, re.I)
        found += re.findall(r"\bsed\s+(?:-\w+\s+)*-i[^;&|\n]*?\s(%s)(?=[\s;&|)]|$)" % FILE.replace(" -]", "-]"), shell, re.I)
    return [full(f.strip(), shell, folder) for f in dict.fromkeys(found) if folder or "/" in f or "\\" in f or re.search(r"\bcd\b", shell)]


def runs(command):
    """True when some part of a shell command runs something and does not only read, copy, commit or change files."""
    command = HEREDOC.sub(lambda m: "<<" + m[3], command)
    for part in re.split(r"&&|\|\||[;|\n]", command):
        if re.search(r"\bpython\S*\s+(?:-\S+\s+|utf8\s+)*-?\s*<<", part):
            continue
        words = [w for w in part.strip().lstrip("(").split() if not re.fullmatch(r"\w+=\S*", w)]
        if words and re.split(r"[\\/]", words[0].strip("\"'").lower())[-1].removesuffix(".exe") not in READS:
            return True
    return False


def slashes(path):
    return str(path).replace("\\", "/")


def chat_size(e):
    chat = os.path.expanduser(e.raw.get("transcript_path") or e.raw.get("transcriptPath") or "")
    return os.path.getsize(chat) if chat and os.path.exists(chat) else 0


def lines_for(e):
    if e.when == "prompt":
        if AUTOMATIC.match(e.prompt):
            return []
        return [{"k": "prompt", "v": e.prompt[:4000], "at": chat_size(e)}]
    if e.tool == "edit":
        return [{"k": "edit", "v": f, "added": e.added[:12000]} for f in e.files]
    files = [{"k": "edit", "v": f, "added": e.command[:12000]} for f in written(e.command, e.cwd)[:20]] if e.tool == "shell" else []
    value = {"shell": e.command[:2000], "look": e.name, "skill": e.skill, "agent": e.name}.get(e.tool)
    return [] if value is None else [*files, {"k": e.tool, "v": value}]


def since_message(lines):
    """Only the lines since the last message of the user: older changes are not what a new answer speaks about."""
    last = max((i for i, x in enumerate(lines) if x["k"] == "prompt"), default=0)
    return lines[last:]


def read(path):
    out = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def write(path, e):
    new = lines_for(e)
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        if new[0]["k"] == "prompt" and path.exists():
            old = since_message(read(path))
            path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in old), encoding="utf-8")
        with open(path, "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in new))


def close(path, e):
    """Forgets the finished turn and keeps only where it ended: the next one may start without a message of the user."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"k": "prompt", "v": "", "at": chat_size(e)}) + "\n", encoding="utf-8")


def project(path):
    """The folder of the git project that a file belongs to, or None."""
    path = re.sub(r"^/([a-zA-Z])/", r"\1:/", slashes(path)) if os.name == "nt" else path
    return next((p for p in Path(path).parents if (p / ".git").exists()), None)


def ignored(e, path):
    """True for the user's own list of folders that do not count, "ignore" in config.json."""
    path = "/" + slashes(path).lower()
    return any(i.lower() in path for i in e.config.get("ignore", []))


class Turn:
    """What happened since the last turn that was finished."""

    def __init__(self, path, e, lines=None):
        self.e, self._lines, self._path, self._chat = e, lines, path, None

    @property
    def lines(self):
        if self._lines is None:
            self._lines = read(self._path)
        return self._lines

    @property
    def prompt(self):
        """The last message of the user."""
        return next((x["v"] for x in reversed(self.lines) if x["k"] == "prompt"), "")

    def _counts(self, path):
        return not TEMPORARY.search("/" + slashes(path)) and not ignored(self.e, path)

    def changed(self, pattern=None):
        """The project files that were changed and match, each once, in order."""
        found = [x["v"] for x in self.lines if x["k"] == "edit" and self._counts(x["v"]) and (not pattern or re.search(pattern, slashes(x["v"])))]
        return list(dict.fromkeys(found))

    def added(self, pattern):
        """(file, text) for what was written into files that match."""
        return [(x["v"], x.get("added", "")) for x in self.lines if x["k"] == "edit" and self._counts(x["v"]) and re.search(pattern, slashes(x["v"]))]

    def since(self, pattern=None):
        """What was done after the last change of a file that matches."""
        last = max((i for i, x in enumerate(self.lines) if x["k"] == "edit" and (not pattern or re.search(pattern, slashes(x["v"])))), default=-1)
        return self.lines[last + 1:]

    @property
    def screens(self):
        return self.changed(SCREEN)

    @property
    def code(self):
        """Changed code. Loose helper scripts do not count, so it has to be in a project that uses git."""
        return [f for f in self.changed(CODE) if project(f)]

    def did(self, pattern, steps=None):
        """True when a command, a skill or a changed file matches, or the chat record shows it."""
        steps = self.lines if steps is None else steps
        return any(x["k"] != "prompt" and re.search(pattern, slashes(x["v"]), re.I) for x in steps)

    @property
    def start_known(self):
        """False when nothing says where this turn starts in the chat record, so chat() also holds older turns."""
        return any(x["k"] == "prompt" for x in self.lines)

    def chat(self):
        """The tool calls in the chat record since the user's message, where the tool keeps one that can be read."""
        if self._chat is None:
            self._chat = ""
            path = self.e.raw.get("transcript_path") or self.e.raw.get("transcriptPath") or ""
            at = next((x.get("at", 0) for x in self.lines if x["k"] == "prompt"), 0)
            if path and Path(os.path.expanduser(path)).exists():
                with open(os.path.expanduser(path), "rb") as f:
                    size = f.seek(0, 2)
                    f.seek(max(at, size - 200_000_000))
                    # Pictures make single lines of a megabyte and more: those are results, never calls.
                    lines = (line.decode("utf-8", "replace").rstrip() for line in f if len(line) < 300_000)
                    self._chat = "\n".join(line for line in lines if CALLS.search(line))
        return self._chat

    def used(self, *skills):
        """True when one of these skills was opened or one of its files was used since the user's message."""
        names = "|".join(map(re.escape, skills))
        path = r"(?:^|[/:])(?:%s)(?:/|$)" % names
        return any(re.search(path, slashes(x["v"])) for x in self.lines if x["k"] in ("skill", "shell")) or bool(
            re.search(r'skills(?:/|\\+)(?:%s)(?:/|\\+)|"skill": ?"(?:[\w-]+:)?(?:%s)"' % (names, names), self.chat()))

    @property
    def done(self):
        """The answer says that the work is done, and does not wait for a yes or for something that still runs."""
        text = self.e.text.rstrip(" \n*_)")
        return bool(DONE.search(text)) and not STILL_GOING.search(text) and not text.endswith("?")

    @property
    def finished(self):
        """Nothing is left that a later message could still call done."""
        return not self.e.busy and (self.done or not self.changed())


def skill_folder(e, name, own=False):
    """Where a skill is installed for this tool, or None. The user's own copy comes before one that a project brought along; with own=True only that one counts."""
    user, here = e.home.parent, Path(e.cwd or ".")
    folders = {"cursor": [".cursor/skills", ".agents/skills"], "claude": [".claude/skills"], "opencode": [".config/opencode/skills", ".agents/skills", ".claude/skills"], "codex": [".agents/skills", ".codex/skills"],
               "gemini": [".agents/skills", ".gemini/skills"], "antigravity": [".gemini/config/skills", ".agents/skills"]}
    kinds = folders.get(e.ai, [".agents/skills"])
    for f in kinds:
        if (user / f / name / "SKILL.md").exists():
            return user / f / name
    if e.ai == "claude":
        for pattern in ("*/%s/*/SKILL.md", "*/*/*/skills/%s/SKILL.md"):
            for found in (user / ".claude/plugins/cache").glob(pattern % name):
                return found.parent
    return next((here / f / name for f in kinds if not own and (here / f / name / "SKILL.md").exists()), None)


def name(path):
    """The file name of a path of any system."""
    return re.split(r"[/\x5c]", str(path))[-1]
