"""Puts earlier decisions that fit the user's message in front of the AI, and asks it to save a new standing one.

It searches DECISIONS.md in the project, ~/.auto-check/decisions.md, the notes Claude Code keeps for this project, and the files under
"decisions" in config.json (patterns with * are fine). Reads English and Turkish.
"""
import collections
import glob
import math
import os
import re
from pathlib import Path

import auto_record as record

WHEN = ["prompt", "stop"]

STANDING = re.compile(
    r"\b(?:from now on|make (?:it|this|that) a (?:\w+ )?rule|never (?:again|do|use|show|ask|put|write|add|make|say)|always (?:do|use|show|ask|put|write|add|make|say|check)|"
    r"don['’]?t ever|don['’]?t do (?:that|this|it) again|every ?time you|remember (?:this|that|to)|bundan sonra|kural (?:olsun|yap|ekle)|"
    r"(?:bir daha|asla)\b[^.\n]{0,40}m[ae]\b|her zaman \w+)", re.I)
SAVED = re.compile(r"(?i)(?!.*(?:readme|changelog)[^/]*$).*(?:(?:decisions|memory|notes?|hafiza|brain|agents|rules?|guides?|skills?|\.claude)/|\.md$)")
SAID = re.compile(r"\b(?:saved|noted|wrote it|added (?:it|this|that) to|is (?:now )?a rule|already (?:a rule|written|saved)|"
                  r"kaydettim|not ettim|hafızaya|kural\w* (?:ekle|yaz|değiş)\w*)\b", re.I)
COMMON = set("that this with from have what when where which your they them there then than these those would could should about just like want "
             "need make does dont into also only some more very here been were will shall because while still please "
             "için gibi daha ama veya olan olarak bunu şunu nasıl neden sonra önce şimdi bana sana onun bunun değil kadar hangi böyle şöyle zaten "
             "bence hepsi yine tamam evet önerdiğin gibi şekilde istiyorum lazım artık sadece biraz "
             "going gonna thing things still change changes check every other maybe good back look time first second last give tell show even "
             "right really work working think know sure said says turn".split())
SHORT = {w[:6] for w in COMMON}


def path_parts(command):
    """The parts of a shell command that may be paths. A quoted path keeps its spaces: "notes/My README.md" is one."""
    whole = re.sub(r"""(["'])([^"'()\n]*/[^"'()\n]*)\1""", lambda m: m[1] + m[2].replace(" ", "_") + m[1], record.slashes(command))
    return re.split(r"[\s\"'=]+", whole)


def words(text):
    """The words that say what a text is about, cut to their first six letters so that endings do not matter."""
    found = re.findall(r"[^\W\d_]{4,}", text.replace(chr(0x130), "i").lower())
    return {w[:6] for w in found} - SHORT


def places(e):
    out = [Path(e.cwd or ".") / "DECISIONS.md", e.home / "decisions.md"]
    chat = e.raw.get("transcript_path")
    if e.ai == "claude" and chat:
        out += sorted((Path(chat).parent / "memory").glob("*.md"))
    for pattern in e.config.get("decisions", []):
        out += map(Path, sorted(glob.glob(os.path.expanduser(pattern), recursive=True)))
    return [p for p in dict.fromkeys(out) if p.name != "MEMORY.md" and p.is_file() and p.stat().st_size < 400_000]


def earlier(e, most=3):
    asked = words(e.prompt)
    if len(asked) < 3:
        return []
    wanted = re.compile(r"(?<!\w)(?:%s)" % "|".join(map(re.escape, asked)))
    count, seen, lines = 0, collections.Counter(), []
    for path in places(e):
        text = path.read_text(encoding="utf-8", errors="replace").replace(chr(0x130), "i")
        for line in text.splitlines():
            line = line.strip().lstrip("-*# ").strip()
            if 25 <= len(line) <= 700 and not re.match(r"(?:name|description|type|metadata|\||---)", line):
                count += 1
                both = set(wanted.findall(line.lower()))
                seen.update(both)
                if len(both) >= 3:
                    lines.append((path, line, both))
    worth = {w: math.log(max(count, 500) / n) for w, n in seen.items()}
    ranked = [(sum(worth[w] for w in both), path, line) for path, line, both in lines]
    enough = max(13, 0.3 * sum(worth.values()))
    return [(p, line) for score, p, line in sorted(ranked, key=lambda x: -x[0])[:most] if score >= enough]


def before(e):
    if record.AUTOMATIC.match(e.prompt) or len(e.prompt) > 3000:
        return None
    shown = e.state.get("shown", [])
    found = [(p, line) for p, line in earlier(e) if line[:80] not in shown]
    if not found:
        return None
    e.state["shown"] = (shown + [line[:80] for _, line in found])[-60:]
    return ("Earlier decisions and notes that may fit this message. Check them before you ask, propose or change something; the message itself wins:\n" +
            "\n".join("- %s (%s)" % (line[:260], p.name) for p, line in found))


def check(e):
    if e.when == "prompt":
        return before(e)
    said = STANDING.search(e.turn.prompt)
    if e.busy or not said or len(e.turn.prompt) > 3000 or e.turn.prompt.rstrip().endswith("?") or SAID.search(e.text) or e.state.get("asked") == e.turn.prompt[:80]:
        return None
    for x in e.turn.lines:  # also in folders whose changes count as no work, as notes are often kept there
        if x["k"] == "edit" and SAVED.match(record.slashes(x["v"])) and not record.TEMPORARY.search("/" + record.slashes(x["v"])) or x["k"] == "shell" and record.runs(x["v"]) and any(map(SAVED.match, path_parts(x["v"]))):
            return None
    e.state["asked"] = e.turn.prompt[:80]
    return ("The user's message sounds like a standing rule: «%s». If it is one, save it where the user keeps rules and notes, or in %s, "
            "and say so in one line. If it was meant only for this once, leave it." % (said.group(0), (e.home / "decisions.md").as_posix()))
