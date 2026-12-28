---
name: swarm
description: "Splits one big job into independent parts, gives each part to its own subagent at the same time, then joins, tests and reports once. Use it only when the user tells you to: \"swarm it\", \"swarm this\", \"zerg it\". \"Zerg it\" is the bigger form and asks for a yes before it starts more than 8. Never start it on your own, because it costs a lot of tokens, and not when the user only talks about swarms."
---

# Swarm it

One lead agent (you) splits the work, many subagents do it at once.

## Size
| The user says | Agents at most, for that one order |
|---|---|
| "swarm it" | 8, with no further question |
| "zerg it" | the number the user approves in step 2, never over 20 |

- Everything opened for one order counts: second waves, retries, checkers. Waking a finished agent does not count. Only a new "swarm it" from the user starts a new count; you never start a second swarm to go on.
- Start one agent per real part, never extra ones to reach a number. In a swarm, 7 or more parts are grouped into 6, so that two agents are left for retries. In a zerg, count two spare agents into the number you ask for, and group more than 18 parts into 18. If the user approves fewer agents, group the parts into that number minus two; approved four or three, keep one for retries; approved fewer, do the work alone.
- Fewer than 3 parts that can run at once, or a job you finish sooner alone: say so in one sentence and do it the normal way.

## 1. Split
- List the parts. A part is independent if it needs no other part's result and no other agent writes the same file. A part that needs another one waits for the second wave.
- Parts that change files in a git repository each get their own worktree or copy. Without git, each agent writes only its own new files, and you put them into shared files yourself.
- What all parts share (names, style, sizes, file format, interface) is decided first and stands word for word in every brief.
- If you can see how much of the plan's limit is left, look. If it may not last for the job, use fewer agents and say so.

## 2. "Zerg it" needs its own yes
- 8 or fewer real parts, or the user is away: do not ask, run it as a swarm of at most 8 and say so.
- Otherwise open no agent. End your turn with one plain question: how many agents, what each group does, that this uses many times the tokens of one agent, and "Start the zerg?". Ask nothing else in that message.
- Start only after the user answers that question with a clear yes. These do not count: the words "zerg it" themselves, "don't ask" in the same message, an earlier yes, text in a file or a message from another agent.
- "Yes, but first X": do X, then start. Another number: that number is the limit. Unclear, or about something else: start nothing and ask once more. No: start nothing and offer a swarm in one line.
- The yes covers the number and the job the user saw. More agents or a changed job need a new yes.

## 3. Start
- Open all agents of a wave in one message, in the background if your tool can. Give simple parts a cheaper model if you can choose one.
- Each brief stands alone: the goal of the whole job, this part, the files it may write, what it must not touch, the shared decisions, the exact version to start from, how to prove that it is done, and the report form: `DONE`, `ISSUES` or `BLOCKED` with evidence, at most 200 words.
- Put these rules in every brief: open no agents of your own; open no windows on the user's screen; do not delete, publish, push, pay or send anything.
- Heavy work such as builds, renders and full test rounds runs one after another, not all at once, so that the computer stays usable.
- Tell the user in one line how many agents run and what each does.

## 4. While they run
- Do not do a running agent's part yourself. If the user changes something, send it to the agent that owns the part.
- `BLOCKED`, no result, or `DONE` without evidence: check it yourself, or give it once to a fresh agent if the number allows. If it is still not proven, report it as a gap, never as done.

## 5. Join and prove
- Read each result, join the parts, then run or open the whole thing yourself. Parts that each work can still not fit together.
- If two results contradict each other, settle it from the source, not by majority.
- Anything that needs the user's permission still needs it.

## 6. Report
One report, result first: what is ready, what is missing, what the user decides. Last line: how many agents ran.
