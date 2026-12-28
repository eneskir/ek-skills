"""Keeps a map of the features of a project, FEATURES.md, so that a change is tried against everything it can break."""
import re
import time
from pathlib import Path

import auto_record as record

WHEN = ["stop"]
NAMES = ("FEATURES.md", "docs/FEATURES.md")


def check(e):
    if e.busy or not e.turn.screens or not e.turn.done:
        return None
    root = record.project(e.turn.screens[-1])
    if not root or any(i.lower() in record.slashes(root).lower() + "/" for i in e.config.get("no_map", [])):
        return None
    found = next((root / n for n in NAMES if (root / n).exists()), None)
    if found:
        if e.turn.did(r"FEATURES\.md") or "FEATURES.md" in e.turn.chat():
            return None
        return ("%s lists the features of this project. Try the ones that your change can touch, and correct the map if a feature was added, "
                "changed or removed." % found.as_posix())
    asked = e.home / "state" / ("map-%s.txt" % re.sub(r"\W+", "-", str(root))[-80:])
    if asked.exists() and time.time() - asked.stat().st_mtime < 6 * 86400:
        return None
    asked.parent.mkdir(parents=True, exist_ok=True)
    asked.write_text("", encoding="utf-8")
    return ("This project has no map of its features. Write %s: one line for each feature with what the user can do, where it is and how to try it, "
            "taken from the running app and the code, not from memory. Then try the ones that your change can touch." % (root / NAMES[0]).as_posix())
