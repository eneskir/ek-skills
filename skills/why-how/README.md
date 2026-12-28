# why-how

Ask "why is this here?" and your AI coding tool looks for the reason in the history, issues and documents of your project, and names the source. Ask "how does this work?" and it explains the thing in plain words, from small to large.

An AI tool can invent a sensible reason for any piece of code. You believe it and delete something that was still needed. This add-on makes the tool separate four things: what somebody wrote down, what several traces point to, what is only a guess, and what nobody knows.

> **You:** why do we wait 11 seconds here?
>
> **Claude Code:** The carrier blocks a number for 10 seconds after each question. With a shorter wait every second try came back empty (proven, commit `14d1eb6`, 20 March). I cannot see from here whether the carrier still does this.
>
> **You:** and why is a name cut at 34 characters?
>
> **Claude Code:** We do not know. The number came in with the first version of the label (commit `e79ba86`), without a reason. I searched the history, the comments, the tests and the README.

## Set it up

In Claude Code, add the list once, as the [main page](../../README.md#install-in-claude-code) shows. Then type:

```
/plugin install why-how@one-braincell-addons
```

Or copy the folder `skills/why-how` into `~/.claude/skills`. Another tool: tell it to read the `SKILL.md`.

## What you can ask

| You say | You get |
|---|---|
| "Why is this here?", "Why did we choose this?" | The reason with its source, or an honest "we do not know" and where it looked |
| "Is this still needed?" | The same, and what to keep, what can change, what was tried before and what could break |
| "Convince me" | The evidence for a choice and the strongest other way. If the evidence is weak, the tool takes its proposal back |
| "How does this work?", "Explain this to me" | A short explanation for somebody who is not a programmer, then more if you ask |

## Good to know

- **It changes nothing.** If it finds a bug on the way, it tells you in one line.
- **It finds only what was written down.** If the commit messages only say "fix", the answer will often be "we do not know".
- **"Proven" means that somebody gave this reason.** Whether the reason still holds is a second question.
- **Issues and pull requests** need the GitHub command line tool, signed in, or another way to read them. Without it, the answer says that they were not read.
- **A large question costs tokens,** because many sources are read.
- **It is a set of instructions, not a program.** How well they are followed depends on your AI tool.

## What has been tried

Claude Code on Windows, once each, in a small invented Git repository with four commits, by the AI session that wrote these instructions:

- **A number with a reason in an older commit message.** The latest change to the line was only a new name. The search went past it.
- **A number whose reason nobody wrote down.** The answer was "we do not know", with the places searched.
- **"Can we drop this wait?"** The answer named the shorter wait that had been tried before and dropped.
- **"How does this work?"** for the same program.

Then a fresh session was asked two reasons at once in another invented repository. It found the first one in an older commit, past a commit that had only renamed the value, and said "we do not know" for the second.

Not tried: pull requests and issues of a real project, earlier conversations, "convince me", a large project, other AI tools, macOS and Linux.

License: [MIT](../../LICENSE).
