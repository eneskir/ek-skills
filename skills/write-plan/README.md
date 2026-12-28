# write-plan

Say "plan this" and your AI coding tool splits the job into small phases, writes the plan into your project and stops. It does not start the work.

AI tools like to begin at once. In a job that touches ten files, you then find out at the end what was forgotten. This add-on makes the tool look first: what is in, what is out, which ways there are, what can go wrong and how each step will be proved. You say when the work starts.

> **You:** plan this: a plant should have several care tasks, such as water every 7 days and feed every 30. People already have a `plants.json`.
>
> **Claude Code:** The plan is in `plans/01-care-tasks`, five phases.
> 1. The rule for "due" exists once. You notice nothing new.
> 2. Your old list opens and is saved in the new form.
> 3. `task Fern feed 30` works.
> 4. `done Fern feed` works.
> 5. `due` prints `Fern: feed`.
>
> Out: reminders, deleting plants. For you to decide: may `due` print `Fern: water` where it printed `Fern`? I suggest yes. An older version cannot open the new file, I tried it.

## Set it up

In Claude Code, add the list once, as the [main page](../../README.md#install-in-claude-code) shows. Then type:

```
/plugin install write-plan@one-braincell-addons
```

Or copy the folder `skills/write-plan` into `~/.claude/skills`. Another tool: tell it to read the `SKILL.md`.

## What you get

- **An overview:** the problem, what is in and out, examples of use, the chosen design, the ways that lost and why, risks, open questions.
- **Small phases:** each one ends in a result you can see, such as a line of output or a state of the screen.
- **Boxes for proof:** each phase lists how to check it. A box is ticked only when the evidence is written beside it.
- **Checked facts:** the tool compares paths, numbers and commands in the plan with the project. What it could not measure is marked "estimate".

One or two phases are one file. A larger plan is a folder with one file for each phase. All files are plain Markdown.

## Good to know

- **A small job gets no plan.** The tool says so and names the change. Ask again if you still want one.
- **It asks you about the product, not about the technology.** A technical question is answered by trying it in a temporary folder. What cannot be tried is marked "not proven".
- **It writes only the plan files** and does not commit them.
- **It costs tokens,** because it reads the files that the change touches. In a large project this can be a lot.
- **It is a set of instructions, not a program.** How well they are followed depends on your AI tool.

## What has been tried

Claude Code on Windows, once each, with a small invented Python project, by the AI session that wrote these instructions:

- **A medium job,** the one in the example above, shortened. Five phases came out. The first version of the plan had two mistakes: a part that nobody calls would have stopped working, and adding a plant again would have erased its other tasks. The instructions now ask for both checks.
- **A job in two phases,** written as one file.
- **A small job,** one line in one file. The answer: it needs no plan.

Then two fresh sessions tried it on another invented project. One planned a job in two phases, ran the existing test, tried its two technical questions in a temporary folder, asked three product questions and changed nothing but the plan file. The other was asked to plan a new title for the README and said that this needs no plan.

Not tried: a large project, carrying out a plan from start to end, other AI tools, macOS and Linux.

License: [MIT](../../LICENSE).
