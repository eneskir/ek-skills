---
name: hill-climb
description: Improves one existing work when the user says "hill climb" or "hillclimb". Score it, fix verified faults and compare with the best version so far. Stop at 9 out of 10 or after three rounds. Use other AI tools only on request.
---

# Hill climb

Start only on request. Work on one existing item. Keep the original and a copy of every round. Set the target to 9 out of 10 unless the user gives another number. Never lower it.

1. Write a brief and three to six concrete checks. Keep them the same for all rounds. Put the user's priorities first. Run available tests. If a measurement settles the goal, use the same measurement each round without AI judges.
2. **Score once per round.** Use the solo instructions below unless the user explicitly asks for outside judges. Round one scores the existing work. From round two on, compare the revision with the best so far in the same sitting. Never give a judge the target, round, earlier scores or which version is newer.
3. Keep the winner. On a tie or loss, go back to the best saved copy. Stop after three rounds including the first, when the winner reaches the target or when no real fault remains.
4. Check each criticism against the work. Fix only faults you can confirm. Preserve what the user said must stay. Ask before a visible change outside the request. Score the result in the next round.
5. Deliver the best copy, even if it came earlier. Report the judges, scores by round, changes, remaining faults and any criticism you rejected with the reason.

## Solo by default

Use only this tool. Start a fresh subagent of the same tool for each round. Give it only the brief, checks and anonymous copies in random order, labelled A and B. A picture judge must see the actual picture. Ask for a score out of 10 per check for each copy, its strongest part and the worst specific fault, if any. Average the checks per copy. One judge's score is an opinion. If this tool has no subagents, score locally and say the scores are not blind. Never call another tool as a fallback.

## Only when the user asks for other AIs

Find `council.py` in the installed `ask-the-crew` folder. If missing, say "Install ask-the-crew alongside hill-climb to use outside judges." Stop before sending anything. Keep private data, secrets and client names out of all files you send.

In a fresh folder write `task.md` and `criteria.md` (one line starting with `- ` per check). Put just the current copy in `climb/`. From the ask-the-crew folder run this once per round, replacing FOLDER with the work folder, HOST with this tool's short name and N with the target.

```
python council.py score FOLDER --host HOST --target N
```

The host sits out. Use `claude`, `codex`, `gemini`, `deepseek`, `hy4` or another short lowercase name for HOST. Repeat `--only NAME` for the requested judges if named. Pictures need Pillow and judges that see them. Codex gets attachments automatically when it is an outside judge. Give other vision judges only the printed folder contents, save replies where shown and run `python council.py table FOLDER`. If too few judges answer, report that and stop. Use the table's winner and require every counting judge to give it the target. Replace only the file in `climb/` between rounds. The runner saves each copy and compares against the best so far.
