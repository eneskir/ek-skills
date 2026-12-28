# One Braincell add-ons

Add-ons you might like if you work with AI coding tools such as Claude Code and Codex. Take one, or take them all. Each one works alone. None of them needs [One Braincell](https://github.com/eneskir/one-braincell), the shared brain in plain text.

**When work is big or you are away**

| Add-on | What it does |
|---|---|
| [swarm](skills/swarm) | Say "swarm it" and a big job is split among several subagents that work at the same time. |
| [afk-mode](https://github.com/eneskir/afk-mode) | Say "afk mode" and walk away. It works on your project without waiting for you and leaves a short report instead of a pile of questions. |
| [is-it-stuck](https://github.com/eneskir/is-it-stuck) | Wakes the AI when a long job gets stuck, so you hear about it after minutes and not at the end. |
| [handoff](https://github.com/eneskir/handoff) | Say "wrap up" in one tool and "continue" in another. |
| [write-plan](skills/write-plan) | Splits a big job into small steps that each end in something you can see, and writes the plan down before anything is built. |

**When you want other eyes on it**

| Add-on | What it does |
|---|---|
| [go-wild](skills/go-wild) | Say "go wild" and it checks your whole project, whatever it is, proves what it finds and fixes what is safe. |
| [ask-the-crew](https://github.com/eneskir/ask-the-crew) | Say "ask the crew" and all the AI tools on your computer answer the same question at once. |
| [persona-test](https://github.com/eneskir/persona-test) | AI personas try your app, site or design for the first time and show where people may get stuck. |
| [blind-rehearsal](skills/blind-rehearsal) | A reader who knows nothing tries to use your handover, brief or instructions before you send them. |

**When you design and write**

| Add-on | What it does |
|---|---|
| [attention-to-detail](https://github.com/eneskir/attention-to-detail) | Say "atd" and it measures, enlarges and fixes the small things in a design that nobody notices at first. |
| [language-scan](skills/language-scan) | Reads every button, label and post alone, as a stranger would, and fixes what can be misread. |
| [name-scan](skills/name-scan) | Looks up every name idea for a bad meaning in other languages before you choose it. |

**When you do not want surprises**

| Add-on | What it does |
|---|---|
| [auto-check](skills/auto-check) | Watches what the AI really did and sends it back when it stops early, did not try its work, skipped a skill or forgot what you decided. Ten checks, and it can give all these skills to every AI tool you have. |
| [recycle-bin](skills/recycle-bin) | On Windows, moves what you wanted deleted to the Recycle Bin and proves that it arrived there. |
| [commit-scan](skills/commit-scan) | Looks for private names, email addresses and secret keys right before every commit. |
| [why-how](skills/why-how) | Finds out why something in your project is the way it is, or explains how it works in plain words. |

## Set up a new computer

Paste this into your AI tool:

```
Set up auto-check from https://github.com/eneskir/one-braincell-addons with all its skills. Clone the repo, read skills/auto-check/SKILL.md and follow it.
```

It connects [auto-check](skills/auto-check) and gives the add-ons to every AI tool it finds: Claude Code, Codex, Gemini CLI, Antigravity and OpenCode. It shows you what it will change and waits for your yes. If the tool may not edit its own settings, it gives you one command to run.

You need:

- Python 3.10 or newer, and Git.
- The AI tools, already installed. If you add another one later, run the setup again.

Afterwards, trust the new hooks in Codex (Settings > Hooks) and start new chats.

Your own checks and settings are not in this repository. To take them along, copy `checks`, `config.json`, `jobs.json`, `words.txt` and `decisions.md` from `~/.auto-check` on the old computer, as far as they exist, before you run the setup. Paths inside `config.json` have to fit the new computer.

Any other AI tool can read the skills, but auto-check needs a connector for it.

## Install in Claude Code

Add this list once:

```
/plugin marketplace add eneskir/one-braincell-addons
```

Then install the one you want:

```
/plugin install swarm@one-braincell-addons
```

Or all of them:

```
/plugin install everything@one-braincell-addons
```

For another tool, follow the page of the add-on.

Several of them open extra agents, which costs tokens. Most of them do that only when you ask. language-scan opens one reader on its own for whole screens, and why-how and write-plan may use a few helpers that only read when the question or the project is large.

License: [MIT](LICENSE).
