"""Asks for a finish time when the AI ends its turn while something still runs. Once for each message of the user; only Claude Code tells what runs."""
import re

WHEN = ["stop"]

TIME = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:(?:-|to|ila)\s*\d+\s*)?(?:min(?:ute)?s?|h|hours?|hrs?|sec(?:ond)?s?|days?|saat|dakika|dk|saniye|gün)\w*\b|\b\d\d?[:.]\d\d\b"
    r"|\b(?:a|one|(?:a )?couple of|(?:a )?few|half an?|an) (?:minutes?|hours?|seconds?)\b|\bbir(?:kaç)? (?:dakika|saat)|\byarım saat|\btomorrow|\byarın",
    re.I)


def check(e):
    if not e.raw.get("background_tasks") or TIME.search(e.text) or not e.turn.prompt or "?" in e.text[-300:] or e.state.get("asked") == e.turn.prompt[:80]:
        return None
    e.state["asked"] = e.turn.prompt[:80]
    return ("Something still runs in the background and the user cannot see how long it will take. Say in one line what is running and when you expect "
            "it to be done, judged by how far it is now. If you cannot tell, say that.")
