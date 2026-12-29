---
name: recycle-bin
description: "Moves files and folders to the Windows Recycle Bin instead of deleting them for good, checks them first and proves in the records of the bin that each one arrived. Use it on Windows right before a file or folder of the user is deleted: when the user says \"delete this file\", \"remove this folder\", \"get rid of these files\", \"clean up this folder\" or \"move it to the recycle bin\", and also when your own next command would be rm, del, Remove-Item or shutil.rmtree on something you did not make yourself in this session. Not for text or code inside a file, not for a file that git tracks and that has no changes, not for build output that a command makes again, not on macOS or Linux. It never empties the bin."
---

# Recycle bin

`rm`, `del`, `Remove-Item` and `shutil.rmtree` do not use the Recycle Bin: what they delete is gone. The script `recycle.py` moves an item to the bin, where the user can restore it. It works on Windows only and needs Python 3.10 or later.

<this folder> is the folder of this SKILL.md.

## What does not need this skill
- Text or code inside a file.
- `git rm` of a file that git tracks and that has no changes.
- Untracked output that a command makes again: `build`, `dist`, `node_modules`, `__pycache__`.
- Temporary files that you made yourself in this session.

## Steps
1. **List.** Take only items that the user named or agreed to. An order that names the items is the yes. "Clean this up" names nothing: show a list that says what each item is, and wait for the answer. A yes covers the items on that list and no others.
2. **Look for a reason to keep it.** Search the instruction files and scripts of the project (`CLAUDE.md`, `AGENTS.md`, `README.md`, settings) for the name of the item. If a line says to keep it, or something still uses it, show the user that line first.
3. **Dry run.** It changes nothing:

   `python "<this folder>/recycle.py" --dry-run "D:/project/old" "D:/project/notes.txt"`

   Write paths with `/` and without a slash at the end. Wildcards are not expanded.
4. **Read the plan.** Exit code 1 means refused, see below. Ask the user again if an item is larger than they would expect, or if the plan shows a git repository or credential files inside.
5. **Move.** Run the same command without `--dry-run`. It checks everything again first, and if a check refuses one item, none is moved. If Windows refuses an item later, for example because a program holds it, that item stays and the others still go.
6. **Report by the exit code.**
   - 0: every item is proven to be in the bin. Say so, and that "Restore" in the Recycle Bin brings it back.
   - 1: nothing changed. Say why.
   - 2: something changed, but not every item is proven. If an item is gone without proof, the script stops and names the ones it did not try. Tell the user at once which ones, with the lines the script printed.

`--log FILE` adds one JSON line for each step to a file. Use it when the user wants a record.

## When it refuses
A refusal is an answer. Never delete the item with another command instead.

| The script says | What to do |
|---|---|
| credential files by name | Show the names, never the content. If the user still wants it moved, add `--allow-credentials`. |
| holds a link | Show the link and ask the user what to keep. Leave the link and its target alone. |
| a path inside is too long | Windows would delete it for good. With the user's yes, add `--shorten-names --log FILE`. The script then shortens long names inside. Say that a restored folder comes back with the short names and that the log holds the old ones. |
| a name that Windows cannot move | The name ends with a dot or a space, or is reserved, such as `nul`. With the user's yes, rename it with `os.rename` and paths that begin with `\\?\`. Write this into a small Python file, since shells change backslashes. |
| no room in the bin | Only the user empties the bin. |
| larger than the whole bin, or the bin is switched off | The item can only be deleted for good. The user does that by hand if they want it. |
| content is not on this disk | The file is only online. The user deletes it on the website or in the app of the sync service. |
| on the user's keep list | Stop. Do not change the list. |
| another name for a path | Show the user the real path. Go on with it if that is what they meant. |
| Windows refused the move | The script names the programs it finds. Ask the user to close them, and never stop a program yourself. If it is your own terminal, go to another folder and run again. |

The script also refuses whole drives, the folders of Windows and of installed programs, home folders, folders such as Documents and Desktop themselves, a `.git` folder alone, and network or removable drives.

## Keep list
The user can protect more places in the text file `~/.recycle-bin-keep.txt`: one full path per line, without `*`. `#` at the start begins a comment. After a space it begins a comment unless the whole line names an existing path. The plan names every line whose path does not exist: show it to the user. The script never moves a path on the list. It also never moves an item inside that path or a folder that holds it. Add a line when the user says that something must never be deleted.

## Before you remove a whole project
Check for commits that were never pushed and for files that git ignores, such as databases and settings. They exist only in this folder.
