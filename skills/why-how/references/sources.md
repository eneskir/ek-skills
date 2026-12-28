# Where the reasons are

Read-only commands. Replace the words in capitals. A search that finds nothing is a finding: write down the source and the words.

## Which source first

| The question is about | Look first | Then |
|---|---|---|
| A line, a number, a condition | Git history, comments near it | Pull request, issue, tests |
| A setting or a dependency | History of that file, comments in it | Documents, release notes of the dependency |
| A decision about the product or the design | Decision notes, plans, documents | Issues, earlier conversations |
| A retry, a wait, a lock, a check that looks needless | Git history | Issues about failures, tests with a similar name, incident notes |
| Something that is missing or was removed | Git history of the removal | Issues, decision notes |

## Git

```
git blame -w -C -L FROM,TO -- FILE            who last touched the lines, moved code included
git log -L FROM,TO:FILE                       every change to these lines
git log -S "TEXT" --oneline -- FILE           commits that added or removed the text
git log -G "PATTERN" --oneline                commits with a changed line that fits the pattern
git log --follow --oneline -- FILE            the file's history across a new name
git log --all -i --grep="WORD" --oneline      commit messages with the word, on all branches
git show --stat COMMIT                        the whole message and the names of all files changed with it
git show COMMIT -- FILE                       what changed in that file
```

- Read the whole message with `git show --stat`, not only the first line. Then open the changes file by file, never those of a file that holds passwords or keys. The other files in the commit often tell more than the line itself.
- `git blame` often stops at a commit that only renamed or formatted something. Go on from the commit before it: `git blame COMMIT~1 -- FILE`.
- Look at the commits right before and after. A change that was taken back and made again marks a problem worth reading about.
- `git rev-parse --is-shallow-repository` prints `true` if the history was cut off. The missing part is then a source you could not reach, not an empty one.
- A first commit such as "import" or "initial" ends the trail. The reason is older than this history.

## Pull requests and issues

Commit messages often hold a number such as `#123`. With the GitHub command line tool:

```
gh pr list --state merged --search "COMMIT"
gh pr view NUMBER --json title,body,comments,reviews
gh issue view NUMBER --comments
gh search issues "WORDS" --repo OWNER/NAME
```

Read the comments too. The way that was dropped is usually there. If the tool is missing or not signed in, name the numbers and say that you could not read them.

## In the project

- Comments near the target, and the words TODO, FIXME, HACK, WORKAROUND.
- Tests: their names and messages often say which case they protect.
- README, change log, `docs/`, decision records (`adr/`, `decisions/`), plans with a list of rejected ways, instruction files for AI tools.
- A document can be older than the code. Compare the dates. If they disagree, show both.

## Earlier conversations and notes

If your tool can search its earlier conversations or keeps notes for this project, search them for the name of the target and for the words of the decision. Read the messages around a hit. The user's own words are proven when they state the reason, not when they guess it. A summary that an AI tool wrote is inferred until you find the words behind it. A deleted conversation is a gap.

## Other places

Trackers, chats, design files and dashboards count only if you can open them now. Name the others under "Where I looked" as not reached. That a setting exists there is not a reason for it.
