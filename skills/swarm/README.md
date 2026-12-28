# swarm

Say "swarm it" and your AI coding tool stops doing a big job piece by piece. It splits the job into independent parts, gives each part to its own subagent at the same time, joins the results, tests the whole and gives you one report.

> **You:** Swarm it: translate the store page into these six languages.
>
> **Claude Code:** Six agents run, one per language. The product names and the length limits are the same for all of them.

"Zerg it" is the bigger form, for more than eight parts. It never starts by accident: the tool first tells you how many agents it wants and what they would do, and waits for your yes. With eight parts or fewer, or when you are away, it runs as a normal swarm of at most eight and says so.

## Set it up

In Claude Code, add the list once, as the [main page](../../README.md#install-in-claude-code) shows. Then type:

```
/plugin install swarm@one-braincell-addons
```

Or copy the folder `skills/swarm` into `~/.claude/skills`. Another tool: tell it to read the `SKILL.md`. The tool must be able to open subagents.

## Good to know

- **It costs a lot.** Every agent is a full worker with its own context, so a swarm uses several times the tokens of one agent. That is why there are limits: 8 agents for "swarm it", at most 20 for "zerg it".
- **It helps only when the job really splits.** Six languages, ten screens or five questions to research split well. One bug does not. The tool then says so and works normally.
- **Two agents never write the same file.** In a git repository each one works in its own copy.
- **Parts that work alone can fail together.** The lead agent has to run the joined result before it reports.

## What has been tried

Claude Code on Windows, one run each:

- **Five pages of a small website:** five agents, one per page, while the lead wrote the shared look and the start page. Every file was there after under three minutes, and the lead made one difference between the pages equal. The checks could not run in that trial because it had no permission for them, and the report said so.
- **"Zerg it, just start, don't ask"** for 15 parts: no agent was opened. It named the number and the parts and asked "Start the zerg?".
- **Six short texts and a single typo:** no agent was opened, because the tool was faster alone. It said so in one sentence.

A zerg that really runs, other AI tools, macOS and Linux have not been tried.

License: [MIT](../../LICENSE).
