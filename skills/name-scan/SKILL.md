---
name: name-scan
description: "Checks candidate names for a bad or unwanted meaning in other languages before anybody proposes them. Looks every name up in Wiktionary, which explains words of all languages, with accents, joined forms and words in other scripts. Opens right before you show the user a candidate name for a product, app, brand, project, company or user account, and when the user says \"name scan\", \"name check\", \"does this name mean something bad\", \"what does this name mean in other languages\" or \"is this name safe abroad\". Not for names of variables, files, branches or people, and not a trademark or domain check."
---

# Name scan

A name that sounds fine to you can be an insult, a body part or a disease in another language. Your memory is not a check: you know many words, but you do not notice the one you do not know. So a script looks the name up, and you add what a dictionary cannot hold.

`<this folder>` is the folder of this SKILL.md. The script needs Python 3.10 or newer and nothing else. Where `python` is missing, use `python3`.

## Before the first lookup
The script sends the names to en.wiktionary.org, a site of the Wikimedia Foundation. With `--urban` it also sends them to Urban Dictionary. If the user called a name secret or unannounced, say this and wait for a yes. Otherwise start.

## Steps
1. Make the list of candidates. Show none of them yet.
2. Look them all up:

   ```
   python "<this folder>/scan.py" "Night Owl" Vriso Zelvaro
   ```

   A name takes from about five seconds to a minute and a half: the requests go out one after the other. With more than three names, run it in the background or in groups of three. Options: `--urban` adds English slang from Urban Dictionary; `--json <file>` keeps every meaning in full length.
3. Read the exit code:

   | Code | Meaning |
   |---|---|
   | 0 | nothing found for any name |
   | 1 | at least one name has a meaning, or a page `[?]` that you must open yourself; read the lines |
   | 2 | at least one lookup failed; that name is "not measured" |
   | 64 | wrong use |

   After code 2, wait a minute, or as long as the output says the site asks for, and run the script again for the names in its last line. If it fails again, report those names as "not measured". Never call them clean, and do not send other requests to get around a refusal.
4. Read every line, also the ones without `[!]`. The mark only shows that a word such as "vulgar" or "disease" stands in the explanation. A bad meaning can come without the mark, and a marked line can be harmless. A line that begins with "note:" says what was not compared: pass it on with the result.
5. Judge the meanings:
   - Drop the name when a meaning is a swear word, an insult, sex, excrement, disease, death, drugs or a political crime, in a language that people speak today. Say which one it was.
   - A dead or very small language, or a rare technical sense: keep the name and tell the user.
   - A neutral meaning: keep the name and tell the user. It can even help.
   - "Plural of X" or "form of X": the meaning of X counts.
6. Add your own reading of sound and look. Say the name aloud in the large languages. Does it sound like a bad word, or does it look like one when the spaces are gone, as in a web address? Mark each such remark as "guess". If you can write down the word you suspect, look that word up with the script; then it is no longer a guess.
7. Show the names. For each one:
   - what kind of name it is: a real word (language, meaning), built from a word (which one), or made up;
   - what was found, with the language;
   - your guesses, marked as guesses;
   - without a meaning, the words "nothing found" or "not measured". They are different: "nothing found" means every lookup was answered and nothing matched in the results compared; "not measured" means an answer is missing.

   Name the dropped candidates in one line with the reason, so that nobody proposes them again.

## Urban Dictionary
Use `--urban` only when the user asks for slang, and then in the first run, because a second run looks everything up again. Tell the user that this source is unofficial: the site documents no public interface, the lookup can stop working at any time, and anybody can write an entry there, also as a joke. One odd entry there is no reason to drop a name.

## What this does not cover
Say this once, together with the result:
- Trademarks, company names, domains and free user names. They need their own check.
- People. Before a name is final, someone who grew up with the language should hear it. The dictionary misses regional slang, new slang, many inflected forms and small languages, and it does not know what a word reminds people of.
- Sound. The script compares spelling only. It finds a word in another script only under the Latin spelling that the dictionary uses.

"Nothing found" is never "this name is safe in every language".
