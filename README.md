# moko-forge

Claude Code plugins by Mohsin Kokab ([kokab.dev](https://kokab.dev)).

This repository is a **plugin marketplace**: `.claude-plugin/marketplace.json`
lists what it offers, and each plugin lives under `plugins/`.

## Install

```
/plugin marketplace add Mo-Ko/moko-forge
/plugin install demo-video@moko-forge
```

For local development, point the marketplace at a checkout instead:

```
/plugin marketplace add /path/to/moko-forge
```

## Platform support

**Today: macOS on Apple Silicon.** The plugin will *install* anywhere Claude Code
runs, because installing is just fetching files. It will then stop at
`setup_check.py` with a clear message rather than failing halfway through a
render.

The core is portable; the toolchain detection is not. Four things are
macOS-specific, and they are all small:

| What | Where | Linux / Windows situation |
|---|---|---|
| Homebrew ffmpeg path | `scripts/lib.py`, `scripts/lib.mjs` | Already falls back to `ffmpeg` on `PATH` **if that build has libass**. A distro ffmpeg usually does, so Linux may need no change here at all. |
| Platform gate and `brew` | `scripts/setup_check.py` | Needs an `apt`/`dnf`/`winget` branch. The packages themselves (`ffmpeg`, `espeak-ng`, `woff2`) exist on Linux; on Windows `espeak-ng` and `woff2` are more awkward. |
| Cached Chrome path | `scripts/lib.mjs` | Hardcodes `chrome-mac-arm64/Google Chrome for Testing.app`. Linux is `chrome-linux64/chrome`, Windows `chrome-win64/chrome.exe`. A one-function change. |
| `afplay` in an audition hint | `scripts/narrate.py` | Cosmetic. One printed line. |

Everything else already runs cross-platform: Kokoro and torch, puppeteer and
Chrome, ffmpeg, and every browser-side script.

**Realistic effort:** Linux is a modest job, mostly `setup_check.py` and the
Chrome path. Windows is harder, mainly because `espeak-ng` (Kokoro's phonemiser)
and `woff2_decompress` are not one-command installs there.

Contributions welcome. If you run this on Linux, the honest first step is to try
it and see how far it gets before `setup_check.py` objects.

## Plugins

### demo-video

Turns a local repository into a short narrated, captioned demo video suitable
for the top of a README, a LinkedIn post, or a job application.

The whole pipeline is local and free. Narration comes from Kokoro-82M running on
device, which matters for a reason beyond cost: its per-token timings map onto
*your* script's graphemes, so `POST /posts` stays `POST /posts` in the captions
rather than being expanded into words that appear nowhere in what you wrote.

What it does, in order: understands the repo and says so, picks a capture
strategy, writes a plan file, narrates, probes every selector, renders a
storyboard for approval, records, assembles, and verifies.

**Design that adapts to the project.** Title and closing cards derive their
palette and typefaces from the app itself by sampling what the browser actually
paints, so the cards look like they belong to the product rather than to a video
tool. Transitions are chosen deterministically from a hash of the repo name, so
one project always cuts the same way and two projects rarely do.

**It refuses to guess.** A click that lands on the wrong element records
perfectly happily while the narration claims something happened, which is the
most expensive failure in this kind of pipeline because nothing crashes. The
probe resolves every selector before recording and reports ambiguity; the final
gate measures loudness, dead air, colour range and caption language rather than
declaring success.

Requirements are macOS with Apple Silicon, Homebrew `ffmpeg-full`, Node, and a
Python environment for the TTS. `scripts/setup_check.py` reports what is missing
and installs it only with consent.

See `plugins/demo-video/skills/demo-video/SKILL.md`.

## Notes

`plugins/demo-video/skills/demo-video/package.json` deliberately does not exist.
An earlier copy pinned a puppeteer version whose Chrome build had never been
downloaded, and the resulting launch failure was swallowed by a fallback path —
producing a white palette for a dark website. The skill now resolves puppeteer
from the project being filmed and falls back to any cached Chrome, so no
dependency is declared here at all.
