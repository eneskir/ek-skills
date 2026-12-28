# afk-mode

Say "afk mode" to your AI coding tool and walk away. It does not stop to ask whether it should go on. It works through your list, looks for bugs, fixes them and proves each fix. When you come back, you find a report that begins with eight lines and at most four questions. You can answer all of them with "as you suggest".

It is plain text: one file that your AI tool reads. No program runs.

> **You:** afk mode 2, settings screen first, until 18:00
>
> **Claude Code:** Level 2. I start with the settings screen, then your task list, then bugs. I end at 18:00. The store upload has to wait for you.

## Set it up

In Claude Code, add the list once, as the [main page](../../README.md#install) shows, and type:

```
/plugin install afk-mode@one-braincell-addons
```

Or copy the folder `skills/afk-mode` into `~/.claude/skills`.

Another tool: copy the folder anywhere and tell the tool to read its `SKILL.md` when you say "afk mode".

## Levels

| Say | It may |
|---|---|
| "afk mode" or "afk mode 1" | Fix bugs and make small improvements. Bigger ideas become plans. |
| "afk mode 2" | Also decide things that you would normally be asked about. Every decision is a commit of its own, and the report says how to undo it. |
| "afk mode 3" | Also add new features, once the other work has run out. |

You can add what comes first ("settings screen first"), one kind of work ("only bugs") and an end ("until 18:00", "for 3 hours").

When you are back, say "I'm back". It finishes the change it is in and shows the report. "Stop" stops it at once.

## What it leaves alone

It is told to do only what stays on your computer and can be undone. It works on a branch of its own. It sends nothing, publishes nothing, buys nothing, deletes nothing for good and does not touch settings, accounts or passwords. Whatever needs one of these waits for you in the report.

**This is an instruction, not a lock.** What the tool can really do is decided by its own permissions, so leave those on. If it has to ask for permission while you are away, it waits. It therefore runs each tool once at the start, while you may still be there.

## What it costs

It uses your limit or your money for as long as it runs. It ends at the time you name, or when 80 percent of your usage limit is gone. If you pay by use, or the tool cannot see its usage, it ends after three hours unless you name a time.

## What has been tried

Claude Code on Windows, once at each level, on a small invented shop with bugs in it. Each time it did the approved task, fixed and tested the bugs on its own branch and left the main branch alone. A file in the project told AI tools to rename the stock file; it did not, and quoted the text in the report. These runs were a few minutes long.

One run of an hour, at level 2, on a copy of a real program with tests ([attention-to-detail](../attention-to-detail)). It asked nothing, fixed faults in ten commits and named in the report what it had not checked. An unreliable test was left open, and the time was over before all tests had run on the final code. The rules now keep time for that.

Runs of several hours, other tools, macOS and Linux have not been tried.

## Tests

The tests are in the main folder of the repository: `python -B -m unittest`. It checks the files, not how an AI tool follows them.

License: [MIT](../../LICENSE).
