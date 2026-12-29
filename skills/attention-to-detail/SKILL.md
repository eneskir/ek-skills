---
name: attention-to-detail
description: "Goes over finished design work for the small things that nobody sees at first glance but that make it feel careless: uneven gaps, edges that almost line up, icons with stray lines or notches, things that jump when a state changes, almost equal sizes and colours. For screens, sites, icons, logos, posters, slides and documents. Use it when the user says \"atd\", \"atd check\", \"attention to detail\", \"detail pass\", \"zoom in and fix the small things\" or \"pixel perfect\". It does not judge the idea or the style, and it does not test whether people understand the product."
---

# Attention to detail (atd)

- **"atd"**: find the slips and fix them.
- **"atd check"**: find them and change nothing.

A slip is something nobody decided: 13 where everything else is 16. A choice is something somebody decided, even an odd one. You fix slips. You never change the idea, the layout, the style, the words' meaning or the colours that were picked.

## 1. Know what was decided

Read the design rules of the project if there are any: tokens, a design system, notes. What they say is right, and what differs from them is a slip. If there are none, what the work does most often is the rule.

Then list what you are going to look at: every screen or piece, in every state it has (empty, full, loading, error, done; hover, pressed, focus, selected, disabled), in light and dark, in every language, at the sizes people use. Too much for one go? Begin with what people see most, and say what you left out.

## 2. Measure first

The eye misses 2 pixels, a number does not. Beside this file is `look.py`. It uses the browser that is already on the computer, hidden:

**For a page, always start with this one.** It takes about half a minute and does what is easily forgotten: narrow windows, focus and the pointer for up to 30 kinds of controls, and up to 30 button presses on local files. Run it again with `--dark` to check the dark setting.

`python <this folder>/look.py <page or address> --measure --tour`

Then look at the pictures it saved, and go on with:

| To | Run |
|---|---|
| list what almost matches in one state | `python <this folder>/look.py <page or address> --measure` |
| enlarge a part, with the pixel grid | `... --zoom ".toolbar" --times 8 --grid` |
| see the real pixels, blur included | `... --zoom ".toolbar" --pixels --scale 1.25` |
| see what moves when something is pressed or busy | `... --do "click:#save" --moved` |
| see a state | `... --do "hover:#save"`, also `hold:`, `focus:`, `type:`, `press:Tab` |
| see icons at real size and enlarged | `python <this folder>/look.py icons/*.svg --times 20` |

More with `--help`. A page that needs a sign-in: use the browser tool you have, run `measure.js` in the page, then `look.report()`. For a design file, read positions and sizes from its own tool. For a slide deck or a PDF, turn the pages into pictures first and measure on those.

The list shows places to look at, not mistakes. Look at each one before you call it a slip. Every line ends up in your report: fixed, left as it is with the reason, or for the user. Buttons in a page that is not a file are not pressed by the tour: press the harmless ones yourself with `--do`.

## 3. Then look, enlarged

Look at every piece twice: enlarged 8 to 20 times, and at its real size. Never judge from the whole screen alone. Go through [checks.md](checks.md), the part for this kind of work.

- **One kind at a time, over the whole piece:** gaps, then corners, then edges, then icons, then words. Who looks for everything at once misses most of it.
- **Write down everything you see.** Seeing something and passing over it without a word is the worst slip of all. Small is no reason to leave it out, "I left it because" is fine.
- **One found, look for its family.** A notch in one icon: check all the others for notches. A gap that is off on one screen: check the same gap on every screen.
- **Trust the eye over the number where shapes trick it.** A triangle in a circle, a round letter beside a flat one and an icon beside text often need to be off by the number to look right. If it looks right at real size, leave it and say so.

## 4. Fix (not for "atd check")

- Fix the cause and not the one place: the shared style, the token, the component.
- Move the odd one to the rule, not the rule to the odd one.
- **Look again after every fix, just as closely.** A fix often leaves a new small step beside it. Go on until a full look, with `--measure --tour` for a page, finds nothing new, three rounds at most, then say what is left.
- Look at the neighbours and the other states of what you changed. Run the project's tests if it has any.
- **Repair, never add.** A state that is there and looks wrong is yours. What was never there is not: a hover effect, a button that switches itself off, a new label, other logic. Put it under "For you".
- Something breaks at a size people use (cut off, on top of something else, wider than the screen)? Make the smallest repair that keeps the arrangement: let it wrap, shrink or scroll in its own box. If only another arrangement helps, put it under "For you".
- If a fix would change what the user picked, or the layout, do not make it. Put it under "For you".
- Work that is already approved, printed or handed over: only report.

## 5. Report

Short, in the chat:

1. A picture of before and after, enlarged, with the parts that changed next to each other. If you cannot make one, give the numbers before and after.
2. What was fixed: one line each, where, what was off, what it is now. The most visible first.
3. **Left as it is:** what you saw and did not change, and why.
4. **For you:** what needs a decision, with your suggestion.
5. **Looked at:** which pieces, states, sizes and screen scales. **Not looked at:** the rest. "Nothing found" needs this line as well.

Never say "perfect" or "pixel perfect". Say what you looked at and what you found.
