---
name: auto-check
description: Connects, changes and explains auto-check, the program that watches what an AI tool really did and sends it back when it stops early, did not try or measure its work, skipped a skill, forgot a decision or wrote like a machine. Use when the user says "connect auto-check", "set up auto-check", "add a check for this", "make sure you never do that again", "stop doing that" about a mistake that keeps coming back, "switch that check off", or asks why an auto-check message appeared. Works for Claude Code, Codex, Gemini CLI, Antigravity and OpenCode.
---

# auto-check

The program is <this folder>/auto_check.py. After setup it runs from `~/.auto-check/app`; the user's own files are in `~/.auto-check`: `checks/`, `config.json`, `jobs.json`, `words.txt`, `decisions.md`, `log.jsonl`. README.md in this folder lists the checks and describes the settings and the check format.

## Connect
1. Run `python <this folder>/install.py --skills`. It changes nothing and prints each settings file with its new hooks, and the skills it would add. Skills can be added only from a copy of the whole repository.
2. Show the user which files change and what is added, and wait for a yes. These are settings: ask even if you may edit them.
3. Run it with `--write`. If your tool may not change that settings file, give the user the command instead; do not look for a way around it.
4. Hook scripts already in Claude Code's settings: offer `--adopt`, and say that they keep their files and that `--remove` puts them back.
5. Codex: tell the user to trust the hooks in Settings > Hooks or with `/hooks`. Until then they do not run.
6. Try it in a new chat: ask the tool to end an answer with "Next I'll write the second file." and check that it continues.

## Add a check for a mistake that keeps coming back
1. See whether a check in README.md already covers it and only needs a word, a job or a folder in the user's own settings.
2. Find real cases: the chats where it happened, and similar ones where the AI was right. If you find none, ask for one or two.
3. Choose the moment. A command or a file that must not happen: `before_tool`. Something the AI has to know first: `prompt`. Something missing at the end: `stop`.
4. Write `~/.auto-check/checks/<name>.py` in the format in README.md. Judge by what was done (`e.turn`) before what was said. The text it returns tells the AI what to do now, in one or two sentences.
5. Run it on the cases with made-up events, as README.md shows. Report how many it caught and how many it stopped wrongly. A check that is often wrong is worse than none: narrow it or drop it.
6. Say in the first line of the file which mistake it is for. `auto_check.py --report` lists every check with that line and how often it stepped in; when the user asks which checks are worth keeping, switch off the loudest in a test chat and see whether the mistake still happens.
7. A question of taste cannot be a check. Say so, and write it as a rule where the user keeps rules.

## When auto-check sends you back
Do everything in the list once, for real. If a point was wrong, say so in one line. Never change the wording of an answer only to get past the check, and never switch a check off without the user's word.

## Switch off
Add the name of the check to `off` in `config.json`. To disconnect everything: `python ~/.auto-check/app/install.py --remove --write`.
