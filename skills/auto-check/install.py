"""Connects auto_check.py to the AI tools on this computer, or disconnects it.

    python install.py                  shows what it would change, changes nothing
    python install.py --write          connects every tool it finds
    python install.py codex --write    only this one
    python install.py claude --adopt --write    also moves the hook scripts already in Claude Code's settings into auto-check
    python install.py --skills --write          also gives every tool it finds the skills of this list that it does not have yet
    python install.py --remove --write          disconnects, and gives adopted scripts back; the skills stay

The program is copied to ~/.auto-check/app, so this folder may go afterwards. Run it again after an update. The first backup of each existing JSON
settings file is kept beside it with the ending .before-auto-check.
"""
import argparse
import ctypes
import json
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
USER = Path(os.environ.get("AUTO_CHECK_USER") or Path.home())
HOME = Path(os.environ.get("AUTO_CHECK_HOME") or USER / ".auto-check")
APP = HOME / "app"
OURS = "/.auto-check/app/auto_check.py"
LOOKING = "Bash|PowerShell|Monitor|Edit|MultiEdit|Write|NotebookEdit|Skill|Agent|Task|mcp__.*(?:[Bb]rowser|chrome|computer).*|SendUserFile|mcp__.*(?:_post|upload|publish|send_message|create_draft).*"
MOMENTS = {"SessionStart": "start", "UserPromptSubmit": "prompt", "PreToolUse": "before_tool", "PostToolUse": "after_tool", "Stop": "stop", "StopFailure": "stop_failure"}


def slashes(path):
    return str(path).replace("\\", "/")


def without_spaces(path):
    """The short Windows name of a program such as C:/PROGRA~1/..., as quotes are read differently by every shell."""
    short = ctypes.create_unicode_buffer(1000)
    if " " in path and ctypes.windll.kernel32.GetShortPathNameW(path, short, 1000):
        return slashes(short.value)
    return path


def python_for(ai):
    """The Python that a tool other than Claude Code starts on Windows: with its full path, as cmd takes a python.exe in the open project first. None when
    every full path has a space in it, as quotes are read differently by every shell."""
    own = without_spaces(slashes(getattr(sys, "_base_executable", None) or sys.executable))
    launcher = slashes(Path(os.environ.get("SystemRoot") or "C:/Windows") / "py.exe")
    return own if " " not in own else launcher if " " not in launcher and Path(launcher).exists() else None


def command(ai):
    program = slashes(APP / "auto_check.py")
    own = python_for(ai) if os.name == "nt" and ai != "claude" else None  # Claude Code uses bash, which does not look into the open folder
    if own:
        return '%s -I -X utf8 %s %s' % (own, '"%s"' % program if " " in program else program, ai)
    python = "python" if os.name == "nt" and shutil.which("python") else "python3" if shutil.which("python3") else slashes(sys.executable)
    return '%s -I -X utf8 %s %s' % (python, '"%s"' % program if " " in program else program, ai)


def tools():
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or USER / ".claude")
    codex = Path(os.environ.get("CODEX_HOME") or USER / ".codex")
    gemini = USER / ".gemini"
    code = Path(os.environ.get("OPENCODE_CONFIG_DIR") or USER / ".config/opencode")
    return {"claude": (claude, claude / "settings.json"), "codex": (codex, codex / "hooks.json"),
            "cursor": (USER / ".cursor", USER / ".cursor/hooks.json"),
            "gemini": (gemini / "settings.json", gemini / "settings.json"),
            "antigravity": (gemini / "antigravity-cli", gemini / "config/hooks.json"),
            "opencode": (code, code / "plugins/auto-check/index.js")}


def load(path):
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8-sig")
    return json.loads(text) if text.strip() else {}


def is_ours(handler):
    line = slashes(handler.get("command", ""))
    return any(re.search(re.escape(path) + r'(?=["\s]|$)', line) for path in (OURS, slashes(APP / "auto_check.py")))


def without_ours(hooks):
    out = {}
    for event, groups in hooks.items():
        kept = []
        for g in groups:
            rest = [h for h in g.get("hooks", []) if not is_ours(h)]
            if rest:
                kept.append({**g, "hooks": rest})
        if kept:
            out[event] = kept
    return out


def split(line):
    """The script and its arguments in «python -I path.py --flag»; None when it is anything else. A path that depends on the open folder stays where it is."""
    m = re.fullmatch(r'\s*(?:"[^"]*python[\w.]*"|\S*python[\w.]*|py)\s+((?:-\w+(?:\s+utf8)?\s+)*)("[^"]+\.py"|\S+\.py)((?:\s+[-\w./:=]+)*)\s*', line, re.I)
    return (m[2].strip('"'), m[3].split()) if m and Path(m[2].strip('"')).is_absolute() and Path(m[2].strip('"')).exists() else None


def adopt(hooks, config):
    """Moves plain Python hook scripts from Claude Code's settings into auto-check's own list."""
    left, taken = {}, []
    for event, groups in hooks.items():
        for group_index, g in enumerate(groups):
            start = len(taken)
            if event not in ("PreToolUse", "PostToolUse") and g.get("matcher") not in (None, "", "*"):
                left.setdefault(event, []).append(g)
                continue
            rest = []
            for index, h in enumerate(g.get("hooks", [])):
                found = split(h.get("command", "")) if event in MOMENTS and set(h) <= {"type", "command", "timeout"} else None
                if found:
                    entry = {"when": MOMENTS[event], "run": found[0], "ai": ["claude"], "was": {"event": event, "matcher": g.get("matcher"), "hook": h}}
                    entry["was"].update(group=group_index, index=index, meta={k: v for k, v in g.items() if k != "hooks"})
                    if found[1]:
                        entry["args"] = found[1]
                    if g.get("matcher") not in (None, "", "*"):
                        entry["tools"] = g["matcher"]
                    taken.append(entry)
                else:
                    rest.append(h)
            if not rest and len(taken) > start:
                taken[start]["was"]["whole"] = True
            if rest:
                left.setdefault(event, []).append({**g, "hooks": rest})
    def same(s):
        return s["when"], s["run"], s.get("args"), s.get("tools")

    scripts = config.setdefault("scripts", [])
    known = [s for s in scripts if "claude" in s.get("ai", ["claude"])]
    for entry in taken:
        existing = next((s for s in known if same(s) == same(entry)), None)
        if existing is None:
            scripts.append(entry)
        elif "was" not in existing:
            existing.update(was=entry["was"], keep=True)
    return left


def give_back(hooks, config):
    def position(s):
        was = s.get("was", {})
        return was.get("group", -1), was.get("index", -1)
    for s in sorted(config.get("scripts", []), key=position):
        was = s.get("was")
        if was:
            groups = hooks.setdefault(was["event"], [])
            if "group" in was:
                pos = was["group"]
                meta = was["meta"]
                if was.get("whole") or pos >= len(groups) or {k: v for k, v in groups[pos].items() if k != "hooks"} != meta:
                    groups.insert(pos, {**meta, "hooks": []})
                groups[min(pos, len(groups) - 1)]["hooks"].insert(was["index"], was["hook"])
            else:  # installations made before group positions were recorded
                group = {"hooks": [was["hook"]]}
                groups.append({"matcher": was["matcher"], **group} if was["matcher"] is not None else group)
            if s.pop("keep", False):
                del s["was"]
    config["scripts"] = [s for s in config.get("scripts", []) if "was" not in s]
    return hooks


def with_ours(ai, hooks, config):
    """Adds one entry for each moment that has something to do."""
    run = {"type": "command", "command": command(ai), "timeout": 60000 if ai == "gemini" else 60}
    if ai == "gemini":
        hooks.setdefault("BeforeTool", []).append({"matcher": "run_shell_command|write_file|replace|activate_skill|.*browser.*|.*(?:_post|upload|publish|send_message|create_draft).*", "hooks": [run]})
        hooks.setdefault("BeforeAgent", []).append({"hooks": [run]})
        hooks.setdefault("AfterAgent", []).append({"hooks": [run]})
        return hooks
    looking = LOOKING if ai == "claude" else "Bash|apply_patch|view_image|spawn_agent|mcp__.*(?:browser|chrome|computer|_post|upload|publish|send_message|create_draft).*"
    scripts = [s for s in config.get("scripts", []) if ai in s.get("ai", [ai])]
    early = [s.get("tools") for s in scripts if s["when"] == "before_tool"]
    looking = "|".join([looking, *sorted(set(early) - set(looking.split("|")))]) if all(early) else "*"
    hooks.setdefault("PreToolUse", []).append({"matcher": looking, "hooks": [run]})
    for event in ("UserPromptSubmit", "Stop"):
        hooks.setdefault(event, []).append({"hooks": [run]})
    for event, moment in MOMENTS.items():
        mine = [s for s in scripts if s["when"] == moment]
        if mine and event not in ("PreToolUse", "UserPromptSubmit", "Stop"):
            group = {"hooks": [run]}
            if event == "PostToolUse" and all(s.get("tools") for s in mine):
                group = {"matcher": "|".join(sorted({s["tools"] for s in mine})), **group}
            hooks.setdefault(event, []).append(group)
    return hooks


def new_text(ai, path, config, a):
    """The file as it will be; None when nothing of it should stay."""
    if ai == "opencode":
        python = shutil.which("python") or shutil.which("python3") or sys.executable
        generated = (HERE / "opencode.js").read_text(encoding="utf-8").replace("__PYTHON__", slashes(python)).replace("__PROGRAM__", slashes(APP / "auto_check.py"))
        if path.exists() and path.read_text(encoding="utf-8") != generated:
            raise ValueError(f"Review the existing OpenCode plugin before continuing: {path}")
        return None if a.remove else generated
    data = load(path)
    if ai == "cursor":
        if data.get("version", 1) != 1:
            raise ValueError("Unsupported Cursor hooks version")
        hooks = data.setdefault("hooks", {})
        for event in ("beforeSubmitPrompt", "preToolUse", "afterAgentResponse", "stop"):
            kept = [item for item in hooks.get(event, []) if not is_ours(item)]
            if not a.remove:
                entry = {"command": command(ai)}
                if event == "stop":
                    entry["loop_limit"] = 1
                kept.append(entry)
            if kept:
                hooks[event] = kept
            else:
                hooks.pop(event, None)
        if not a.remove:
            data["version"] = 1
        elif not hooks and not set(data) - {"version", "hooks"}:
            return None
        return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if ai == "antigravity":
        run = {"type": "command", "command": command(ai), "timeout": 60}
        generated = {"PreToolUse": [{"matcher": "run_command|write_file|edit_file|invoke_subagent|browser_.*|.*(?:_post|upload|publish|send_message|create_draft).*", "hooks": [run]}],
                     "PreInvocation": [run], "Stop": [run]}
        if "auto-check" in data and data["auto-check"] != generated:
            raise ValueError(f"Review the existing Antigravity auto-check entry before continuing: {path}")
        if a.remove:
            data.pop("auto-check", None)
        else:
            data["auto-check"] = generated
    else:
        hooks = without_ours(data.get("hooks", {}))
        if ai == "claude" and a.remove:
            hooks = give_back(hooks, config)
        elif ai == "claude" and a.adopt:
            hooks = adopt(hooks, config)
        data["hooks"] = hooks if a.remove else with_ours(ai, hooks, config)
        if not data["hooks"]:
            del data["hooks"]
    if not data and a.remove and ai in ("codex", "antigravity"):
        return None
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def skill_list():
    """(name, folder) of the skills in the list that this folder came with."""
    root = HERE.parent.parent
    found = root / ".claude-plugin/marketplace.json"
    if not found.exists():
        return []
    out = []
    for p in json.loads(found.read_text(encoding="utf-8"))["plugins"]:
        if (root / p["source"] / "SKILL.md").exists():
            out.append((p["name"], root / p["source"]))
    return out


def with_others(name):
    """A skill counts as there when one that does the same job under another name is there."""
    jobs = {**load(HERE / "jobs.json"), **load(HOME / "jobs.json")}
    return [name, *jobs.get(name, {}).get("also", [])]


def left_out(folder, names):
    """What is not copied with a skill. A link may lead to any folder of this computer."""
    unwanted = shutil.ignore_patterns(".git*", "tests", "__pycache__", ".claude-plugin")(folder, names)
    return unwanted | {n for n in names if os.path.islink(os.path.join(folder, n))}


def skill_files(source):
    for parent, dirs, files in os.walk(source):
        ignored = left_out(parent, dirs + files)
        dirs[:] = [n for n in dirs if n not in ignored]
        for name in files:
            if name not in ignored:
                yield (Path(parent) / name).relative_to(source)


def add_skills(chosen, leave_out, write, repair=False):
    places = [tools()["claude"][0] / "skills"] if "claude" in chosen else []
    if set(chosen) - {"claude", "cursor"}:
        places.append(USER / ".agents/skills")
    if "cursor" in chosen:
        places.append(USER / ".cursor/skills")
    skills = [(n, s) for n, s in skill_list() if n not in leave_out]
    if not skills:
        print("Skills: run this from a copy of the whole repository, there is no list beside it.")
        return
    plan = []
    for place in places:
        missing = []
        for name, source in skills:
            dest = place / name
            if not dest.exists() and any((place / alias / "SKILL.md").exists() for alias in with_others(name)[1:]):
                continue
            if dest.resolve() != place.resolve() / name:
                print("Review linked skill separately:", dest)
                continue
            if dest.exists() and not dest.is_dir():
                raise ValueError(f"Expected a skill directory: {dest}")
            if not dest.exists():
                missing.append(name)
            for rel in skill_files(source):
                target = dest / rel
                if target.resolve() != dest.resolve() / rel:
                    raise ValueError(f"Review linked file: {target}")
                if target.is_file():
                    if target.read_bytes() != (source / rel).read_bytes():
                        print("Different file kept:", target)
                    continue
                if target.exists() or any(p.is_file() for p in target.parents):
                    raise ValueError(f"Conflicting skill path: {target}")
                if dest.exists():
                    print("Missing file:", target)
                    if not repair:
                        continue
                plan.append((source / rel, target))
        print("skills in %s: %s %s" % (slashes(place), "adding" if write else "would add", ", ".join(missing) or "none"))
    if write:
        for source, target in plan:
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            shutil.copymode(source, target)


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8", newline="\n")
    os.replace(part, path)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tools", nargs="*", metavar="tool", help="claude, codex, cursor, gemini, antigravity, opencode; none: all that are found")
    p.add_argument("--write", action="store_true")
    p.add_argument("--adopt", action="store_true")
    p.add_argument("--remove", action="store_true")
    p.add_argument("--skills", action="store_true")
    p.add_argument("--repair", action="store_true", help="add missing files to existing skills, keeping edits")
    p.add_argument("--without", nargs="+", default=[], metavar="skill", help="skills that --skills leaves out")
    a = p.parse_args(argv)
    known = tools()
    if bad := [t for t in a.tools if t not in known]:
        p.error("unknown: " + ", ".join(bad))
    chosen = a.tools or [t for t, (sign, _) in known.items() if sign.exists()]
    if not chosen:
        print("No AI tool found. Name one: " + ", ".join(known))
        return 1
    config = load(HOME / "config.json")
    plan = [(ai, known[ai][1], new_text(ai, known[ai][1], config, a)) for ai in chosen]
    if a.repair and (not a.skills or a.remove):
        p.error("--repair requires --skills and cannot be combined with --remove")
    if a.skills and not a.remove:
        add_skills(chosen, a.without, a.write, a.repair)
    if a.write and not a.remove and HERE != APP:
        fresh = APP.with_name("app.new")
        shutil.rmtree(fresh, ignore_errors=True)
        shutil.copytree(HERE, fresh, ignore=shutil.ignore_patterns("__pycache__", ".claude-plugin"))
        old = APP.with_name("app.old")
        shutil.rmtree(old, ignore_errors=True)
        if APP.exists():
            os.replace(APP, old)
        os.replace(fresh, APP)
        shutil.rmtree(old, ignore_errors=True)
    def save_config():
        save(HOME / "config.json", json.dumps(config, ensure_ascii=False, indent=2) + "\n")

    if a.write and not a.remove:
        save_config()
    for ai, path, text in plan:
        before = path.read_text(encoding="utf-8-sig") if path.exists() else None
        same = before == text or before is None and text is None
        print("%s: %s %s" % (ai, slashes(path), "already so" if same else "changed" if a.write else "would change"))
        if same or not a.write:
            if not same and ai != "opencode" and text:
                print(json.dumps({k: v for k, v in json.loads(text).items() if k in ("hooks", "auto-check")}, ensure_ascii=False, indent=2))
            continue
        if before is not None:
            kept = path.with_name(path.name + ".before-auto-check")
            if not kept.exists():
                shutil.copy2(path, kept)
        if text is None:
            path.unlink(missing_ok=True)
        else:
            save(path, text)
    if a.write and a.remove:  # last: until the scripts are back in the settings, only this file knows them
        save_config()
    if a.write and not a.remove and "codex" in chosen:
        print("Codex runs new hooks only after you trust them: in the app open Settings > Hooks, in the terminal type /hooks.")
    if os.name == "nt" and not a.remove and set(chosen) & {"codex", "cursor", "gemini", "antigravity"} and not python_for("codex"):
        print("Python is in a folder with a space in its name, so these tools start it only by its name. Do not open a project there that brings its own python.exe.")
    if a.write and not a.remove:
        print("Sign in to any tools you haven't signed in to yet. Review hook trust prompts and start new chats.")
    if not a.write:
        print("Nothing was changed. Add --write to do it.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as error:
        sys.exit(str(error))
