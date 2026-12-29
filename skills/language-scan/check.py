"""Checks the record of a language scan (SKILL.md, step 5).

Record: a JSON list, one object per text:
    id, where, text, lang, intended, reading, result
    result is ok, fixed (needs `was`) or kept (needs `why`).
--texts: the texts as they are now, a JSON list of strings or of objects with a
`text` field. Every one of them must be in the record, with spaces and line breaks counted as one space.

Exit: 0 all read and closed, 1 something is open, 2 could not be checked.

Usage:
    python check.py RECORD [--texts NOW]
"""

import argparse
import json
import re
import sys
from pathlib import Path

RESULTS = ("ok", "fixed", "kept")
NEEDED = ("id", "where", "text", "lang", "intended", "reading")
EXTRA = {"fixed": "was", "kept": "why"}
# "The page explains it" is never a reason to keep an unclear text.
EXPLAINED = re.compile(
    r"(page|case|alt|caption|next screen|text (below|beside)|description).{0,40}(explain|says|tells|clear)"
    r"|explained (on|in|by|below|beside|elsewhere)", re.I)
# One name per line; the file is the user's own and never part of the skill.
NAMES = Path.home() / ".language-scan" / "names.txt"
# "I'm Ada Lee and ..." and "photo by Ada Lee for ..." are fine.
OWN_VOICE = re.compile(
    r"(?:(?<!\w)(?:i['’]m|am|is|by|ben|adım|suis|appelle|par|bin|ist|heiße|von|soy|llamo|por|sono|chiamo|di|da|sou|é|chamo|de)|©|\d{4})\s*$", re.I)


def plain(value):
    return " ".join(str("" if value is None or isinstance(value, (bool, list, dict)) else value).split())


def check_record(record):
    problems, seen = [], set()
    for number, row in enumerate(record, 1):
        name = plain(row.get("id")) or f"row {number}"
        if name in seen:
            problems.append(f"{name}: this id is used twice")
        seen.add(name)
        for field in NEEDED:
            if not plain(row.get(field)):
                problems.append(f"{name}: `{field}` is empty")
        result = plain(row.get("result"))
        if result not in RESULTS:
            problems.append(f"{name}: open, `result` is {result or 'empty'!r}")
            continue
        extra = EXTRA.get(result)
        if extra and not plain(row.get(extra)):
            problems.append(f"{name}: {result} without `{extra}`")
        if result == "fixed" and plain(row.get("was")) == plain(row.get("text")):
            problems.append(f"{name}: marked fixed, but the text did not change")
        if result == "kept" and EXPLAINED.search(plain(row.get("why"))):
            problems.append(f"{name}: kept because something else explains it; change the text")
    return problems


def check_texts(record, texts):
    read = {plain(row.get("text")) for row in record}
    missing, told = [], set()
    for item in texts:
        text = plain(item.get("text") if isinstance(item, dict) else item)
        if text and text not in read and text not in told:
            told.add(text)
            missing.append(f"not read, new or changed since the scan: {text[:90]!r}")
    return missing


def load_names():
    """The names of the person the texts belong to, longest first; empty when there is no file."""
    try:
        lines = NAMES.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return []
    except UnicodeDecodeError:
        raise ValueError(f"{NAMES} is not UTF-8 text; save it as UTF-8") from None
    return sorted({plain(line) for line in lines if plain(line)}, key=len, reverse=True)


def check_voice(record, names):
    """The owner's name followed by a word in small letters is a sentence about them: "Ada Lee made this"."""
    if not names:
        return []
    name = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(map(re.escape, names)))
    problems = []
    for row in record:
        text = plain(re.sub(r"<[^<>]*>", "", str(row.get("text") or "")))
        if plain(row.get("result")) == "kept":
            continue
        for found in name.finditer(text):
            after = text[found.end():]
            if after[:1] == " " and after[1:2].islower() and not OWN_VOICE.search(text[:found.start()]):
                problems.append(f"{plain(row.get('id'))}: speaks about the owner by name, write it as \"I\": {text[:90]!r}")
                break
    return problems


def load(path):
    with open(path, encoding="utf-8-sig") as handle:
        data = json.load(handle)
    if not isinstance(data, list) or not data:
        raise ValueError(f"{path}: a non-empty list is needed")
    return data


def main():
    parser = argparse.ArgumentParser(description="Checks the record of a language scan.")
    parser.add_argument("record")
    parser.add_argument("--texts", metavar="NOW", help="JSON list of all texts as they are now")
    options = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        record = load(options.record)
        texts = load(options.texts) if options.texts else None
        names = load_names()
    except (OSError, ValueError) as error:
        print("could not check:", error)
        return 2
    if not all(isinstance(row, dict) for row in record):
        print("could not check: every row must be an object")
        return 2
    bare = [number for number, item in enumerate(texts or [], 1)
            if type(item.get("text") if isinstance(item, dict) else item) not in (str, int, float)]
    if bare:  # skipping them in silence would call a text read that nobody looked at
        print(f"could not check: {options.texts}: entry {', '.join(map(str, bare[:10]))} is neither a string nor an object with `text`")
        return 2
    if texts and not any(plain(item.get("text") if isinstance(item, dict) else item) for item in texts):
        print(f"could not check: {options.texts}: every text in it is empty")
        return 2
    problems = check_record(record) + check_voice(record, names) + (check_texts(record, texts) if texts else [])
    for line in problems:
        print("-", line)
    count = {name: sum(plain(row.get("result")) == name for row in record) for name in RESULTS}
    print(f"{len(record)} texts: {count['ok']} ok, {count['fixed']} fixed, {count['kept']} kept, "
          f"{len(problems)} open")
    if texts is None:
        print("note: no --texts, so new or changed texts were not looked for")
    if not names:
        print(f"note: {NAMES} has no names, so texts that speak about their owner by name were not looked for")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
