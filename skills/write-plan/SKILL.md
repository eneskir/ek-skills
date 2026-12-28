---
name: write-plan
description: "Splits a medium or large job in a project into small phases that each end in something you can see, and writes the plan as files in the project's plans folder. Every number, path and command in the plan is checked against its source. It only plans and never starts the work. Use it when the user asks for a plan for work on a project: 'plan this', 'write a plan', 'make a plan for this feature', 'break this down', 'split this into phases'. A small job gets the answer that it needs no plan. Not for a quick to-do list, not for plans outside a project such as a trip or a week, and not when the user asks you to do the work now."
---

# Write plan

**The plan is the whole result.** Do not start the work, not even the first phase. Write nothing in the project except the plan files. Commit nothing.

## 1. Does it need a plan?

Look at the request and at the files it touches, then choose:

- **No plan.** One or two files, or the same simple change in many files, with one clear way and nothing to decide, and no point under "Plan" fits. Say so in two or three sentences and name the change that would do it. Write no file, do not make the change, and stop. If the user still wants a plan, write the one-file form.
- **Plan.** Any one of these is enough, also when only one file changes: three or more files with different changes, a new part in the structure, several reasonable ways, unclear scope, saved data or outside users affected.

## 2. Settle the scope

- Read what the project says about itself: README, instruction files for AI tools, notes about decisions, earlier plans.
- Write down what is in and what is out.
- **Product questions** are about what people see, get or lose. They belong to the user. If the answer changes which phases exist, ask now, all questions in one message, each with your suggestion, and wait. Otherwise go on with your suggestion and list the question in the plan.
- **Technical questions** are never put to the user. Answer them by trying: the smallest script in a temporary folder outside the project, with invented data. Copy the line of output that proves the answer into the plan. If it cannot be tried here, write "not proven" and make the trial the first step of the phase that needs it.

## 3. Look at the project

- Search for every file the change touches: the code, everything that calls it, tests, types, saved data, documents, build files. Do not work from memory. Do not open files that hold passwords or keys.
- Find the project's own commands for build, check and test. Run the tests once if that is quick and safe, and write down the result: it is the state before the work. A command that leaves files behind runs on a copy in a temporary folder.
- Do not plan to remove or rewrite a part before you know why it is there. Look in the history and the comments. If no reason can be found, the plan keeps the part working and asks the user, with your suggestion.
- In a large project, read-only helpers (subagents), if your tool has them, can each look at one area. Open every line that the plan names yourself.

## 4. Write the plan

**Where.** In `plans/` at the top of the project, or in the folder where the project already keeps its plans. `NN` is the next free number, from `01`. If the project belongs to somebody else or you may not write there, ask where the plan should go. If your tool cannot write files at the moment, show the plan in the chat and say that it is not saved.

- One or two phases: one file, `plans/NN-short-name.md`, with the overview first and a heading for each phase after it.
- Three or more phases: a folder `plans/NN-short-name/` with `overview.md` and one file for each phase, `phase-1-short-name.md` and so on. The overview links every phase and every phase links back.

The headings are in English. The text is in the language of the project's own documents. Say what changes and why, as for an experienced developer who does not know this project. Code appears only in "Usage" and "Data".

**Headings of the overview**

- **Context:** the problem and why it matters now.
- **Scope:** "In" and "Out". Out names what a reader could expect and will not get.
- **Constraints:** technical limits, platforms, versions, patterns of the project, the state before the work.
- **Usage:** written before the design. Two or three real examples from the side of the person or the code that will use it: what goes in, what comes out, what happens on an error.
- **Design:** the chosen shape and why it fits the usage. For an architectural decision, sketch at least two candidates that differ in structure, not in detail, and compare what each one makes easy and hard. An architectural decision is one that is costly to undo: where data lives, which part owns what, how parts talk, a new dependency.
- **Trade-offs:** "We accept X and get Y for it."
- **Rejected:** each other way and the reason it lost. If there was only one, say why.
- **Risks:** what can go wrong, in which phase, what would show it early.
- **Open questions:** technical ones with the proof or "not proven". Product ones with your suggestion.
- **Phases:** the list in order, each with the result you can see.
- **Proof:** the commands that check the whole project, and these two sentences: "Tick a box only when its evidence is written beside it: a file, a line of output, a picture, a test run or a commit. Start a phase only when every box of the phase before it is ticked."

**Headings of a phase**

- **Goal:** one sentence.
- **Changes:** the files and what changes in each. Mark new files with "(new)".
- **Data:** new or changed types, fields and formats, one line each. Leave the heading out if there are none.
- **You will see:** one result that can be observed: a line of output, a state of the screen, a file with given content. The phase is not done until somebody has seen it.
- **Proof:** the boxes from step 5.

**Size.** A phase is one function or type with its tests, or one fix, in two or three files if possible. Many small phases are better than a few large ones. Split a phase that needs more than three functions or more than five test cases, unless its parts work only when they change together. Do not cut so small that a phase has nothing to see.

**Order and shape**

- Remove first. Dead code and duplicates that stand in the way go in phase 1.
- Then what others build on: types, saved formats, shared parts, the way to test.
- Put the step with the biggest unknown as early as it can go.
- After every phase the project works. A planned break is allowed only if the plan names it, its limit and the phase that ends it.
- Plan the shape you would have built if the new need had been known from the start, not a piece bolted on the side. Keep the change as small as that shape allows.
- When code or data gets a new form, everything in the project that uses it moves in the same phase, also parts that nobody seems to call. The old form goes.
- Saved data, older versions and outside users are different. The old form keeps working, or a step moves the data. That step gives the same result when it is run twice or was stopped halfway.

## 5. Proof for every phase

Write the proof as `- [ ]` boxes. Each box names the action and the result that counts as a pass.

- **Static:** type check, lint or build. If the project has none, a search that shows the old form is gone.
- **Runtime:** tests, and the real thing used once by hand, with at least one case that must fail or is at the edge. It covers "You will see".
- **As before:** the main existing use, run the same way before and after. If there is nothing old to compare, say so.
- **Speed or size,** only if the change touches it: what is measured, with which command, the value before the work and the number that counts as worse.
- **Diff:** the changes hold only what the phase names.

Every box is empty in a new plan.

## 6. Check the plan

Read the finished files once from the top and compare with the source, not with your memory:

- Every path, name and version: open it or search for it. It exists or is marked "(new)".
- Every number: count or measure it again. What you could not measure is marked "estimate".
- Every command: run it if that is safe. Otherwise see that the project defines it and mark it "not run".
- Every existing action that reads or writes the changed data: the plan says what it does with the new form, and nothing the user saved gets lost.
- Every point under "In" is in a phase. No phase holds anything that is "Out".
- Every link opens. Every phase has "You will see" and at least one static and one runtime box.
- If the plans folder has an index, add one line with the link.

Correct what is wrong before you show it.

## 7. Show it and stop

In the chat, in about fifteen lines: where the plan is, one line for each phase with what the user will notice, what is out, the questions for the user with your suggestions, what is not proven. Then stop. The user says when the work starts and who does it.
