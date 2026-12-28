"""Asks for a trial by an AI that knows nothing when instructions for AIs were changed: a skill, AGENTS.md, CLAUDE.md or GEMINI.md."""
import auto_record as record

WHEN = ["stop"]

INSTRUCTIONS = r"(?i)(?:^|/)(?:SKILL|AGENTS|CLAUDE|GEMINI)\.md$"
TRIED = r"\b(?:claude|codex|gemini|agy|opencode)(?:\.exe)?\s+(?:-p|exec|run)\b|blind-rehearsal|ask-[\w-]+\.(?:py|ps1)"


def check(e):
    if e.busy or not e.turn.done:
        return None
    changed = list(dict.fromkeys(f for f, text in e.turn.added(INSTRUCTIONS) if len(text) > 300))
    after = e.turn.since(INSTRUCTIONS)
    if not changed or any(x["k"] == "agent" for x in after) or e.turn.did(TRIED, after):
        return None
    return ("You changed instructions for AIs (%s), and only you have read them. Give them to a fresh agent that knows nothing about this chat, "
            "with one task they are for and one they are not for, and do not tell it what you expect. Fix what it misunderstood." %
            ", ".join("/".join(record.slashes(f).split("/")[-2:]) for f in changed))
