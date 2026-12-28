# commit-scan

Checks a change for private things right before your AI tool commits it to git, and commits it only if it is clean.

A name, a private address or a key that is committed once stays in the history of the repository, also after you delete it from the file. AI tools write a lot of text and commit often, and nobody reads every line. This skill puts a small script in front of each commit. It looks at the added lines, the names of new files and the commit message for:

- words from your own private list, such as your name, your family or your clients
- email addresses, except placeholders and noreply addresses
- secret keys and tokens of common services, and passwords in quotes
- files that hold credentials, such as `.env` or `*.pem`. It knows them by name and never opens them.
- control characters that a broken script left behind

What it finds is printed masked, as `[***]`. The word or key itself is not in the output.

## Set up

In Claude Code, add the list once, as the [main page](../../README.md#install-in-claude-code) shows. Then type:

```
/plugin install commit-scan@one-braincell-addons
```

Or copy the folder `skills/commit-scan` into `~/.claude/skills`. Another tool: tell it to read the `SKILL.md`.

It needs git 2.28 or newer and Python 3.10 or newer.

## Use

It opens by itself when the AI is about to commit.

> **You:** Commit the new contact page.
>
> **AI:** I did not commit yet. The scan found one thing: `contact.html`, line 14, holds an email address. Is it meant to be public, or shall I put a placeholder there?
>
> **You:** Placeholder.
>
> **AI:** Committed. 63 added lines, 2 file names and the message: 0 findings.

You can also say "scan the whole repository for leaks". Then it reads the present content of every tracked file, except binary files and files over 5 MB. It says how many it left out.

## Your two lists

Both are optional plain text files in `~/.commit-scan`, outside every repository. Without them the other checks still work.

`words.txt` holds your private words, one per line:

```
anna        # in any case, also inside other words
=ada        # only as a whole word, so "adapter" is fine
Rose        # only as Rose or ROSE, so "rose" is fine
```

`allowed.txt` holds exceptions, as a kind and a regular expression:

```
word: hannah
email: @mycompany\.example$
word-file: /LICENSE$
secret-file: /tests/fakes\.json$
```

A line that would allow far too much, such as every Gmail address, is ignored with a warning. That check knows the common cases, not all of them. All kinds are in `python scan.py --help`.

## Good to know

- It is a net with holes. It does not find a key in a form it does not know, a password without quotes, most passwords with a space in them, a name that is not on your list, or text in pictures and PDF files.
- It does not read old commits. Check the history in another way before you make an old private repository public.
- A key that was already pushed is known to others. Replace it at its provider.
- It guards the commits that the AI makes with this skill. It is not a git hook: a commit that you type yourself is not checked. If a hook of your repository changes the commit on the way, the script reads the finished commit too and tells the AI not to push it.
- It costs nothing, and the script itself sends nothing anywhere. It starts git, and git runs the hooks and filters of your repository as with every commit: what those do is up to them.

## Tried

- Windows 11, Python 3.12, git 2.54: 45 automatic tests with throwaway repositories and made-up keys.
- In fresh Claude Code sessions, "commit my change to the README" opened the skill. A change with an email address was not committed, and the AI asked whether the address may be public. A clean change was committed.
- Not tried: macOS, Linux, other AI tools.

License: [MIT](../../LICENSE).
