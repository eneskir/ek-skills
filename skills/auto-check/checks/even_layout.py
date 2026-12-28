"""Asks for a measurement when a screen was changed and nobody measured it: edges, gaps and sizes that almost match."""
import re

import auto_record as record

WHEN = ["stop"]

MEASURED = r"look\.py\b.*--measure|measure\.js|look\.report\(|getBoundingClientRect"


def check(e):
    if e.busy or not e.turn.screens or not e.turn.done or e.turn.did(MEASURED, e.turn.since(record.SCREEN)) or re.search(MEASURED, e.turn.chat()):
        return None
    skill = record.skill_folder(e, "attention-to-detail", own=True)
    how = ("Run `python %s/look.py <page or address> --measure` on it" % skill.as_posix() if skill and (skill / "look.py").exists() else
           "Measure left and right edges, gaps, heights and corner sizes in the page itself")
    return ("You changed a screen (%s) and did not measure it. %s, in every state you touched and at a phone width. "
            "Fix what is off by a few pixels by accident; leave what was decided." % (record.name(e.turn.screens[-1]), how))
