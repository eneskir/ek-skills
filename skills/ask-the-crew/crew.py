"""Ask every AI tool installed on this computer the same question at the same time.

  python crew.py <question.md> [--swap] [--only NAME] [--without NAME] [--limit SECONDS]
  python crew.py --list

--swap: the question has one line "X: ..." and one line "Y: ..."; everyone is asked again with the two exchanged.
The answers are printed and saved beside the question as <question>-<who>-<round>.md.

Ideas only: everyone runs in an empty folder, with the tool's own permissions closed. The question goes to the
companies behind the tools, so keep personal data, secrets and client names out of it.

.crew.json in the user's folder is optional: {"programs": {"codex": "<full path>"}, "models": {"claude": "haiku"},
"away": {"codex": "2027-01-31"}}. Someone who is away is left out until that day, for example while a limit is full.
"""
import argparse
import contextlib
import datetime
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SETTINGS = Path.home() / ".crew.json"  # an update replaces this folder, so nothing of the user's is kept in it
PROGRAM = {"claude": "claude", "codex": "codex", "gemini": "agy", "deepseek": "opencode", "hy4": "opencode"}
MODEL = {"gemini": "gemini-helium-medium", "deepseek": "opencode/deepseek-v4.1-flash-free", "hy4": "opencode/hy4-flash-free"}
MAX_ARGUMENT = 28000  # a Windows command line ends at 32,767 characters
ANTIGRAVITY = {"permissions": {"allow": [], "ask": [], "deny": ["read_file(*)", "write_file(*)", "command(*)", "read_url(*)",
                                                             "execute_url(*)", "download_url(*)", "mcp(*)"]},
               "toolPermission": "strict", "enableTerminalSandbox": True}
# "ask" is refused by itself, as nobody is there to say yes. With "deny" the free models answer "Free usage limit reached".
OPENCODE = {"share": "disabled", "update": "disable",
            "permissions": [{"action": "*", "resource": "*", "effect": "ask"}]}


def claude(program, model, question, empty):
    # Without --safe-mode it reads the user's own CLAUDE.md, and the answer is no longer an outside view.
    return [program, "-p", "--safe-mode", "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
            "--no-session-persistence", *(["--model", model] if model else [])], question, {}


def codex(program, model, question, empty):
    # Read-only still lets it read every file of the user.
    closed = [part for name in ("apps", "shell_tool", "unified_exec", "view_image") for part in ("-c", f"features.{name}=false")]
    return [program, "exec", "-s", "read-only", "-c", "approval_policy=never", *closed, "-c", 'web_search="disabled"', "--ignore-user-config",
            "--ephemeral", "--skip-git-repo-check", *(["-m", model] if model else []), "-"], question, {}


def antigravity(program, model, question, empty):
    skills = Path.home() / ".agents" / "skills"  # it would load them, and takes exact names only
    (empty / ".agents").mkdir()
    (empty / ".agents" / "skills.json").write_text(json.dumps(
        {"entries": [], "exclude": sorted(d.name for d in skills.iterdir()) if skills.is_dir() else []}), encoding="utf-8")
    return [program, "--settings", json.dumps(ANTIGRAVITY), "--sandbox", "--disable-slash-commands", "--model", model,
            "-p", question], "", {}


def opencode(program, model, question, empty):
    (empty / "settings").mkdir()
    (empty / "settings" / "opencode.json").write_text(json.dumps(OPENCODE), encoding="utf-8")
    return [program, "run", "--standalone", "-m", model, question], "", {
        "OPENCODE_CONFIG_DIR": str(empty / "settings"), "OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_CLAUDE_CODE": "1",
        "OPENCODE_DISABLE_CLAUDE_CODE_PROMPT": "1", "OPENCODE_DISABLE_CLAUDE_CODE_SKILLS": "1"}


ASK = {"claude": claude, "codex": codex, "gemini": antigravity, "deepseek": opencode, "hy4": opencode}
IN_ARGUMENT = (antigravity, opencode)  # they take the question on the command line, the others on standard input


def settings():
    try:
        given = json.loads(SETTINGS.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        sys.exit(f"{SETTINGS.name}: {error}")
    if not isinstance(given, dict) or not all(isinstance(part, dict) and all(isinstance(value, str) for value in part.values())
                                              for part in given.values()):
        sys.exit(f'{SETTINGS.name}: write every part as {{"name": "text"}}')
    unknown = {name for part in given.values() for name in part} - set(ASK) | set(given) - {"programs", "models", "away"}
    if unknown:
        sys.exit(f"{SETTINGS.name}: unknown name {', '.join(sorted(unknown))}")
    for who, day in given.get("away", {}).items():
        try:
            datetime.date.fromisoformat(day)
        except ValueError:
            sys.exit(f"{SETTINGS.name}: write the day {who} is back as 2027-01-31, not {day}")
    return given


def find(name):
    """The full path of a program on PATH. shutil.which also takes one from the current folder, which may be a stranger's project."""
    for folder in filter(os.path.isabs, os.get_exec_path()):
        for ending in os.environ.get("PATHEXT", ".EXE").lower().split(";") if os.name == "nt" else [""]:
            program = os.path.join(folder, name + ending)
            if os.path.isfile(program) and os.access(program, os.X_OK):
                return program
    return None


def crew(given, only=(), without=(), today=None):
    """({who: program}, [why someone is left out])."""
    today = today or datetime.date.today()
    asked, left = {}, []
    for who in ASK:
        if (only and who not in only) or who in without:
            continue
        away = given.get("away", {}).get(who)
        program = given.get("programs", {}).get(who) or find(PROGRAM[who])
        if away and datetime.date.fromisoformat(away) > today and not only:
            left.append(f"{who}: away until {away}")
        elif not program or not Path(program).is_file():
            left.append(f"{who}: {PROGRAM[who]} not found")
        elif ASK[who] in IN_ARGUMENT and Path(program).suffix.lower() in (".cmd", ".bat"):
            # cmd.exe would run what stands behind a & in the question.
            left.append(f"{who}: {program} is a batch file; name the real program in {SETTINGS.name}")
        else:
            asked[who] = program
    return asked, left


def stop(run):
    """End the tool and everything it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(run.pid)], capture_output=True)
    else:
        os.killpg(run.pid, signal.SIGKILL)


def written(file):
    file.seek(0)
    return re.sub(r"\x1b\[[0-9;]*m", "", file.read().decode("utf-8", "replace")).replace("\r\n", "\n").strip()


def ask(who, program, model, question, limit, pictures=()):
    """(answer, None) or (None, why there is none)."""
    if ASK[who] in IN_ARGUMENT:
        if len(question) > MAX_ARGUMENT:
            return None, f"the question is over {MAX_ARGUMENT} characters"
        if question.startswith("-"):
            question = "\n" + question  # or it is taken for an option
    # Files and not pipes: with a pipe, a tool that never reads its question or leaves a helper running outlasts the limit.
    with (empty_folder() as folder, tempfile.TemporaryFile() as asked,
          tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err):
        command, typed, more = ASK[who](program, model, question, Path(folder))
        if pictures:
            if who != "codex":
                return None, "give this judge the pictures by hand"
            command[-1:-1] = [part for picture in pictures for part in ("-i", str(picture.resolve()))]
        asked.write(typed.encode("utf-8"))
        asked.seek(0)
        try:
            run = subprocess.Popen(command, cwd=folder, env={**os.environ, **more}, stdin=asked, stdout=out, stderr=err,
                                   start_new_session=os.name != "nt")
        except OSError as error:
            return None, str(error)
        try:
            run.wait(limit)
        except subprocess.TimeoutExpired:
            stop(run)
            run.wait()
            return None, f"no answer in {limit} s"
        said, problem = written(out), written(err)
    if run.returncode or not said:
        return None, f"exit {run.returncode}: {(problem or said)[-400:] or 'it said nothing'}"
    return said, None


@contextlib.contextmanager
def empty_folder():
    """Goes away afterwards, or stays if a helper left behind still sits in it: Python 3.10 then loses the answer
    in spite of ignore_cleanup_errors."""
    folder = tempfile.mkdtemp(prefix="crew-")
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def exchanged(text):
    x, y = (re.findall(rf"(?m)^{letter}: (.+)$", text) for letter in "XY")
    if len(x) != 1 or len(y) != 1:
        sys.exit("--swap needs exactly one line 'X: ...' and one line 'Y: ...' in the question")
    text = re.sub(r"(?m)^X: .+$", lambda _: f"X: {y[0]}", text)
    return re.sub(r"(?m)^Y: .+$", lambda _: f"Y: {x[0]}", text)


def vote(answer, turn):
    """X or Y as the first question names them, or None. The last one counts, and a repeated "X or Y" is no vote."""
    # Without the colon, "Y is the clear winner. X could" would be a vote for X.
    said = re.findall(r"\bWINNER\W*:(.*)", answer or "", re.I)
    found = said and re.match(r"\W*([XY])\b(?!\W*(?:/|&|\bor\b|\band\b)\W*[XY]\b)(?!\W+or\b)", said[-1], re.I)
    if not found:
        return None
    letter = found[1].upper()
    return letter if turn == 1 else {"X": "Y", "Y": "X"}[letter]


def verdict(first, second):
    """What two votes, the second with X and Y exchanged, say together."""
    if first and second:
        return first if first == second else "undecided, it follows the order"
    return f"{first or second}, one vote only" if first or second else "no vote"


def options(parser):
    parser.add_argument("--only", action="append", default=[], choices=list(ASK))
    parser.add_argument("--without", action="append", default=[], choices=list(ASK), help="for example the one that asks")
    parser.add_argument("--limit", type=int, default=240, help="seconds to wait for an answer")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Ask every installed AI tool the same question.")
    parser.add_argument("question", type=Path, nargs="?", help="a text file; the tools see nothing else")
    parser.add_argument("--swap", action="store_true", help="ask again with the lines X: and Y: exchanged")
    options(parser)
    parser.add_argument("--list", action="store_true", help="say who would be asked, and ask nobody")
    given = parser.parse_args(argv)
    if not 0 < given.limit <= 86400:
        parser.error("--limit takes 1 to 86400 seconds")
    chosen = settings()
    asked, left = crew(chosen, given.only, given.without)
    if given.list:
        print("\n".join([*(f"{who}: {program}" for who, program in asked.items()), *left]))
        return 0
    if given.question is None:
        parser.error("name the file that holds the question")
    if not asked:
        sys.exit("nobody to ask\n" + "\n".join(left))
    try:
        text = given.question.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        sys.exit(f"{given.question}: save the question as UTF-8 text")
    except OSError as error:
        sys.exit(str(error))
    rounds = {1: text, **({2: exchanged(text)} if given.swap else {})}
    models = {**MODEL, **chosen.get("models", {})}
    jobs = [(who, turn) for who in asked for turn in rounds]
    with ThreadPoolExecutor(len(jobs)) as pool:
        done = list(pool.map(lambda job: ask(job[0], asked[job[0]], models.get(job[0]), rounds[job[1]], given.limit), jobs))
    votes = {}
    for (who, turn), (answer, problem) in zip(jobs, done):
        print(f"\n== {who}, round {turn}{' (X and Y exchanged)' if turn == 2 else ''}\n{answer or 'NO ANSWER: ' + problem}")
        votes.setdefault(who, []).append(vote(answer, turn))
        kept = given.question.with_name(f"{given.question.stem}-{who}-{turn}.md")
        if answer or kept.exists():  # an answer from an earlier run would pass for this one
            try:
                kept.write_text((answer or "NO ANSWER: " + problem) + "\n", encoding="utf-8")
            except OSError as error:
                print(f"NOT SAVED: {error}")
    if given.swap:
        print("\n== Votes, with X and Y as in the first round")
        for who, pair in votes.items():
            print(f"{who}: {verdict(*pair)}")
    if left:
        print("\n== Not asked\n" + "\n".join(left))
    return 0 if any(answer for answer, _ in done) else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
