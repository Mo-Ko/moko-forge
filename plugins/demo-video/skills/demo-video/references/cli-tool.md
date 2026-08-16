# Capturing a CLI tool

A terminal tool has nothing to film, and a raw terminal recording is the wrong
answer anyway: your shell prompt, your font, your colour scheme and your window
chrome all end up in a portfolio piece, and none of them are the project.

Instead, `surface.py` **runs the real commands**, captures their real output, and
replays them in a controlled terminal rendered in HTML. The output is genuine —
if a command fails you see the failure — but the presentation is yours, and the
existing zoom, caption and cursor machinery works unchanged.

## How it fits together

Set `"strategy": "terminal"` and give beats a `surface` block:

```jsonc
{
  "id": "02-run",
  "narration": "Point it at a directory and it finds every unused export.",
  "roi": null,
  "surface": {
    "panes": [""],
    "steps": [
      { "run": "npx knip --reporter compact", "cps": 30, "think": 400 },
      { "pause": 900 }
    ]
  },
  "actions": [
    { "do": "goto", "url": "file://<workspace>/surface/index.html?beat=02-run" },
    { "do": "waitFor", "selector": "body[data-state=done]" },
    { "do": "hold", "ms": 1200 }
  ]
}
```

Then, before recording:

```bash
<venv>/bin/python <skill>/scripts/surface.py --plan <plan> --workspace <ws>
```

It executes each `run` in the repo root, embeds the captured output, and writes
the page. Every command is echoed as it runs so nothing executes unseen. Use
`--dry-run` to build the page from `output` values already in the plan when you
do not want to execute anything.

## Step fields

| Field | Effect |
|---|---|
| `run` | command to execute; its stdout+stderr become the output |
| `type` | text typed on screen; defaults to `run` |
| `output` | literal output, when you are not executing |
| `prompt` | prompt string; defaults to `config.surface.prompt` |
| `cps` | typing speed in characters per second, ~26 reads naturally |
| `think` | pause after the command is typed, before output appears |
| `lineDelay` | delay between output lines, so it reads as running |
| `tone` | `ok` or `err` to colour the output |
| `pause` | pause after the step |
| `pane` | index, for two-pane layouts |

## Choosing what to show

- **One command per beat.** A beat that runs three commands has no single thing
  for the narration to be about.
- **Short output, or truncate it deliberately.** `| head -20` in the demo command
  is honest and keeps the frame readable. A 200-line dump is unreadable at 1080p
  and tells the viewer nothing.
- **Show the flag that matters.** The interesting part of a CLI is usually one
  option, not the happy path.
- **Failure is a good beat.** Tools that produce a clear, actionable error
  message should show it. It is often more persuasive than success, and `tone:
  "err"` colours it appropriately.

## Two panes

`"panes": ["command", "result"]` splits the window, useful for showing a config
file beside the output it produces. Route steps with `"pane": 0` / `"pane": 1`.
Beyond two panes nothing is legible at 1080p.

## Typing speed

Real typing on video is slow and boring; instant text does not read as a person
using a tool. Around 26–34 characters per second is the range that looks
purposeful. Long commands should go faster than short ones — the viewer is
reading the shape of the command, not every character.

## What not to do

- Do not film your actual terminal. Prompt, theme and window chrome date the
  video and distract from the project.
- Do not fake output. `surface.py` runs commands for real precisely so the demo
  cannot drift from what the tool does. Use `--dry-run` only for a command that
  genuinely cannot run on your machine, and say so when you hand over.
- Do not use `asciinema`-style players. They need a player to be embedded, which
  rules out LinkedIn and most README contexts.
