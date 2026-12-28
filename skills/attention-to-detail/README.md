# attention-to-detail

Say "atd" and your AI coding tool goes over finished design work for the small things nobody notices at first: a gap of 13 where the others are 16, a heading 2 pixels off the edge, a hair-thin line inside an icon, a button that jumps when its label changes.

> **You:** atd on the toolbar icons
>
> **Claude Code:** I enlarged all 14 icons and looked at them at 100, 125 and 150 percent. Fixed: a hair-thin line between the hill and the frame in "Picture", a notch in "Unknown". Left as it is: the play triangle is 1 pixel to the right on purpose, it looks centred that way.

AI tools tend to look at the whole screen, find it fine and move on. This makes them measure first, then look at every part enlarged, look again after each fix and tell you everything they saw, also what they left alone.

## Say

| Say | It does |
|---|---|
| "atd" | Finds the slips, fixes them and shows before and after |
| "atd check" | Only tells you and changes nothing |

Add what it should look at: "atd on the settings screen", "atd check on this poster". It works for screens, sites, icons, logos, posters, slides and documents. It does not judge your idea or your style.

## Set it up

You need Python 3.10 or newer, and Chrome, Edge, Brave or Chromium.

In Claude Code, add the list once, as the [main page](../../README.md#install) shows, and type:

```
/plugin install attention-to-detail@one-braincell-addons
```

Or copy the folder `skills/attention-to-detail` into `~/.claude/skills`.

Another tool: copy the folder anywhere and tell the tool to read its `SKILL.md` when you say "atd".

## The measuring program

Your AI tool runs it, but you can too:

```
python look.py page.html --measure
```

```
Uneven gaps: 1
  13 between .card[2] "Chairs" and .card[3] "Rugs", but 16 elsewhere in .cards
Not in the middle: 1
  #share "Share": what is inside sits 2.99 to the right
```

With `--tour` it also opens the page in narrow windows, reaches every control with the keyboard and the pointer and presses every button once. It presses buttons only in a page that is a file on your computer and cuts the network off meanwhile, so that nothing real is sent, saved or deleted.

It also enlarges a part (`--zoom ".toolbar" --grid`), lists what moves when you press something (`--do "click:#save" --moved`) and shows icons at several screen scales (`look.py icons/*.svg`). `python look.py --help` lists everything.

It installs nothing. It opens the browser you already have, hidden, with an empty profile that is deleted afterwards, so it does not see your sign-ins. It only opens the page you name.

**What it cannot see:** pages behind a sign-in, and design files that are not web pages or pictures. For those the AI tool uses its own browser or the design tool.

## What has been tried

Claude Code on Windows, on invented works with small slips put in on purpose, each with and without the add-on:

| Work | Slips | With it | Without it |
|---|---|---|---|
| Bookshop page | 10 | 10 | 9 |
| Settings screen | 11 | 10 | 9 |
| Poster and four slides | 10 | 10 | 10 |
| Eight icons | 5 | 5 | 5 |
| Word report | 9 | 9 | not tried |
| Leaflet as PDF, only checked | 8 | 8 found | not tried |
| Poster as a picture without its source, only checked | 6 | 6 found | not tried |
| Order page, where the slips only show on the screen | 14 | 14 in seven of eight runs, 13 in one | 12, 12 and 13 in three runs |

- When a slip is a number in the code, a good AI tool finds it without help. The difference shows where something only goes wrong on the screen: in all three runs without the add-on, a button that changes its width while it works was missed.
- It takes longer: about four minutes for the order page, against a bit over two.
- A smaller and cheaper model needs more help. On the order page it fixed only 6 of 14 at first. Since the program has `--tour`, it fixed 14, 10 and 10 in three runs and 7 of 11 on the settings screen in two. With two more checks in the program it fixed 12 in both of two more runs and left the logo, which disappears in the dark, as a question.
- In 29 short requests, 15 of them with six other add-ons loaded, it started for the seven that were about details and stayed quiet for the rest.
- On a page in Turkish it answered in Turkish and also found the wrong language mark, which turns i into the wrong capital.
- The program was also run on 14 pages made to trip it, such as one with a button that hangs the browser, and on six real screens. That showed 69 false alarms on a page that is dark by itself, buttons that were not pressed because they are not real buttons, and a missing style that nobody was told about. All three are fixed.
- On one live site it only checked and found three places, all of them visible in the pictures.
- For the Word report it could not see the finished pages and said so.
- What the design notes call intended was left alone every time. "atd check" changed no file.
- The first runs did more than asked on phone sizes, such as another arrangement of a table. The rule was made stricter after that.
- On eight well-known sites the first version of the measuring program gave far too many false alarms, over 400 lines on one page. It is much quieter now, but not every line is a slip.

The tests of the program pass with Chrome, Edge and Brave. Design files such as Figma, other AI tools, macOS and Linux have not been tried.

## Tests

The tests are in the main folder of the repository: `python -B -m unittest`. Tests that need a browser are skipped if there is none.

License: [MIT](../../LICENSE).
