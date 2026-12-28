# blind-rehearsal

You wrote the handover, the brief or the instructions, so you cannot see what is missing in them. Say "blind rehearsal" and your AI tool gives the finished package to a fresh reader who knows nothing about the work. The reader tries to do what the package asks, with nothing else in hand. Every place where it has to guess is a finding, and your AI tool fixes those before you send anything.

> **You:** Blind rehearsal for the handover folder, please.
>
> **Claude Code:** The reader could not finish step 4: the guide names a file that is not in the folder. "The old colour" can mean two colours. Both are fixed. A second reader got through.

## Set it up

In Claude Code, add the list once, as the [main page](../../README.md#install-in-claude-code) shows. Then type:

```
/plugin install blind-rehearsal@one-braincell-addons
```

Or copy the folder `skills/blind-rehearsal` into `~/.claude/skills`. Another tool: tell it to read the `SKILL.md`. The tool must be able to open subagents; without them, start a new chat in an empty folder by hand and give it the package.

## What it is good for

| Package | What the reader tries |
|---|---|
| Handover to a developer or an agency | To build it |
| Brief, proposal or contract | To say what each side has to do, and by when |
| README or setup guide | To set it up from the first line |
| Skill or rules for an AI tool | To say what it would do in a list of situations |

## Good to know

- **It costs tokens.** One reader of a long package can use about 100,000. It starts only when you ask.
- **The reader is an AI.** It finds missing files, contradictions and unclear sentences. It does not replace a lawyer for a contract or the real person on the other side.
- **It is not fully blind.** In some tools a subagent can still see your general instructions. The brief tells it not to use them.

## What has been tried

Claude Code on Windows. An invented handover for a small widget, with four planted mistakes: a named file that was not there, a sketch that was missing, a colour that could mean two colours and a deadline without a date. The reader found all four and several fair questions more, in about a minute, and nothing in the folder was changed.

Two rules for AI tools were read this way as well. The readers found gaps that their writer had not seen.

Contracts, very long packages, other AI tools, macOS and Linux have not been tried with this version.

License: [MIT](../../LICENSE).
