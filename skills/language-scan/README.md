# language-scan

A card in a drawing game said "Make it late for work". It meant: draw the creature as if it is late for work. Everybody who worked on it understood it, because they had read the page around it. A stranger reads: delay something.

language-scan makes your AI tool read every text alone, the way a stranger meets it: buttons, labels, words inside pictures, store texts, posts. It writes down what each text should mean and what it says when nothing around it helps. Where the two differ, the text is changed.

> **You:** Language scan for the four new screens.
>
> **Claude Code:** 31 texts, 3 changed. "Remove it?" on the sharing screen did not say what is removed. It is now "Remove this person from the trip?".

It works in any language your AI tool knows.

## Set it up

In Claude Code, add the list once, as the [main page](../../README.md#install-in-claude-code) shows. Then type:

```
/plugin install language-scan@one-braincell-addons
```

Or copy the folder `skills/language-scan` into `~/.claude/skills`. Another tool: tell it to read the `SKILL.md`. The small check at the end needs Python 3.10 or newer.

## What it looks for

- "It", "this" or "they" with nothing on the screen they could mean
- Phrases whose common meaning is not yours
- Buttons that do not say what they do
- Numbers without a unit, sums that do not add up
- Sentences that sound translated
- Rude or dark readings, in every language you show
- Claims without a source

At the end `check.py` compares the list of texts with the scan, so a text that was added or changed later is not forgotten.

## Good to know

- For whole screens it opens one extra agent as a blind reader. A single sentence is checked without it.
- It checks meaning, not style. It does not look for text that sounds like AI, and it does not search for names that are already taken.
- It is no native speaker. For an important market, let one read the texts.

## What has been tried

Claude Code on Windows, with seven invented texts on three screens and a blind reader. It found the card from the story above, "Remove it?" with nothing to say what is removed, a button that only said "Go", "Send 5" without a unit and a date with the wrong weekday. It replaced all of them and said which of its choices the designer should look at.

The tests of `check.py` run without an AI tool: `python -B -m unittest tests.test_language_scan` in the main folder. Pictures and video, languages other than English, other AI tools, macOS and Linux have not been tried with this version.

License: [MIT](../../LICENSE).
