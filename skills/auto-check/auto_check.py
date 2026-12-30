"""One program that every AI tool calls at five moments: at the start, with each message of the user,
before and after a tool, and at the end of a turn.

    python auto_check.py <claude|codex|cursor|gemini|antigravity|opencode>      (the tool sends the event on standard input)
    python auto_check.py --report [days]      how often each check stepped in, and why it exists

It turns the event into one common form, runs only the checks that belong to that moment and answers in the way that tool understands.
Checks are small files: checks/*.py here and ~/.auto-check/checks/*.py (yours). A check has WHEN, a list of moments, and check(e), which
returns None or the text the AI gets back. Hook scripts you already have can be listed in ~/.auto-check/config.json under "scripts".
Between the message and the end it keeps a record of the turn, which the checks read as e.turn (see auto_record.py).
At the end of a turn the AI is sent back once at most, with everything that was found in one list.
A check that crashes is written to the log and never stops the AI.
"""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import runpy
import sys
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import auto_record as record  # noqa: E402

HOME = Path(os.environ.get("AUTO_CHECK_HOME") or Path.home() / ".auto-check")
MOMENTS = {"PreToolUse": "before_tool", "BeforeTool": "before_tool", "PostToolUse": "after_tool", "AfterTool": "after_tool",
           "Stop": "stop", "AfterAgent": "stop", "SessionStart": "start", "UserPromptSubmit": "prompt", "BeforeAgent": "prompt", "PreInvocation": "prompt", "StopFailure": "stop_failure"}
EDITS = {"edit", "write", "notebookedit", "multiedit", "apply_patch", "write_file", "create_file", "replace", "edit_file", "patch"}
AGENTS = {"agent", "task", "spawn_agent", "invoke_subagent"}
SHELLS = {"bash", "powershell", "run_shell_command", "run_command", "shell", "monitor"}
LOOKS = re.compile(r"browser|chrome|computer|screenshot|figma|view_image", re.I)
PICTURE = re.compile(r"\.(?:png|jpe?g|webp|gif)$", re.I)
NOTHING_SAID = re.compile(r"\s*(?:no response requested|you['’]ve hit your|api error)", re.I)
STOPPED = re.compile(r"\W*(?:stopped|stopping|paused|durdum|durdurdum|duruyorum)\b", re.I)
PATCHED = re.compile(r"^\*\*\* (?:Add|Update) File: (.+)$", re.M)


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name("%s.%d.part" % (path.name, os.getpid()))
    part.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(part, path)


def log(**row):
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        with open(HOME / "log.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), **row}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def last_words(path):
    """The last message of the AI in an Antigravity chat record, which does not come with the event."""
    try:
        with open(os.path.expanduser(path), "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 2_000_000))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("source") == "MODEL" and d.get("type") == "PLANNER_RESPONSE" and d.get("content"):
            return d["content"]
        if d.get("type") == "USER_INPUT":
            break
    return ""


def scripted(ai, raw):
    """Whether a program started this run. It gets only the last message, so a send-back must not replace the answer."""
    if os.environ.get("AUTO_CHECK_SCRIPTED") or ai == "claude" and os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return True
    if ai != "codex" or not raw.get("transcript_path"):
        return False
    try:
        with open(raw["transcript_path"], encoding="utf-8", errors="replace") as f:
            return '"source":"exec"' in f.readline(4000)
    except OSError:
        return False


def cursor_event(raw):
    """Cursor sends the reply separately from stop. Pair them by conversation and generation."""
    import hashlib

    event = raw.get("hook_event_name")
    conversation = raw.get("conversation_id") or raw.get("session_id")
    generation = raw.get("generation_id")
    data = dict(raw, session_id=conversation, cwd=raw.get("cwd") or (raw.get("workspace_roots") or [""])[0])
    data["hook_event_name"] = {"beforeSubmitPrompt": "UserPromptSubmit", "preToolUse": "PreToolUse"}.get(event, "")
    if not conversation or not generation or event not in ("stop", "afterAgentResponse"):
        return data
    key = hashlib.sha256(json.dumps([conversation, generation]).encode()).hexdigest()
    path = HOME / "cursor" / key
    if event == "afterAgentResponse":
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.write_text(str(raw.get("text") or ""), encoding="utf-8")
    else:
        try:
            data["last_assistant_message"] = path.read_text(encoding="utf-8")
            path.unlink()
        except FileNotFoundError:
            pass
        if raw.get("status") == "completed" and not raw.get("loop_count"):
            data["hook_event_name"] = "Stop"
    return data


def common(ai, raw):
    """The event in one form, whichever tool sent it."""
    call = raw.get("toolCall") or {}
    name = str(raw.get("tool_name") or call.get("name") or "")
    given = raw.get("tool_input") or call.get("args") or {}
    given = given if isinstance(given, dict) else {"command": given}
    command = given.get("command") or given.get("CommandLine") or ""
    command = " ".join(map(str, command)) if isinstance(command, list) else str(command)
    path = str(given.get("file_path") or given.get("notebook_path") or given.get("filePath") or given.get("Path") or given.get("TargetFile") or given.get("path") or "")
    short = name.lower()
    tool = "edit" if short in EDITS else "shell" if short in SHELLS else "look" if LOOKS.search(name) or PICTURE.search(path) else \
        "skill" if short in ("skill", "activate_skill") else "agent" if short in AGENTS else "other"
    files = PATCHED.findall(command) if short == "apply_patch" else [path] if path else []
    added = "\n".join(str(x.get(k) or "") for x in [given, *(given.get("edits") or [])] if isinstance(x, dict)
                      for k in ("new_string", "content", "new_source", "newString", "CodeContent", "file_text"))
    if short == "apply_patch":
        added = "\n".join(line[1:] for line in command.splitlines() if line.startswith("+"))
    text = raw.get("last_assistant_message") or raw.get("prompt_response") or ""
    when = MOMENTS.get(raw.get("hook_event_name") or raw.get("hookEventName") or "", "")
    if ai == "antigravity" and when == "stop":
        text = last_words(raw.get("transcriptPath") or "")
    return types.SimpleNamespace(
        ai=ai, when=when, scripted=when == "stop" and scripted(ai, raw), tool=tool, name=name, command=command if tool == "shell" else "", files=[f.strip() for f in files], text=text,
        added=added.strip(), skill=str(given.get("skill") or given.get("name") or "") if tool == "skill" else "", prompt=str(raw.get("prompt") or raw.get("lastUserInput") or ""),
        cwd=raw.get("cwd") or "", session=str(raw.get("session_id") or raw.get("conversationId") or "none"),
        again=bool(raw.get("stop_hook_active") or raw.get("continuationActive")),
        busy=bool(raw.get("background_tasks") or raw.get("session_crons") or raw.get("fullyIdle") is False), raw=raw)


def load(path):
    spec = importlib.util.spec_from_file_location("auto_check_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def claude_shape(e):
    """What a hook script written for Claude Code expects to read."""
    if e.ai == "claude":
        return e.raw
    names = {"shell": "Bash", "edit": "Edit"}
    given = {"command": e.command} if e.tool == "shell" else {"file_path": e.files[0]} if e.files else {}
    back = {v: k for k, v in (("UserPromptSubmit", "prompt"), ("PreToolUse", "before_tool"), ("PostToolUse", "after_tool"), ("Stop", "stop"), ("SessionStart", "start"))}
    return {"hook_event_name": back.get(e.when, ""), "tool_name": names.get(e.tool, e.name), "tool_input": given, "cwd": e.cwd,
            "session_id": e.session, "transcript_path": "", "last_assistant_message": e.text, "stop_hook_active": e.again, "prompt": e.prompt}


def run_script(entry, e):
    """Runs a hook script inside this program. Gives (reason to block, text to pass on, error)."""
    given = io.TextIOWrapper(io.BytesIO(json.dumps(claude_shape(e), ensure_ascii=False).encode()), encoding="utf-8")
    out, err = (io.TextIOWrapper(io.BytesIO(), encoding="utf-8", write_through=True) for _ in range(2))
    kept, path, code, crash = (sys.stdin, sys.argv, sys.path[:], set(sys.modules)), str(entry["run"]), 0, None
    sys.stdin, sys.argv = given, [path, *entry.get("args", [])]
    original = entry.get("was", {}).get("hook", {}).get("command", "")
    if not re.search(r"\s-\w*[IP]\w*\s", original):
        sys.path.insert(0, str(Path(path).parent))
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                runpy.run_path(path, run_name="__main__")
            except SystemExit as stop:
                code = stop.code if isinstance(stop.code, int) else 0 if stop.code is None else 1
            except BaseException as problem:
                crash = "%s: %s" % (type(problem).__name__, problem)
    finally:
        sys.stdin, sys.argv, sys.path[:] = kept[0], kept[1], kept[2]
        for name in set(sys.modules) - kept[3]:  # two scripts may each have a module called "paths"
            if str(getattr(sys.modules[name], "__file__", None) or "").startswith(str(Path(path).parent)):
                del sys.modules[name]
    said, wrong = (s.buffer.getvalue().decode("utf-8", "replace").strip() for s in (out, err))
    if crash or code not in (0, 2):
        return None, "", crash or wrong or "ended with code %s" % code
    if code == 2:
        return wrong or "Stopped by %s" % Path(path).name, "", None
    try:
        answer = json.loads(said)
        special = answer.get("hookSpecificOutput") or {}
        if answer.get("decision") in ("block", "deny") or special.get("permissionDecision") == "deny":
            return answer.get("reason") or special.get("permissionDecisionReason") or "Stopped by %s" % Path(path).name, "", None
    except (ValueError, AttributeError):
        pass
    return None, said, None


def wanted(entry, e):
    return (entry.get("when") == e.when and e.ai in entry.get("ai", [e.ai]) and
            (not entry.get("tools") or re.fullmatch(entry["tools"], claude_shape(e).get("tool_name") or "")))


def look(e):
    """Runs what belongs to this moment. Gives the reasons to block with the name of their check, texts to pass on and errors."""
    e.config = read_json(HOME / "config.json", {})
    reasons, texts, errors = [], [], []
    for entry in e.config.get("scripts", []):
        if wanted(entry, e):
            reason, said, error = run_script(entry, e)
            reasons += [(Path(entry["run"]).name, reason)] if reason else []
            texts += [said] if said else []
            errors += ["%s: %s" % (entry["run"], error)] if error else []
    place = HOME / "state" / ("%s-%s.json" % (e.ai, hashlib.sha1(e.session.encode()).hexdigest()[:16]))
    place.parent.mkdir(parents=True, exist_ok=True)
    # Hold one chat's lock from reading its state through saving it. Closing releases it.
    lock = place.with_suffix(".lock")
    with lock.open("a+b") as f:
        lock.touch()
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        return checks(e, place, reasons, texts, errors)


def checks(e, place, reasons, texts, errors):
    notes = place.with_suffix(".jsonl")
    if e.when == "prompt" and e.ai == "antigravity" and record.Turn(notes, e).prompt == e.prompt[:4000]:
        return reasons, texts, errors  # it asks before each call of the model, not only once for each message
    if e.when in ("prompt", "before_tool"):
        record.write(notes, e)
    if e.when == "stop" and (e.again or STOPPED.match(e.text) or NOTHING_SAID.match(e.text)):  # sent back already, told to stop, or no answer at all
        record.close(notes, e)
        return reasons, texts, errors
    e.home, e.turn = HOME, record.Turn(notes, e) if e.when in ("prompt", "stop", "before_tool") else None
    states = read_json(place, {})
    before = json.dumps(states, sort_keys=True)
    for path in sorted([*(HERE / "checks").glob("*.py"), *(HOME / "checks").glob("*.py")], key=lambda p: p.name):
        if path.stem in e.config.get("off", []):
            continue
        try:
            module = load(path)
            if e.when in module.WHEN:
                e.state = states.setdefault(path.stem, {})
                reason = module.check(e)
                if reason:
                    if e.when in ("prompt", "start"):
                        texts.append(reason)
                        log(ai=e.ai, when=e.when, by=path.stem, added=True)
                    else:
                        reasons.append((path.stem, reason))
        except Exception as problem:
            errors.append("%s: %s: %s" % (path.name, type(problem).__name__, problem))
    states = {k: v for k, v in states.items() if v}
    if json.dumps(states, sort_keys=True) != before:
        write_json(place, states)
    elif states and e.when == "prompt":
        place.touch()
    if e.when == "stop" and not reasons and e.turn.finished:
        record.close(notes, e)
    if e.when == "stop" and (HOME / "state").exists():
        for old in (HOME / "state").iterdir():
            with contextlib.suppress(OSError):
                if time.time() - old.stat().st_mtime > 7 * 86400:
                    old.unlink()
    return reasons, texts, errors


def joined(texts, event=None):
    """What several hook scripts gave back, as one answer. Two JSON answers one after another would be no JSON.

    At the moments where plain text is meant for the AI, event names the moment, and that text joins the context."""
    answers, plain = [], []
    for text in texts:
        try:
            found = json.loads(text)
        except ValueError:
            found = None
        answers.append(found) if isinstance(found, dict) else plain.append(text)
    if len(texts) < 2 or not answers:
        return ("\n\n" if event else "\n").join(texts)
    special_of = lambda one: one["hookSpecificOutput"] if isinstance(one.get("hookSpecificOutput"), dict) else {}
    answers.sort(key=lambda one: special_of(one).get("permissionDecision") != "ask")  # one script that wants the user asked wins over one that allows
    out, special = {}, {}
    for one in answers:
        more = special_of(one)
        added = "\n".join(str(x) for x in (special.get("additionalContext"), more.get("additionalContext")) if x)
        special = {**more, **special, **({"additionalContext": added} if added else {})}
        note = "\n".join(str(x) for x in (out.get("systemMessage"), one.get("systemMessage")) if x)
        out = {**one, **out, **({"systemMessage": note} if note else {})}
    if plain and event:
        special = {"hookEventName": event, **special, "additionalContext": "\n\n".join([*filter(None, [special.get("additionalContext")]), *plain])}
    elif plain:
        out["systemMessage"] = "\n".join([*filter(None, [out.get("systemMessage")]), *plain])
    return json.dumps({**out, **({"hookSpecificOutput": special} if special else {})}, ensure_ascii=False)


def answer(ai, when, reasons, texts, errors, whole=False):
    """Speaks the language of the tool. Gives (standard output, standard error, exit code)."""
    reason = "\n".join(reasons)
    if len(reasons) > 1:
        first, last = ("Before you end this turn:", "" if whole else "\nDo all of it, then add only what is new in a few lines.") if when == "stop" else ("This was not run:", "")
        reason = first + "".join("\n%d. %s" % (i, r) for i, r in enumerate(reasons, 1)) + last
    if whole and reasons:
        reason += "\nOnly your last message reaches the reader. When this is done, write your complete answer again, not only what changed."
    if ai == "cursor":
        reply = {}
        if when == "prompt":
            reply = {"continue": True}
        elif when == "before_tool":
            reply = {"permission": "deny", "agent_message": reason, "user_message": reason} if reason else {"permission": "allow"}
        elif when == "stop" and reason:
            reply = {"followup_message": reason}
        return json.dumps(reply, ensure_ascii=False), "", 0
    if when == "prompt" and texts:  # the user's message is never blocked, only added to
        said = "\n\n".join(texts)
        if ai == "gemini":
            return json.dumps({"hookSpecificOutput": {"hookEventName": "BeforeAgent", "additionalContext": said}}, ensure_ascii=False), "", 0
        if ai == "opencode":
            return json.dumps({"reason": None, "add": said}, ensure_ascii=False), "", 0
        if ai == "antigravity":
            return json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": said}}]}, ensure_ascii=False), "", 0
        return joined(texts, "UserPromptSubmit") if len(texts) > 1 else said, "", 0
    if ai == "antigravity":
        if reason and when in ("before_tool", "stop"):
            return json.dumps({"decision": "deny" if when == "before_tool" else "continue", "reason": reason}, ensure_ascii=False), "", 0
        return "{}", "", 0
    if ai == "opencode":
        return json.dumps({"reason": reason or None}, ensure_ascii=False), "", 0
    if reason and when == "stop":
        return json.dumps({"decision": "deny" if ai == "gemini" else "block", "reason": reason}, ensure_ascii=False), "", 0
    if reason:
        return "", reason, 2
    if errors and ai == "claude":
        return "", "auto-check: " + "; ".join(errors), 1
    return joined(texts, "SessionStart" if when == "start" else None), "", 0


def report(days):
    """How often each check stepped in, the loudest first, and why it exists: the first line of its file."""
    since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - days * 86400))
    times, last, errors = {}, {}, 0
    try:
        rows = (HOME / "log.jsonl").open(encoding="utf-8", errors="replace")
    except OSError:
        rows = io.StringIO()
    with rows:
        for row in rows:
            try:
                row = json.loads(row)
            except ValueError:
                continue
            if row.get("time", "") < since:
                continue
            if "sent_back" in row or row.get("added"):
                by = row.get("by") or "(from before checks were named)"
                times[by] = times.get(by, 0) + 1
                last[by] = row.get("sent_back") or "added instructions"
            errors += "error" in row
    why = {}
    for path in [*(HERE / "checks").glob("*.py"), *(HOME / "checks").glob("*.py")]:
        try:
            why[path.stem] = (ast.get_docstring(ast.parse(path.read_text(encoding="utf-8-sig"))) or "NO REASON GIVEN: write one, or drop the check").splitlines()[0]
        except (OSError, SyntaxError) as problem:
            why[path.stem] = "cannot be read: %s" % problem
    lines = ["Checks that stepped in during the last %d days, the loudest first:" % days]
    for by, n in sorted(times.items(), key=lambda x: -x[1]):
        lines += ["%5d  %s%s" % (n, by, "" if by.startswith("(") else ": " + why.get(by, "one of your own scripts")), "       last: %s" % " ".join(last[by].split())[:140]]
    quiet = sorted(set(why) - set(times))
    lines += ["    0  %s: %s" % (by, why[by]) for by in quiet]
    return "\n".join([*lines, "Errors in checks: %d" % errors])


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ai = sys.argv[1] if len(sys.argv) > 1 else "claude"
    if ai == "--report":
        print(report(int(sys.argv[2]) if len(sys.argv) > 2 else 30))
        return 0
    try:
        raw = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        e = common(ai, cursor_event(raw) if ai == "cursor" else raw)
        reasons, texts, errors = look(e) if e.when else ([], [], [])
    except Exception as problem:  # never stand in the way because of a mistake in here
        log(ai=ai, error="%s: %s" % (type(problem).__name__, problem))
        print("{}" if ai in ("antigravity", "opencode", "cursor") else "", end="")
        return 0
    for by, r in reasons:
        log(ai=ai, when=e.when, session=e.session, folder=e.cwd, by=by, sent_back=r[:300])
    for r in errors:
        log(ai=ai, when=e.when, error=r[:500])
    out, err, code = answer(ai, e.when, [r for _, r in reasons], texts, errors, e.scripted or ai == "codex" and e.when == "stop")  # the Codex app folds the earlier answer away
    print(out, end="")
    print(err, end="", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
