# ask-the-crew

Say "ask the crew" and your AI tool asks all the others on your computer the same question at once. You get every answer, and a vote if the question was a choice between two things.

It needs Python 3.10 or newer, nothing else. It knows these tools, and asks the ones it finds:

| Name | Program |
|---|---|
| `claude` | Claude Code (`claude`) |
| `codex` | Codex (`codex`) |
| `gemini` | Antigravity (`agy`) |
| `deepseek`, `hy4` | OpenCode (`opencode`) with its free models |

You need to be signed in to each tool that needs an account. Every question counts towards that tool's own limit.

## Set it up

In Claude Code, add the list once, as the [main page](../../README.md#install) shows, and type:

```
/plugin install ask-the-crew@one-braincell-addons
```

Or copy the folder `skills/ask-the-crew` into `~/.claude/skills`.

Then say "ask the crew" in a new chat. Another tool: copy the folder anywhere and tell the tool to read its `SKILL.md` when you say that.

See who would be asked, without asking anyone:

```
python crew.py --list
```

## Use it by hand

Write the question into a file, then:

```
python crew.py question.md
```

For a choice between two things, the file needs one line for each and a request for a vote:

```
Which name is better for a shop that sells linen aprons?
X: Two Pockets
Y: Apron & Co
Answer in two lines: "WINNER: " and the letter, then "WHY: " and one sentence.
```

```
python crew.py question.md --swap
```

With `--swap` everyone is asked twice, the second time with X and Y exchanged. AI models often prefer whatever stands first. Whoever changes its mind with the order counts as undecided.

The answers are printed and saved beside the question. `--only codex` asks one, `--without claude` leaves one out.

## What the others may do

They are asked for ideas, not for work. Each one starts in an empty temporary folder.

| Tool | What is closed |
|---|---|
| Claude Code | All its tools, and your own instructions and settings |
| Antigravity | Reading, writing, commands, the web and connected services |
| OpenCode | All its tools, and your own settings |
| Codex | Commands, reading files, pictures, the web and connected apps. It still reads your personal `AGENTS.md`, because it has no switch for that. |

**The question goes to the companies behind these tools.** Leave out personal data, passwords and client names. Free models may also learn from what you send; check the terms of the one you use.

Agreement is not proof. Several models can share the same mistake.

## Settings

Optional: a file `.crew.json` in your user folder. Every part of it can be left out.

```json
{
  "programs": {"codex": "C:/Tools/codex.exe"},
  "models": {"claude": "haiku", "deepseek": "opencode/deepseek-v4.1-flash-free"},
  "away": {"codex": "2027-01-31"}
}
```

- `programs`: the full path of a tool that is not found by itself. On Windows, Antigravity and OpenCode need the real program here if yours starts through a `.cmd` file, because such a file could run parts of the question as commands.
- `models`: another model. Free models come and go, so this is the first place to look when one stops answering.
- `away`: leave someone out until that day, for example while its limit is full.

## What has been tried

This version: Claude Code and Codex on Windows. Told to read a file on the computer, Codex answered that it has no tool for it. An earlier version also got answers from Antigravity and OpenCode. macOS and Linux have not been tried.

## Tests

The tests are in the main folder of the repository: `python -B -m unittest`.

License: [MIT](../../LICENSE).
