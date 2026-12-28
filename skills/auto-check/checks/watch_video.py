"""No video reaches the user, a site or a post before every frame of that exact file was checked and looked at.

video_check.py beside this program measures the file and leaves a report in ~/.auto-check/videos.
Sending is blocked while the report is missing, has an open finding or its picture sheets were not opened.
Movement that is choppy on purpose passes when the user asked for it: the words given with --asked have to be in one of their messages.
"""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote

import auto_record as record

WHEN = ["before_tool", "stop"]
TOOL = (Path(__file__).resolve().parent.parent / "video_check.py").as_posix()
VIDEO = re.compile(r"\.(?:mp4|mov|webm|m4v|mkv)$", re.I)
SENDS = re.compile(r"senduserfile|file_upload|upload|create_post|update_post|publish|send_message|create_draft", re.I)
PATHS = re.compile(r"(?:[A-Za-z]:|~|/)[\w .@~()+/\x5c-]*?\.(?:mp4|mov|webm|m4v|mkv)", re.I)

LINKS = re.compile(r"\]\(<?(?!https?:)([^)>\n]+\.(?:mp4|mov|webm|m4v|mkv))>?\)", re.I)
UNWANTED = re.compile(r"\b(?:not|no|never|dont|don t|doesn t|isn t|without)\b(?! only\b)")
UNWANTED_AFTER = re.compile(r"^(?: \w+){0,2} (?:olmasın|istemiyorum|değil|yapma)\b")
REFUSES = re.compile(UNWANTED.pattern + r"|\b(?:olmasın|istemiyorum|değil|yapma)\b")
GIVEN = re.compile(r"\b(?:here (?:is|are)|here['’]s|(?:rendered|exported|made|finished)|işte|hazır)\b", re.I)
UPLOADS = re.compile(r"\bcurl\b.*\s(?:-F|--form|-T|--upload-file|--data-binary)\b|\bgh\s+release\s+(?:upload|create)\b|\br2\s+object\s+put\b", re.S)
NAMED = re.compile(r"\"([^\"\n]+?\.(?:mp4|mov|webm|m4v|mkv))\"|'([^'\n]+?\.(?:mp4|mov|webm|m4v|mkv))'|([^\s\"'=@<]+\.(?:mp4|mov|webm|m4v|mkv))(?![\w.])", re.I)


def videos(value):
    """Every video path in what a tool was given."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return [p for v in value for p in videos(v)]
    value = str(value).strip()
    return [value] if VIDEO.search(value) and "\n" not in value and len(value) < 400 else []


def plain(text):
    return " ".join(re.findall(r"\w+", text.lower()))


def wished(words, message):
    """True when the message has these words, and they do not refuse it: no "not" or "don't" in them or before them in the same part of the sentence."""
    if REFUSES.search(plain(words)):
        return False
    words, text, ends = plain(words).split(), [], {0}
    for part in re.split(r"[.!?;:,\n]|\b(?:but|ama)\b", message.lower()):
        text += plain(part).split()
        ends.add(len(text))
    for i in range(len(text) - len(words) + 1):
        if words and text[i:i + len(words)] == words:
            before, after = text[max(x for x in ends if x <= i):i], text[i + len(words):]
            if not UNWANTED.search(" ".join(before)) and not UNWANTED_AFTER.search(" " + " ".join(after)):
                return True
    return False


def messages(chat):
    """What the user typed in this Claude chat. Messages of other chats, hooks and tools do not count."""
    marked, older = [], []
    with open(chat, "rb") as f:
        for line in f:
            if len(line) > 300_000 or not (b'"human"' in line or b'"type":"user"' in line):
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            note = d.get("attachment") or {}  # a message that was sent while Claude worked
            origin = d.get("origin") or note.get("origin")
            text = note.get("prompt") or (d.get("message") or {}).get("content") or ""
            if isinstance(text, list):
                text = " ".join(b.get("text") or "" for b in text if isinstance(b, dict) and b.get("type") == "text")
            if (origin or {}).get("kind") == "human":
                marked.append(text)
            elif not marked and not origin and d.get("type") == "user" and not d.get("isMeta") and not d.get("isCompactSummary") and not text.startswith("<"):
                older.append(text)
    return older + marked  # older versions of Claude do not mark who wrote a message


def fault(e, path):
    """What is still missing before this file may be shown, or None."""
    file = Path(path).expanduser()
    file = file if file.is_absolute() else Path(e.cwd or ".") / file
    if not file.exists():
        return None
    mark = hashlib.sha256()
    with open(file, "rb") as f:
        while part := f.read(1 << 20):
            mark.update(part)
    mark = mark.hexdigest()
    report = e.home / "videos" / mark[:16] / "report.json"
    name = file.as_posix()
    risky = re.search(r"[$`!]", name)  # a shell reads these also inside "..."
    if risky and "'" in name and not report.exists():
        return "%s was not checked. No shell reads this name safely: copy the file to one of plain letters, check and send the copy." % file.name
    run = 'python -I -X utf8 "%s" %s' % (TOOL, "'%s'" % name if risky else '"%s"' % name)
    if not report.exists():
        return "%s was not checked. Run `%s`, open every picture sheet it makes and fix what is wrong." % (file.name, run)
    seen = json.loads(report.read_text(encoding="utf-8"))
    left = [r for r in seen["rows"] if not r["ok"]]
    if left:
        return "%s has %d open findings, the first: %s. Fix them in the video, or close a LOOK with --ok \"seconds=reason\" when it is meant to be so. When the user asked for a choppy or stop-motion look, close its movement with --asked \"their exact words\". Never close one that the user complained about." % (
            file.name, len(left), "%s %s s: %s" % (left[0]["kind"], left[0]["at"], left[0]["what"]))
    chat = e.raw.get("transcript_path") or ""
    if e.ai == "claude" and chat and Path(chat).exists():
        words = {r["asked"] for r in seen["rows"] if r.get("asked")}
        said = messages(chat) if words else []
        for w in words:
            if not any(wished(w, m) for m in said):
                return "%s moves in a choppy way, and \"%s\" is not asked for in any message of the user in this chat. Quote the words that ask for it exactly, ask the user, or make the movement smooth." % (file.name, w)
        with open(chat, "rb") as f:
            f.seek(max(0, f.seek(0, 2) - 200_000_000))
            lines, failed = [], set()
            for line in f:
                if len(line) < 300_000 and re.search(rb'"name": ?"Read"', line):
                    lines.append(line.decode("utf-8", "replace"))
                elif len(line) < 300_000 and re.search(rb'"is_error": ?true', line):  # that picture was never seen
                    failed.update(re.findall(r'"tool_use_id": ?"([^"]+)"', line.decode("utf-8", "replace")))
        lines = [line for line in lines if not failed & set(re.findall(r'"id": ?"([^"]+)"', line))]
        text = re.sub(r"[/\x5c]+", "/", "".join(lines))
        names = [s for s in seen["sheets"] if not re.search(r'"file_path": ?"[^"]*%s"' % re.escape("/".join(s.split("/")[-2:])), text, re.I)]
        if names:
            return "You did not look at %d of the picture sheets of %s. Open them and look at every picture: %s" % (len(names), file.name, ", ".join(names))
    return None


ASK = " Before that, read the user's last notes on this video again, word by word: measure the fault they name in the file they saw, so that you fix that and not something near it."


def check(e):
    if e.when == "before_tool":
        found = videos((e.raw.get("tool_input") or (e.raw.get("toolCall") or {}).get("args") or {})) if SENDS.search(e.name) else []
        if e.tool == "shell" and UPLOADS.search(record.bare(e.command)):
            found = [record.full(re.sub(r"^(?:[\w.-]+=)?@", "", next(filter(None, m))), e.command, e.cwd or ".") for m in NAMED.findall(e.command)]  # curl -F "file=@film.mp4"
    else:  # sent where the tool does not ask before sending, or named in an answer that calls it done
        sent = [re.sub(r"\x5c{2}", "/", p) for line in (e.turn.chat().splitlines() if e.turn.start_known else []) if '"SendUserFile"' in line for p in re.findall(r'"([^"]+)"', line)]
        text = "" if e.busy else e.text if e.turn.done else "\n".join(line for line in e.text.splitlines() if GIVEN.search(line))
        found = [p for p in sent if VIDEO.search(p)] + PATHS.findall(text) + [unquote(p) for p in LINKS.findall(text)]
    for path in dict.fromkeys(found):
        reason = fault(e, path)
        if reason:
            return reason + ASK
    return None
