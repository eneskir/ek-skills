---
name: language-scan
description: "Checks that every text a person will read means the right thing when it is read alone, in any language: buttons, labels and messages in an app or design, words inside an image or video, page, store and post texts. Finds words with a second meaning, an \"it\" that points at nothing, unclear buttons and numbers, unnatural or translated sentences, rude readings and wrong facts. Use it when the user says \"language scan\", \"check the wording\", \"can this be misread?\" or \"does this sound natural?\", also for one single button or sentence, and before finished screens, images or public texts with new wording are published. Not for the user's chat messages or for code comments."
---

# Language scan

**The one rule: a text is judged alone, on its own screen, by somebody who knows nothing about the work. An explanation elsewhere (page text, alt text, the next screen) never makes an unclear text clear.**

The mistake this comes from: a card in a drawing game said "Make it late for work". It meant: draw the creature as if it is late for work. It reads as: delay something. Two reviews had passed it, because everybody read it beside the page that explained it.

`<this folder>` below is the folder of this file.

## 1. List the texts
- Every text a person can see, taken from the finished screen, image or page and not from memory: titles, buttons, small print, labels, numbers with units, words inside drawings, video frames, alt texts.
- One JSON list in `language-scan.json`, with one object per text, outside the files that ship: `[{"id": "2-1", "where": "second screen, card", "text": "Make it late for work", "lang": "en", "intended": "draw the creature as if it is late for work"}]`.
- Write `intended` first: what the reader should understand or do.
- A single sentence, such as one post or one button, needs no file and no reader. Do step 2 and answer.

## 2. Read each one alone
Cover everything else, read it literally and say in one line what a stranger would think. Then ask:
1. **Pointing words:** "it", "they", "this", "one", a missing subject. Is the thing named on this same screen?
2. **Second meaning:** does the most common reading of the phrase differ from ours? The common reading wins.
3. **Button:** does its text say what happens after the press?
4. **Number, time, date:** of what, in which unit, counted from when? Do sums and weekdays agree with the other screens?
5. **Our own words:** is a term that the work invented explained or shown before it is used? Is the same thing called the same everywhere?
6. **Text and picture:** does the picture show what the text says?
7. **Natural:** would a native speaker say it like this, here? Look for translated word order, missing articles, wrong endings and a mix of formal and informal address.
8. **Bad reading:** rude, sexual, violent, illness, death, politics, an insult to a group, in every language the text is shown in.
9. **Not a native reader:** if an idiom or a joke is lost, does the screen still work?
10. **Fact:** does every claim about the world have a source?
11. **Who speaks:** on a person's own site, app, post or profile, does the text say "I"? Not their name with a verb ("Ada Lee made this"), and not "he" or "she".

A joke is fine when the plain meaning still arrives.

## 3. Blind reader
- For new or changed screens and pages, give the texts to one fresh subagent, once for the whole work. It gets each screen as its own picture, or the plain texts, in mixed order, with no page text, no intended meaning and no hint that something may be wrong. If your tool has no subagents, say in the report that this step was skipped.
- Ask it: "Use only this as your source. For each: what is this screen, what does it ask you to do, and what happens when you press each button? Quote every text and say in your own words what it means. Mark every text you had to guess, read twice or could read in two ways."
- Compare with `intended`. Different, guessed or read in two ways is a finding, also when the guess was right.

## 4. Fix
- Change the text itself. An explanation beside it does not close the finding.
- Take the shortest wording that has only one reading and fits the space. Read it alone again. Then look at the same text in the other languages and places.
- Keep a text against a finding only for a reason in the text itself or because the user chose it, never because the page explains it.
- Something already published is corrected only after the user says yes to the before and after.

## 5. Record and check
Add to each record `reading` (what a stranger understands) and `result`: `ok`, `fixed` with the old wording in `was`, or `kept` with the reason in `why`. Then run:

`python "<this folder>/check.py" language-scan.json [--texts now.json]`

`now.json` is a list of all texts as they are now. A text that is not in the record is new or was changed after the scan, and fails. If `~/.language-scan/names.txt` holds the user's name, one spelling per line, a text that speaks about them by name fails too; when somebody else is speaking, mark it `kept`. Offer once to write that file. Exit code 0: everything is read and closed. 1: something is open. 2: it could not check.

## 6. Report
How many texts, how many changed, what was not read. Show every changed text before and after.
