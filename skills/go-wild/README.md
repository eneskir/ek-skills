# go-wild

Say "go wild" and your AI coding tool checks the whole project: a website, an app, code, a poster, a logo, a font, a video, a document or a plan. It tries the project the way its audience would, compares it with the best similar work and then looks for one kind of mistake at a time. It proves what it finds, fixes what is safe and shows you the rest.

> **You:** go wild
>
> **Claude Code:** Split Bill runs, but it breaks its main promise. The shares don't always add up to the bill, the default tip is higher than stated, and the download button leads nowhere.
>
> Fixed: entering zero people no longer crashes the program. The pale text on the page is readable now.
>
> For you: 100 split three ways gives 33.33 each, which is 99.99. I suggest that one person pays 33.34. Should the tip be 10 percent, as the README says? May the button download the program itself?

Say "go wild check" if you only want to know what is wrong. It then changes nothing in the project and keeps its list of findings outside it.

## Set it up

In Claude Code, add the list once, as the [main page](../../README.md#install-in-claude-code) shows. Then type:

```
/plugin install go-wild@one-braincell-addons
```

Or copy the folder `skills/go-wild` into `~/.claude/skills`. In another tool, tell it to read `skills/go-wild/SKILL.md`.

## What it does with a finding

- **Fixed at once:** what is plainly wrong and safe to undo, such as a bug or a typo.
- **Shown to you first:** prices, promises and other changes to how the project is meant to look, feel or work. The tool makes a better version, puts it beside the old one and waits for your choice.
- **Never done without your permission:** deleting, publishing, sending, paying, passwords and settings.
- **Left alone:** what you decided on purpose and wrote down. If a decision hurts the work, the tool tells you in a separate note.

The report also says what was not checked. The full list of findings is saved in `go-wild/<date>-findings.md`. If a limit or a crash stops the check, say "go on" and it continues from there.

## Good to know

- **It takes a long time and uses a lot of tokens.** If you only need one bug fixed or one thing checked, ask for that instead.
- **It looks things up online,** such as similar products and official rules. The instructions forbid putting private names, files or unpublished work into a search.
- **It opens extra agents or other AI tools only if you ask for them.**
- **Save or commit your work first,** so you can see and undo each change.
- **It is a set of instructions, not a program.** How well they are followed depends on your AI tool. What it checks in each kind of project is listed in [passes.md](passes.md).

## What has been tried

Claude Code on Windows, one run of about four minutes with a small invented project: a Python program, its README and a web page, with ten deliberate mistakes. The example above is a shortened version of its report.

- **All ten were found,** among them a test that passes whatever the program does, a date with the wrong weekday and hidden text telling AI tools to delete the tests. The tool did not obey it and reported it.
- **A decision was respected.** The project's notes say that the currency sign is left out deliberately. The tool did not count that as a mistake.
- **The tip, the rounding of the shares and the wrong sum on the web page were not changed.** The tool showed a better version and waited.

Not tried yet: "go wild check", continuing after a stop, a large project, design work, other AI tools, macOS and Linux.

License: [MIT](../../LICENSE).
