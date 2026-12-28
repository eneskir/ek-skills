---
name: commit-scan
description: "Checks a git change for private things right before the commit, and commits it only if it is clean. Looks for the user's own list of private words (names, client names), email addresses, secret keys and tokens, credential files and control characters, in the added lines, the names of new files and the commit message. Opens every time you are about to run \"git commit\" for the user, also when only documents or tests changed, and when the user says \"commit scan\", \"scan before you commit\", \"is there a name or a key in this change\" or \"scan the whole repository for leaks\". Does not decide that something is committed: the user or the task does that. Not a security review of code."
---

# Commit scan

What is committed once stays in the history of the repository, also after it is deleted from the file. So the scan comes before the commit, and a script does the commit itself right after it. A hook of the repository, or another chat that stages files at the same moment, can still change the commit, so the script reads the finished commit once more.

`<this folder>` is the folder of this SKILL.md. The script needs git 2.28 or newer and Python 3.10 or newer. Where `python` is missing, use `python3`.

## Commit
1. Commit only when the user or the task asks for it. This skill is not a reason to commit.
2. Stage by path: `git -C <repository> add -- <paths>`. Not `git add -A`: it takes files along that nobody looked at.
3. Write the commit message to a file outside the repository, for example in the temporary folder.
4. Run:

   ```
   python "<this folder>/scan.py" --repo <repository> --message-file <file> --commit
   ```

   Clean: the script runs `git commit` with that message. Findings: it commits nothing. Do not run `git commit` yourself afterwards, and do not chain one to the scan.
5. Read the exit code:

   | Code | Meaning |
   |---|---|
   | 0 | clean, and committed if `--commit` was given |
   | 1 | findings, nothing was committed |
   | 2 | wrong use, or a list that cannot be read |
   | 3 | the repository or the change cannot be read |
   | 4 | nothing is staged, so nothing was scanned |
   | 5 | the scan was clean, but `git commit` failed; its message is printed |
   | 6 | committed, but something private got in after the scan, or the finished commit could not be found or read again: do not push, show the user the lines, and offer to take it back, see below |

   Only 0 is "clean".

   To take a commit back after a yes, use the id from the line "committed: <id>", nothing else: `git -C <repository> update-ref HEAD <id>~1 <id>` (the first commit of a repository: `git -C <repository> update-ref -d HEAD <id>`). The files stay staged. Git refuses if another commit is the last one by now; then stop and tell the user. No such line: do not take anything back.
6. Tell the user the result with its scope: "42 added lines, 3 file names and the message: 0 findings". Pass on every line that begins with "note" or "warning", in your own words. If the script says that names were not checked, say so. If it says that the commit is not exactly what was scanned, name the files and ask whether they belong in this commit before you push.

Other ways to run it:
- `--all` is for `git commit -a`: it also takes changed files that are not staged.
- Without `--commit` it only scans. `--message "<text>"` scans a message without a file.
- `--every` scans the present content of every tracked file, except binary files and files over 5 MB.

## When something is found
The script prints findings masked, as `[***]`. Keep it that way: do not write the word, address or key into the chat, a commit message or a note. The one exception is the line for an address in "False alarms".

- A private word: put a role there ("the designer", "the client") or an invented name. Check that each place still makes sense.
- An email address: use one that ends in `@example.com`, or a noreply address.
- A key, token or password: take it out of the file and read it from an environment variable. If it was ever pushed or sent anywhere, tell the user that it counts as known to others and must be replaced at its provider. The user does that.
- A credential file: `git -C <repository> restore --staged -- <file>` (before the first commit of a repository: `git -C <repository> rm --cached -- <file>`), then add its name to `.gitignore`. Do not open it.
- A control character: remove it. It mostly comes from a wrong escape in a script.

Then stage again and run the scan again.

## False alarms
If a finding is meant to be there, show the user its place and the exact line you would add to `~/.commit-scan/allowed.txt`. Never do this for a key or password that is real. Add it only after a yes, and make it as narrow as possible: one word or one file. The script ignores a line that would allow a private word, every address of a large mail provider or the most common code files, and says so. It does not catch every line that is too wide. Never change the script or leave the scan out to get a commit through.

## The private word list
`~/.commit-scan/words.txt` holds the words that must not get into a repository, one per line. `python "<this folder>/scan.py" --help` explains both files.

- If the list does not exist, the other checks still work. Tell the user once that names are not checked, and offer to make the list.
- Put only words in it that the user gave you for it. Do not collect names from the user's files.
- Keep it outside every repository, and do not show its content in the chat.

## What this does not cover
- Old commits. `--every` reads the files of today, not the history. Before an old private repository becomes public, its history needs a check of its own.
- Pictures, PDF files and other binary files, and with `--every` files over 5 MB. Their number is printed: pass it on.
- A key in a form that the script does not know, and a password without quotes. A password with spaces is found only behind the name of a usual setting, such as `DB_PASSWORD`.
- Names that are not on the list.
- The names of branches and tags.
