# recycle-bin

When an AI coding tool deletes a file on Windows, the file usually does not go to the Recycle Bin. It is gone. With this skill the tool moves the file to the bin instead, so you can restore it.

The skill checks each item first and shows a plan. After the move it reads the bin's own records to prove that each item arrived.

## Set up

In Claude Code, add the list once, as the [main page](../../README.md#install-in-claude-code) shows. Then type:

```
/plugin install recycle-bin@one-braincell-addons
```

Or copy the folder `skills/recycle-bin` into `~/.claude/skills`. Another tool: tell it to read the `SKILL.md`.

It needs Windows and Python 3.10 or later, and installs nothing else.

## Use it

> **You:** Delete the folder old-site and the file notes.txt.
>
> **AI:** old-site holds 212 files (48 MB) and a file called `.env`, which may hold passwords. Move it to the Recycle Bin with that file?
>
> **You:** Yes.
>
> **AI:** Both are in the Recycle Bin, proven in its records. "Restore" in the bin brings them back.

## What it refuses

- Whole drives, the folders of Windows and of installed programs, and your home folder.
- Documents, Desktop and similar folders themselves. Items inside them can be moved.
- A `.git` folder alone.
- Anything on your own keep list: the text file `.recycle-bin-keep.txt` in your home folder, one full path per line.
- A folder that holds a link to another place.
- Anything Windows would delete for good: items larger than the bin, paths of 260 characters or more, drives without a bin.
- Items that would fill the bin, because Windows then deletes the oldest items in it.
- Files that look like credentials by their name, until you have seen the names and said yes.

It never empties the bin.

## Good to know

- An item in the bin still takes up space until you empty the bin.
- In a synced folder such as OneDrive, a moved item also disappears from your other devices.
- The skill is an instruction to the AI, not a lock. It cannot stop a tool that runs `rm` without reading it. Keep your backups.
- If a program holds the item, the script names the programs it can find and closes none. It can miss some.
- The script reads names and sizes, never the content of your files.

## What was tried

On one computer with Windows 11 and Python 3.12, with items made for the trial on two disks:

- Read-only files, and files and folders with accents or emoji in the name, arrived in the bin. Explorer listed the same items, and one folder was restored.
- A folder with a path of 259 characters arrived. With 260, Windows wanted to delete it for good, and the script stopped it.
- A saved web page went to the bin alone. Windows by itself also takes the folder with its pictures (`page.htm` and `page_files`) and does not say so.
- Folders held by an open file or by the working folder of another program stayed unchanged, and the program was named.
- Folders that hold a file named `nul`, or a name that ends with a dot, cannot be moved by Windows. The script now says so before the move.
- In a fresh Claude Code session, "delete this file and this folder" opened the skill, and both arrived in the bin. In another one, "clean up this folder" moved nothing: it listed the four files with a suggestion for each and asked.

Not tried: Windows 10, other Python versions, a bin that is really full or switched off, or real online-only OneDrive files. The rules for a full bin and for online-only files are tested with made-up values only.

## Tests

`python -B -m unittest tests.test_recycle_bin` in the root of the repository. A normal run puts nothing into your bin.

License: [MIT](../../LICENSE).
