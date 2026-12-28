"""Names the skill that fits the user's message, and sends the AI back when a job that has a skill was done without it.

The jobs are in jobs.json beside the checks; your own go into ~/.auto-check/jobs.json and win over a job of the same name.
A job counts only when its skill is installed.
"""
import json
import re
from pathlib import Path

import auto_record as record

WHEN = ["prompt", "before_tool", "stop"]


def jobs(e):
    out = {}
    for path in (Path(__file__).resolve().parent.parent / "jobs.json", e.home / "jobs.json"):
        if path.exists():
            out.update(json.loads(path.read_text(encoding="utf-8-sig")))
    return out


def parts(command):
    """The single commands of a line, each with the cd and the variables that it depends on."""
    masked = re.sub(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"", lambda m: "_" * len(m[0]), command)
    cuts = [0, *(i for m in re.finditer(r"&&|\|\||[;|\n]", masked) for i in m.span()), len(command)]
    each = [command[a:b].strip() for a, b in zip(cuts[::2], cuts[1::2])]
    folder, values, out = "", {}, []
    for p in filter(None, each):
        used = [v for name, v in values.items() if re.search(r"\$\{?%s\b" % name, folder + " " + p)]
        out.append((p, "\n".join([*used, *filter(None, [folder]), p])))
        if re.match(r"\(?\s*cd\b", p):
            folder = p
        elif found := re.match(r"\(?\s*(\w+)=\S*$", p):
            values[found[1]] = p
    return out


def apart(command):
    """«rm -r a b» as «rm -r a» and «rm -r b», so that one harmless target does not excuse the others."""
    words = [w for w in re.findall(r"(?:'[^']*'|\"[^\"]*\"|[^\s'\"])+", command) if not re.match(r"\d?[<>]", w)]
    at = next((i for i, w in enumerate(words) if re.fullmatch(r"\(?(?:rm|rmdir|del|erase|remove-item)", w, re.I)), None)
    targets = [w for w in words[at + 1:] if not w.startswith("-")] if at is not None else []
    return [" ".join([*(w for w in words if w not in targets), t]) for t in targets] if len(targets) > 1 else [command]


def around(whole, part, one):
    """What was set before this command and counts for this target. The folder of an earlier cd says nothing about a full path."""
    before = whole[:len(whole) - len(part)]
    return re.sub(r"(?m)^[(]?[ ]*cd\b.*\n", "", before) if re.search(r"\s[\"']?(?:[/~]|[A-Za-z]:)", one) else before


def matches(e, job, names):
    """What made this job count at this moment, or None."""
    if e.when == "prompt":
        if "message" in job and not record.AUTOMATIC.match(e.prompt) and len(e.prompt) < 3000:
            return re.search(job["message"], e.prompt, re.I) and "message"
    elif e.when == "before_tool":
        if "command" in job and e.tool == "shell" and re.search(job["command"], record.bare(e.command), re.I) and not record.ignored(e, e.command):
            left = [p for p, whole in parts(e.command) if re.search(job["command"], record.bare(p), re.I)
                    and not all(re.search(job.get("fine", "(?!)"), around(whole, p, one) + one, re.I) for one in apart(p))]
            return left and not e.turn.used(*names) and "command"
    elif "files" in job and not e.busy and e.turn.done:
        changed = e.turn.changed("(?i)" + job["files"])
        return changed and not e.turn.used(*names) and record.name(changed[-1])
    return None


def check(e):
    found = []
    for skill, job in jobs(e).items():
        names = [skill, *job.get("also", [])]
        what = matches(e, job, names)
        place = what and next((p for own in (True, False) for n in names if (p := record.skill_folder(e, n, own))), None)
        if place:
            found.append(((place / "SKILL.md").as_posix(), job, what))
    if not found:
        return None
    if e.when == "prompt":
        return "Skills that may fit this message; read those that do before you begin: " + ", ".join(p for p, _, _ in found)
    return " ".join("%s Read and follow %s%s." % (job["why"], p, "" if e.when == "before_tool" else " for " + what) for p, job, what in found)
