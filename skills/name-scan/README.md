# name-scan

Looks up what a name already means in other languages, before you choose it.

You ask your AI tool for a product name and it says "Mist, fresh and light". It does not tell you that "Mist" is the German word for manure. This skill makes the AI look up every candidate in [Wiktionary](https://en.wiktionary.org), a free dictionary that explains words of very many languages in English, before it shows you the list.

Each name is looked up as written, in lower case, joined (`Concert A` as `concerta`), with accents, word by word for parts longer than two letters or digits, and as the Latin spelling of a word in another script, such as Greek, Russian or Japanese. The AI then adds which names sound like a bad word to it. These remarks are marked as guesses.

## Set up

In Claude Code, add the list once, as the [main page](../../README.md#install) shows. Then type:

```
/plugin install name-scan@ek-skills
```

Or copy the folder `skills/name-scan` into `~/.claude/skills`. Another tool: tell it to read the `SKILL.md`.

It needs Python 3.10 or newer and the internet.

## Use

It opens when the AI is about to propose names, or when you ask.

> **You:** Is "Vriso" a good name for a travel app?
>
> **AI:** I would drop it. In Greek, "vríso" is a form of the verb "to insult, to swear at".
>
> **You:** And "Zelvaro"?
>
> **AI:** Made up. Nothing found: every lookup was answered, and no page holds that name. My guess: no bad sound in the languages I know. Not covered: trademarks, domains and the ear of a native speaker.

"Nothing found" and "not measured" are two different answers. If the dictionary did not reply, the AI has to say "not measured". It may not call the name clean.

## Good to know

- **Your names leave your computer.** They are sent to Wiktionary, a site of the Wikimedia Foundation. Say so if a name is secret, then the AI asks first.
- Slang from Urban Dictionary is an extra (`--urban`). It is unofficial: that site documents no public interface, so it can stop working at any time, and anybody can write an entry there.
- A name takes from about five seconds to a minute and a half. The script asks one question at a time and waits when the site tells it to.
- It costs nothing and needs no account.
- It is not a trademark, domain or user name check.
- A dictionary misses new and regional slang, many inflected forms and small languages. Before a name is final, let someone who grew up with the language hear it.

## Tried

- By hand with six names: Vriso, Pic, Kuso, Mist, Concert A and Zelvaro. It found the Greek insult, the Turkish swear word, the Japanese word for excrement, the German word for manure, and that Concert A without the space is the name of a drug. It found nothing for Zelvaro.
- Windows 11, Python 3.12: 25 automatic tests with made-up answers.
- In a fresh Claude Code session, "suggest three short names for a travel app; I also like Vriso" opened the skill. It looked up six names, dropped Vriso and gave the reason, and named the meanings of the others. This took six minutes, because it looked four names up twice. The instructions now tell it not to.
- Not tried: macOS, Linux, other AI tools.

The meanings come from Wiktionary and are under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

License: [MIT](../../LICENSE).
