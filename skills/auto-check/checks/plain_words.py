"""Finds words that make a text look machine-made, in the answer and in the changed files that people read.

Only what can be found by searching. Whether a text is clear and natural needs a reader; that is the skill language-scan.
Your own words go into ~/.auto-check/words.txt, one regular expression on each line. Reads English and Turkish.
"""
import re

import auto_record as record

WHEN = ["stop"]

READ_BY_PEOPLE = (r"(?i)(?:\.html?$|readme[^/]*\.md$|/(?:locales?|i18n|l10n|lang)/[^/]+$|\.(?:po|arb|strings)$|"
                  r"/(?:posts?|copy|captions?|mails?)/[^/]+\.(?:md|txt)$)")
DASH = chr(0x2014)
WORDS = [
    r"\bdelv(?:e|es|ing)\b", r"\bseamless(?:ly)?\b", r"\beffortless(?:ly)?\b", r"\belevate your\b", r"\bunleash\b", r"\bunlock the\b",
    r"\bsupercharge\b", r"\bgame[- ]chang(?:er|ing)\b", r"\bcutting[- ]edge\b", r"\brevolutioni[sz]e\b", r"\btapestry\b", r"\btestament to\b",
    r"\bin today['’]s fast[- ]paced\b", r"\bin the ever[- ]evolving\b", r"\bin the realm of\b", r"\bit['’]s not just\b[^.\n]{0,60}\bit['’]s\b",
    r"\bto the next level\b", r"\blook no further\b", r"\bwhether you['’]re an? [^.\n]{0,50} or an? ", r"\bgreat question\b",
    r"\byou['’]re absolutely right\b", r"\bi hope this helps\b", r"\brobust and scalable\b",
    r"\bsorunsuz (?:bir )?(?:şekilde|deneyim)", r"\bbir üst seviyeye\b", r"\bçığır aç\w+", r"\byeniden tanımla(?:yan|yın|yor)\b",
    r"\bgünümüzün hızl[ıa]\w*", r"\bumarım yardımcı ol\w+", r"\bkapıları(?:nı)? arala\w*",
    r"\bsadece bir [^.\n]{0,40} değil,? aynı zamanda\b"]


def hits(text, words):
    quoted = r"```.*?```|`[^`\n]*`|«[^»\n]*»|\"[^\"\n]*\"|“[^”\n]*”"
    text = re.sub(quoted, " ", text, flags=re.S)
    found = [m.group(0).strip() for m in (re.search(w, text, re.I) for w in words) if m]
    return (["a long dash"] if DASH in text else []) + ["«%s»" % x for x in found]


def visible(text):
    """What a reader sees of a page."""
    return re.sub(r"(?s)<(script|style)\b.*?</\1>|<!--.*?-->|<[^>]+>", " ", text)


def check(e):
    own = e.home / "words.txt"
    words = WORDS + ([w for w in map(str.strip, own.read_text(encoding="utf-8-sig").splitlines()) if w and w[0] != "#"] if own.exists() else [])
    found = {}
    for where, text in [("your answer", "" if e.scripted else e.text), *([] if e.busy else [(record.name(p), visible(t)) for p, t in e.turn.added(READ_BY_PEOPLE)])]:
        for hit in hits(text, words):
            if hit != "a long dash" or e.config.get("long_dash") != "fine":
                found.setdefault(where, [])
                found[where] += [hit] if hit not in found[where] else []
    if not found:
        return None
    return "These words read as machine-made: %s. Say it plainly. Correct the files%s" % (
        "; ".join("%s (%s)" % (where, ", ".join(h[:5])) for where, h in list(found.items())[:5]),
        " and your answer." if e.ai == "codex" else "; for your answer the corrected sentence is enough.")
