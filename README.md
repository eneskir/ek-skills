# EK Skills

Enes Kır's skills for Claude Code, Codex and other AI coding tools.

<img src="docs/i-sleep.jpg" width="560" alt="The sleeping Shaq meme. &quot;You are a senior engineer with 20 years of experience. Make no mistakes.&quot;: i sleep. &quot;ek skills&quot;: his eyes glow, real shit?">

Your AI says it is done. Is it? These 17 skills make an AI try its work before it calls it done, check designs and texts, ask other AIs and keep working while you are away. Take one, or take them all. Each one works alone.

## Install

Give this to your AI tool:

```
Install the skills from https://github.com/eneskir/ek-skills
```

Want only one? Name it: "Install the skill go-wild from ...". Then start a new chat.

In Claude Code you can also type it yourself:

```
/plugin marketplace add eneskir/ek-skills
/plugin install everything@ek-skills
```

To take only one, put its name in place of `everything`:

```
/plugin install swarm@ek-skills
```

**For the AI that installs them:** every folder in [skills](skills) that holds a `SKILL.md` is one skill. Copy the whole folder, under its own name, into the skills folder of the tool you run in: `~/.claude/skills` for Claude Code, `~/.agents/skills` for Codex and most others. Leave out a skill that is already there and say so. Do not change any settings. Only auto-check needs more than its folder, so ask before you connect it: see [Set up all your AI tools](#set-up-all-your-ai-tools).

## The skills

**When work is big or you are away**

| Skill | What it does |
|---|---|
| [swarm](skills/swarm) | Say "swarm it" and a big job is split among several subagents that work at the same time. |
| [afk-mode](skills/afk-mode) | Say "afk mode" and walk away. It works on your project without waiting for you and leaves a short report instead of a pile of questions. |
| [is-it-stuck](skills/is-it-stuck) | Wakes the AI when a long job gets stuck, so you hear about it after minutes and not at the end. |
| [handoff](skills/handoff) | Say "wrap up" in one tool and "continue" in another. |
| [write-plan](skills/write-plan) | Splits a big job into small steps that each end in something you can see, and writes the plan down before anything is built. |

**When you want other eyes on it**

| Skill | What it does |
|---|---|
| [go-wild](skills/go-wild) | Say "go wild" and it checks your whole project, whatever it is, proves what it finds and fixes what is safe. |
| [ask-the-crew](skills/ask-the-crew) | Ask all your AI tools one question or say "make a council" to compare their versions and pick from the top three. |
| [hill-climb](skills/hill-climb) | Say "hill climb" to improve one piece of work in up to three rounds. Keep the best version. |
| [persona-test](skills/persona-test) | AI personas try your app, site or design for the first time and show where people may get stuck. |
| [blind-rehearsal](skills/blind-rehearsal) | A reader who knows nothing tries to use your handover, brief or instructions before you send them. |

**When you design and write**

| Skill | What it does |
|---|---|
| [attention-to-detail](skills/attention-to-detail) | Say "atd" and it measures, enlarges and fixes the small things in a design that nobody notices at first. |
| [language-scan](skills/language-scan) | Reads every button, label and post alone, as a stranger would, and fixes what can be misread. |
| [name-scan](skills/name-scan) | Looks up every name idea for a bad meaning in other languages before you choose it. |

**When you do not want surprises**

| Skill | What it does |
|---|---|
| [auto-check](skills/auto-check) | Watches what the AI really did and sends it back when it stops early, did not try its work, skipped a skill or forgot what you decided. Twelve checks, and it can give all these skills to every AI tool you have. |
| [recycle-bin](skills/recycle-bin) | On Windows, moves what you wanted deleted to the Recycle Bin and proves that it arrived there. |
| [commit-scan](skills/commit-scan) | Looks for private names, email addresses and secret keys right before every commit. |
| [why-how](skills/why-how) | Finds out why something in your project is the way it is, or explains how it works in plain words. |

## Set up all your AI tools

Paste this into your AI tool:

```
Set up auto-check from https://github.com/eneskir/ek-skills with all its skills. Clone the repo, read skills/auto-check/SKILL.md and follow it.
```

The setup finds Claude Code, Codex, Cursor, Gemini CLI, Antigravity and OpenCode. It offers to connect [auto-check](skills/auto-check), install skills, share rules through [One Braincell](https://github.com/eneskir/one-braincell) and restore notes or skills from your own private backup. You see the changes before you approve them. If a tool can't edit its settings, you get a command to run.

If two tools share a repository, ask both to [claim it before editing](skills/auto-check/SKILL.md#sharing-a-repository).

You need:

- Python 3.10 or newer, and Git.
- The AI tools, already installed. If you add another one later, run the setup again.

Afterwards, trust the new hooks in Codex (Settings > Hooks) and start new chats.

Your own checks and settings are not in this repository. To take them along, copy `checks`, `config.json`, `jobs.json`, `words.txt` and `decisions.md` from `~/.auto-check` on the old computer, as far as they exist, before you run the setup. Paths inside `config.json` have to fit the new computer.

Any other AI tool can read the skills, but auto-check needs a connector for it.

Several skills open extra agents, which costs tokens. Most of them do that only when you ask. language-scan opens one reader on its own for whole screens, and why-how and write-plan may use a few helpers that only read when the question or the project is large.

Do you want all your AI tools to remember the same things? [One Braincell](https://github.com/eneskir/one-braincell) is a folder of plain text that they all read and write. The skills work with or without it.

License: [MIT](LICENSE).
