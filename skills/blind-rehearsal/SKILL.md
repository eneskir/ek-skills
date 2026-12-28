---
name: blind-rehearsal
description: "A fresh reader who knows nothing about the work tries to use a finished package with only the package in hand, before it goes to other people: a handover, a brief, instructions, a proposal, a contract, a README, or a skill for an AI tool. Use it when the user says \"blind rehearsal\", \"blind read\", \"dry run this before I send it\" or \"would somebody else understand this?\". It checks whether the other side can work with the package. It does not check code for bugs and does not test an app with users."
---

# Blind rehearsal

You know too much to see what is missing. So somebody who knows nothing tries to do the work with the package alone, and every place where they get stuck is a finding.

## 1. Make the package final
- Put everything the other side gets into one new folder, exactly as they get it, and nothing else: no notes, no earlier versions, no chat.
- First check yourself what a machine can check: do links and paths lead somewhere, do numbers agree across files, is every named file there, does every command run? Run commands on a copy. One that publishes, sends, pays, deletes or changes something outside that copy is only read, never run. Neither is code that somebody else wrote until you have read what it does.
- Write down for yourself what the reader should be able to do at the end, and the decisions that are fixed. The reader does not see this list.

## 2. The blind reader
- One fresh subagent, on the same model as you or a cheaper one that reads carefully, never a more expensive one unless the user asks. It gets the path of the folder and the brief below, not your opinion, not what you worry about, not who made it.
- A subagent may still see the memory or instruction files of the tool. So the brief says: "Use only this folder as your source. Do not look at memory, other folders or the web."
- Brief: "You are the other side. You received this folder and nothing else. Go through what it asks of you, step by step, and say for each step what you would do and which line tells you so. Then list everything you had to guess, read twice or could read in two ways, everything that contradicts something else, and everything that is missing. For each: file and line, what it says, why it stops you, and how bad it is: error, contradiction, missing, unclear or cosmetic. Say also what you checked and found fine, and what you did not check. Change nothing."
- Large or risky package: two or three readers with different roles, such as the person who builds it, the person who pays for it and the person who checks every number.
- Instructions for an AI tool, a skill or a rule: give the reader 5 to 15 short situations, some that should not trigger it and some in bad faith, and ask what exactly it would do in each and which words decide it.

## 3. Close the findings
- Check every finding against the package. A reader can be wrong; say why when you drop one.
- Fix the text itself. An answer in the chat does not help the next reader.
- A wish to change the scope or the direction is not a finding. Put it to the user.
- A gap you cannot fill is not filled with a guess. Write in the package that it is open and who decides.

## 4. Check again
- Many or serious findings: a new reader, who has not seen the first version, gets the fixed package and the same brief. Only small wording fixes: compare the changed lines yourself.
- Stop when no error, contradiction or missing piece is left, or after three rounds. Then tell the user what stays open.

## 5. Report
Result first: can the other side work with it, yes or no. Then what was changed, what the user decides, and what was not checked. Not checked is never the same as fine. Sending the package is the user's step.
