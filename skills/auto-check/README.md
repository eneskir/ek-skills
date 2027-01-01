# auto-check

Stops your AI tool at the moment it is about to make a mistake you have already corrected ten times, and sends it back to work.

A rule in an instruction file is a request. The AI reads it at the start and may forget it an hour later. auto-check is a small program that the tool itself runs when you send a message, before it changes something and before it ends its turn. It keeps a record of what the AI really did, so it does not have to believe what the AI says.

> **AI:** I made the page. I haven't opened it in a browser.
>
> **auto-check, to the AI:** You did not look at the screen after your last change (index.html). Open the real result and use it as its user would, and show the user a picture of it as proof.
>
> **AI:** I looked at it on a phone and on a wide screen. On the wide one the last word stood alone on its line; that is fixed. The button does nothing yet.

It is one program for Claude Code, Codex, Cursor, Gemini CLI, Antigravity and OpenCode 2. However many checks you add, each moment starts one process, and it runs only the checks that belong to that moment.

## The checks it comes with

| Check | When it steps in |
|---|---|
| **keep_going** | The AI announces the next step and stops, or waits for you to type "continue". |
| **try_it** | The AI calls a change done without trying it or saying what it left untried. The reminder asks for proof and a search for similar mistakes. For a bug fix, it asks the AI to show the same test failing before the fix and passing after it. It cannot verify those results. |
| **even_layout** | It changed a screen and did not measure edges, gaps and sizes. |
| **right_skill** | Your message, a command or a changed file fits a skill you have installed. The AI is told to read that skill before it starts, and is sent back if it did not. |
| **remember** | Your message touches something you decided earlier: the AI gets those lines before it answers. If you state a standing rule, it has to save it. |
| **new_rules** | After the first message, each chat gets new lines and a count of removed lines from the files below. Long updates are shortened. |
| **feature_map** | After a screen change, the project has no `FEATURES.md`, the list of what it can do, or the AI did not look at that list. |
| **skill_trial** | It added more than 300 characters to `SKILL.md`, `AGENTS.md`, `CLAUDE.md` or `GEMINI.md` and saw no sign of a fresh AI trying the new text. |
| **plain_words** | A page or text file it wrote for people has words that sound machine-written. Its answers in the chat are left alone. |
| **watch_video** | It is about to show, upload or post a video whose every frame was not checked. `video_check.py` finds movement that runs at a few pictures a second, sudden jumps, moves that start at full speed, flashes, dead time and loud sound, and makes picture sheets that the AI has to open. A choppy or stop-motion look passes when you asked for it: the AI has to quote your words. Only in Claude Code can it see whether the sheets were opened and whether you wrote those words; the other tools are told to do it. Needs ffmpeg, numpy and opencv-python. |
| **how_long** | Something still runs in the background and it did not say when that will be done. Claude Code only; the other tools do not report what is running. |
| **do_it_yourself** | It hands you a list of clicks that it could do itself. |

They read English and Turkish. The AI is sent back once in a turn at most, with everything in one list, so it cannot go round in circles. It is left alone when it asked you something, waits for a build, has hit a usage limit, or was told to stop.

## Set up

The short way is to let your AI tool do it: paste the text from [Set up all your AI tools](../../README.md#set-up-all-your-ai-tools).

By hand: you need Python 3.10 or newer, and git for the skills. Download this repository, open the folder `skills/auto-check` and look at what would change:

```
python install.py --skills
```

It lists the settings file of every AI tool it finds and changes nothing. When you agree:

```
python install.py --skills --write
```

- The program is copied to `~/.auto-check` and added to those settings files. The first time an existing JSON settings file changes, a copy is kept beside it with the ending `.before-auto-check`. OpenCode also keeps a copy before removal. Setup stops if an existing OpenCode plugin or Antigravity entry differs from what it would install.
- `--skills` also gives every tool the skills of [this list](../../README.md) that it does not have yet, so that right_skill has something to point to. Skills you already have stay as they are. Leave some out with `--without swarm handoff`, or leave out `--skills`.

Then start a new chat. **Codex** also asks you to trust the new hooks once: open Settings > Hooks in the app, or type `/hooks` in the terminal.

`python install.py codex --write` connects one tool. `python install.py --remove --write` disconnects them all and leaves the skills.

In Claude Code you can also install the skill, so that you can say "connect auto-check" or "add a check for this" instead. Add the list once, as the [main page](../../README.md#install) shows, and type:

```
/plugin install auto-check@ek-skills
```

## You already have hook scripts?

```
python install.py claude --adopt --write
```

This moves simple Python hooks with full script paths from your Claude Code settings into auto-check. Hooks with a filter such as `SessionStart` on resume stay in place. The scripts keep their files but run inside one Python process, so check their answers after the move. Four small scripts before each command took about 0.6 seconds one by one on a Windows computer, and 0.26 seconds inside auto-check. `--remove` puts them back into the settings.

They are listed under `scripts` in `~/.auto-check/config.json`. Add another tool to the `ai` list of a script, and that tool runs it too:

```json
{"when": "before_tool", "tools": "Bash|PowerShell", "run": "/home/you/hooks/gate.py", "ai": ["claude", "codex"]}
```

## Your own settings

All of them are optional and live in `~/.auto-check`.

- `config.json`:
  - `"ffmpeg": "/path/to/ffmpeg"` for watch_video, when the system does not find it.
  - `"off": ["even_layout"]` switches checks off.
  - `"ignore": ["/drafts/"]` names folders whose files do not count.
  - `"decisions": ["~/notes/decisions/*.md"]` names more files for remember. It always reads `DECISIONS.md` in the project, `~/.auto-check/decisions.md` and Claude Code's own notes for the project.
  - `"rules": ["~/notes/rules/*.md"]` adds files to new_rules. Relative paths start in the chat's working folder.
  - `"long_dash": "fine"` lets long dashes pass.
- `words.txt`: more words for plain_words, one regular expression on each line.
- `jobs.json`: more jobs for right_skill, in the form of [jobs.json](jobs.json). A job is a skill and the signs that it is needed. `message` is looked for in what you write, `command` in shell commands, `files` in the names of changed files.

### Which instructions new_rules watches

- Codex uses `CODEX_HOME` or `~/.codex`, then folders from the nearest Git root to the working folder. Outside Git it checks only the working folder for project rules. `AGENTS.override.md` takes priority over `AGENTS.md`.
- Claude Code watches `CLAUDE.md` in the user configuration folder and looks for `CLAUDE.md`, `.claude/CLAUDE.md` and `CLAUDE.local.md` up the folder tree.
- Gemini CLI watches `~/.gemini/GEMINI.md` and `GEMINI.md` up the folder tree.
- Antigravity watches `AGENTS.md` and `GEMINI.md` in `~/.gemini`, `~/.gemini/config` and project folders up to the Git root, including their `.agents` folders.
- OpenCode watches `~/.config/opencode/AGENTS.md` and project `AGENTS.md` files up to the home folder or Git root. It falls back to `~/.claude/CLAUDE.md` globally and `CLAUDE.md` in each project folder.

These are the hook's defaults. It cannot see exactly which files the tool loaded. It follows simple `@path` imports in Claude Code and Gemini CLI. For Claude project files, it skips imports outside the working folder because it cannot see which ones you approved. List any you want to watch under `rules`.

If a file disappears or cannot be read, the hook waits for the next readable copy. It skips blank lines and lines without letters, digits or underscores. Moving a line alone does not count as a change.

## Your own check

Put a Python file into `~/.auto-check/checks`. This one looks for `--force` or `-f` in a push command:

```python
"""An AI force pushed over a day of work (3 March)."""
import re

WHEN = ["before_tool"]

def check(e):
    if e.tool == "shell" and re.search(r"\bgit\b.*\bpush\b.*(--force|\s-f\b)", e.command):
        return "Do not force push. Push normally, or ask first."
```

The first line says why the check exists. The report below shows it.

`WHEN` holds one or more of `start`, `prompt`, `before_tool`, `after_tool` and `stop`. What `check` returns goes to the AI; nothing means all is well. At `before_tool` it also stops the command or the change, at `stop` it sends the AI back, and at `start` and `prompt` it is only added to what the AI reads. `e` holds:

| Name | What it is |
|---|---|
| `prompt` | what the user wrote, at `prompt` |
| `tool` | `shell`, `edit`, `look` (a browser or a picture), `skill`, `agent` or `other` |
| `command`, `files`, `added` | the shell command, the files being changed, the new text in them |
| `text` | the last message of the AI, at `stop` |
| `turn` | the record since the user's message: `turn.prompt`, `turn.screens`, `turn.code`, `turn.changed("pattern")`, `turn.did("pattern")`, `turn.used("skill")`, `turn.done`; see [auto_record.py](auto_record.py) |
| `busy` | true while something still runs in the background |
| `state` | a place for this check to remember things during the chat |
| `ai`, `cwd`, `raw` | the AI tool, the folder, the event as the tool sent it |

To test a check, send it a made-up event. Set `AUTO_CHECK_HOME` to an empty folder with your file in its `checks` folder first, so that the test stays apart from your real chats:

```
echo '{"hook_event_name":"PreToolUse","session_id":"test","tool_name":"Bash","tool_input":{"command":"git push -f"}}' | python auto_check.py claude
```

At the end of a turn the event is `{"hook_event_name":"Stop","session_id":"test","last_assistant_message":"..."}`.

## Which checks still earn their place

Once a month, ask for the report:

```
python ~/.auto-check/app/auto_check.py --report
```

It lists how often each check stepped in during the last 30 days, the loudest first, with the reason it exists. Take the loudest two or three, switch them off in a test chat and see whether the AI still makes that mistake. If it no longer does, drop the check: tools get better, and an old check only costs time.

## Good to know

- **It is a reminder, not a guard.** A check that crashes is written to `~/.auto-check/log.jsonl` and lets the AI go on. Do not make it your only protection against something dangerous.
- **It judges by words and file names.** Now and then it sends the AI back for nothing. The AI then says so in one line and stops. The log shows every time it did.
- **A program that runs an AI for you,** such as `codex exec`, gets only the last message. There a send-back asks for the complete answer again. If auto-check does not notice that a program started the run, set `AUTO_CHECK_SCRIPTED=1` for it.
- **It uses a little more of your limit.** A turn that is sent back is longer. Switch off what you do not need.
- **auto-check sends nothing anywhere itself.** The earlier notes that remember finds go to your AI tool together with your message. It needs no account or network. The installer copies skills from the local repository.
- **Checks and listed scripts are programs** that run with your rights. Add only what you have read.

## What has been tested

- **On old chats:** 2,798 turn ends from two weeks of real work in Claude Code. The AI would have been sent back at 218 of them, 8 in 100. More than half of those were how_long. feature_map was not counted. Of 11 announced steps that keep_going found in an earlier run, 8 were real.
- **Live on Windows:** Claude Code, OpenCode 2 with its server, and the Antigravity command line were each asked to make or name something. All three read the named skill or decision first, and were sent back at the end. In OpenCode, `opencode run` ends before the AI can go on, so there it only writes to the log.
- **In Codex:** seen working in real `codex exec` runs, and with made-up events.
- **Only with made-up events:** Gemini CLI and Cursor. Cursor uses `~/.cursor/hooks.json` and `~/.cursor/skills`. It can request one follow-up after a completed turn. It temporarily stores the reply under `~/.auto-check/cursor` until the stop event arrives. An interrupted session can leave that file behind. Cursor records prompts but cannot add context through the prompt hook. The Antigravity app has not been tried.
- **new_rules** was tried with made-up events only.
- **The automatic tests** run on Windows, macOS and Linux.

License: [MIT](../../LICENSE).

## Repair an installation

From the full repository, run `python install.py --skills --repair`. Review missing files and files marked different. Repeat with `--write` to add missing files. Existing skill files stay as they are. Compare changed files before updating them by hand. Review linked folders separately.

Custom Claude and Codex profiles use `CLAUDE_CONFIG_DIR` and `CODEX_HOME` for settings. Cursor cannot receive prompt updates, so the rule watcher skips Cursor. Current Claude installations remember hook order when adopting scripts. Older installations may lack that information.
