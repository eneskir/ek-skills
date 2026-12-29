"""Asks for one second look, with proof, when the AI changed a project, calls it done and does not say what it left untried.

Reads English and Turkish. Files in temporary folders do not count; add your own with "ignore" in config.json.
"""
import re

import auto_record as record

WHEN = ["stop"]

UNTRIED = re.compile(
    r"\b(?:not|never|without|\w+n['’]t)\b.{0,40}\b(?:tried|tested|checked|opened|seen|try|test|check|open|see|measured|run|trying|testing)\b"
    r"|\buntested\b|\buntried\b"
    r"|\b(?:denemedim|denenmedi|sınamadım|sınanmadı|test etmedim|test edilmedi|bakmadım|görmedim|doğrulamadım|doğrulanmadı|ölçmedim|"
    r"deneyemedim|göremedim)\b", re.I)
EVERYTHING = re.compile(r"\b(?:nothing (?:is |was )?(?:left )?(?:untried|untested)|(?:denemediğim|sınamadığım) (?:bir şey )?(?:yok|kalmadı))", re.I)


def check(e):
    screens = e.turn.screens
    changed = screens or e.turn.code
    if e.busy or not changed or not e.turn.done:
        return None
    after = e.turn.since(record.SCREEN if screens else record.CODE)
    looked = any(x["k"] == "look" or x["k"] == "shell" and record.LOOKS.search(x["v"]) for x in after)
    tried = looked or not screens and any(x["k"] == "shell" and record.runs(x["v"]) for x in after)
    if tried and (UNTRIED.search(e.text) or EVERYTHING.search(e.text)):
        return None
    if screens:
        first = "" if tried else ", but you did not look at the screen after your last change (%s)" % record.name(changed[-1])
        how = ("Open the real result and use it as its user would: every state you touched, the smallest and the largest size, wrong input. "
               "Look at a picture of it for crooked edges, uneven gaps and unclear words, and show the user that picture as proof.")
    else:
        first = "" if tried else ", but nothing was run after your last change (%s)" % record.name(changed[-1])
        how = ("Use the real result as its user would, with real and with wrong input, not only its tests, and give the result you saw as proof. "
               "If you fixed a bug, run the same test on the version before the fix too: only a test that fails there and passes now shows that it is fixed.")
    return ("You call this done%s. %s Fix what you find, and look for the same mistake elsewhere. Then say what you tried and what you did not try. "
            "If your last changes were only notes or helper scripts, say that in one line instead." % (first, how))
