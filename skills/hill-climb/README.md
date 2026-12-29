# hill-climb

Say "hill climb this draft" or "hill climb this icon to 8". The first round scores what you have. After each fix a new judge compares the revision with the best copy so far without knowing which is newer. You get the best copy and a short account of what changed.

The default target is 9 out of 10. The skill stops at the target, after three rounds including the first or when no real fault remains.

## Set it up

In Claude Code, add the marketplace as shown on the [main page](../../README.md#install), then run

```
/plugin install hill-climb@ek-skills
```

Or copy just `skills/hill-climb` into your tool's skills folder. Start a new chat and say "hill climb". Any tool can read `SKILL.md` directly.

## Who scores

By default a fresh subagent of your tool is the only judge each round. Solo use needs no script or other skill. Without subagents your tool tells you the scores are not blind. For a measurable goal such as file size, the measurement decides.

For "hill climb with the crew" or a named outside judge, install [ask-the-crew](../ask-the-crew) alongside this skill. It runs the outside tools and keeps their settings in one place. You need Python 3.10 or newer and, for pictures, Pillow (`python -m pip install Pillow`). Only judges that see the actual pictures can score them.

Outside judges receive the brief, checks and work. Leave out personal data, secrets and client names. Each round counts towards the tools' limits.

## What has been tried

The private version ran text rounds and picture scoring on Windows. Here Windows tests used simulated judges for comparisons, ties and stopping after three rounds. The solo instructions took a short shop text from 3.6 to 9.4 in two rounds with Claude Code. Live outside judges have not been tried here.

Thanks to [tstack](https://github.com/t3dotgg/tstack) for the idea.

License: [MIT](../../LICENSE).
