# demo-video

Turn a local repository into a short narrated, captioned demo video: something
to put at the top of a README, on LinkedIn, or in a job application.

Everything runs locally. No API keys, no paid tiers, no upload.

```
/plugin install demo-video@moko-forge
```

Then just ask: *"make a demo video for this repo"*.

## What it does

Understands the repo and states that understanding before planning anything.
Picks a capture strategy. Writes a plan file. Narrates. Probes every selector.
Renders a storyboard and stops for your approval. Records, assembles, verifies.
Output is landscape or native 9:16 vertical, chosen by the plan's viewport.

The approval checkpoint is deliberate: everything before it is cheap and
everything after it is not.

## Requirements

### System

| | Minimum | Comfortable |
|---|---|---|
| OS | macOS 13, Apple Silicon | macOS 14+ |
| RAM | 8 GB | 16 GB |
| Free disk | ~3 GB | |
| Node | 18+ | 22 |
| Python | 3.10 | 3.12 |

Measured peak memory during narration is **1.08 GB**, which is the heaviest
stage; a browser and ffmpeg run at other times, not simultaneously with it. 8 GB
is genuinely workable.

### Disk, measured

| | |
|---|---|
| Python environment (kokoro, torch, soundfile) | 1.0 GB |
| Chrome for Testing | 551 MB |
| Kokoro weights + spaCy model, downloaded on first run | 653 MB |
| `ffmpeg-full` | 57 MB |

## Platform support

**macOS is the tested platform.** Linux support has been implemented —
`setup_check.py` now detects `apt`/`dnf` and installs the same tools through
whichever is present, ffmpeg is verified by capability rather than assumed to
need a Homebrew-style `-full` build, and the cached-Chrome path is resolved
per `process.platform`/`process.arch` — but **it has not been run against a
real Linux machine**, only exercised through simulated platform detection.
Windows is not supported: `setup_check.py` says so plainly and lists what a
port would need, and never attempts an install.

| What | Where | Status |
|---|---|---|
| Homebrew ffmpeg path | `scripts/lib.py`, `scripts/lib.mjs` | Unchanged. Already falls back to `ffmpeg` on `PATH` **if that build has libass**, which a stock distro build usually has. |
| Platform gate and package manager | `scripts/setup_check.py` | Fixed. Detects `apt` or `dnf` and installs `ffmpeg`, `espeak-ng`, `woff2` through it; verifies ffmpeg by capability instead of a keg path. Windows reports unsupported and installs nothing. Implemented but untested on real Linux hardware. |
| Cached Chrome path | `scripts/lib.mjs` | Fixed. `cachedChromes()` now resolves per `process.platform`/`process.arch`: `chrome-mac-arm64`, `chrome-mac-x64`, `chrome-linux64/chrome`, or `chrome-win64/chrome.exe`. |
| `afplay` in the audition hint | `scripts/narrate.py` | Fixed. Picks `aplay`, `paplay`, or `ffplay` — whichever is on `PATH` — and falls back to just naming the file if none is found. |

Everything else already ran cross-platform before this pass: Kokoro and torch,
puppeteer and Chrome, ffmpeg, and every browser-side script.

Windows remains the real gap. `espeak-ng` and `woff2_decompress` are not
one-command installs there, and the venv layout (`Scripts\python.exe`, not
`bin/python`) is a different shape from what `setup_check.py` and `install()`
assume throughout. None of that was attempted here.

Contributions welcome — a real run on Linux especially, since this pass could
only simulate the platform, not test on it.

## What it installs, and what it will not

Run the check first. It reports before it touches anything:

```bash
python3 scripts/setup_check.py            # report only
python3 scripts/setup_check.py --install  # install what is missing
```

**Installs with `--install`, after you have seen the list:**

- `ffmpeg-full`, `espeak-ng`, `woff2` from **Homebrew core**
- `kokoro` and `soundfile` from **PyPI**, into an isolated environment at
  `~/.demo-video/venv`

Nothing goes into the project being filmed, and nothing is installed globally
into your Python. Everything comes from Homebrew core or first-party PyPI; there
are no obscure or single-maintainer dependencies.

**Reports but will not install:**

- **Node.** Version managers make automatic Node installs a bad idea, so it
  prints the command and leaves it to you.
- **Chrome.** Resolved from the project being filmed if it already has
  puppeteer, otherwise from any Chrome already cached. If none exists it says
  `npx puppeteer browsers install chrome` rather than downloading half a
  gigabyte unasked.

**Why `ffmpeg-full` rather than plain `ffmpeg`:** the default Homebrew build has
no libass and cannot burn captions. It fails at the very last step, after a
capture run has already been paid for. `ffmpeg-full` is keg-only, so it installs
alongside your existing ffmpeg and changes nothing about it; every script here
resolves the full path explicitly.

## What it will not do to your repo

- **Never modifies the repository being filmed.** Not to add test IDs, not to
  adjust layout. The demo has to show the thing that actually ships.
- **Writes nothing into it either.** Plan, renders and temporary files live in
  `~/.demo-videos/<repo-name>/`, so a demo can be made of a repo you only have
  read access to.
- **Starts servers only with permission**, and stops only what it started. A dev
  server you were already running is left alone.

## Design that adapts to the project

Title and closing cards derive their palette and typefaces from the app itself,
by sampling what the browser actually paints. That survives Tailwind, CSS-in-JS,
design tokens and dark mode, because computed styles are what was rendered
rather than what a config declared. Cards then look like they belong to the
product instead of to a video tool.

Card motion is authored in CSS and captured deterministically by pausing the Web
Animations API and seeking frame by frame, so a re-render reproduces the
original byte for byte rather than drifting with wall-clock timing.

Transitions are chosen from a hash of the repo name, varied per cut and never
repeating a direction consecutively. One project always cuts the same way; two
projects rarely do.

## Why it refuses to guess

The most expensive failure in this kind of pipeline is not a crash. It is a
click that lands on the wrong element: the beat records perfectly happily, the
narration claims something happened, and nobody notices until the finished cut
is watched. So the probe resolves every selector before recording and reports
ambiguity, and the final gate measures loudness, dead air, colour range and
caption language rather than declaring success.

## Known gaps

- The `code` strategy is written but has never been run. `terminal` has now
  shipped real videos; its first run surfaced six bugs, all fixed.
- No cold-agent evaluation has been done; everything it has produced so far was
  driven by whoever wrote it.
- Variety across videos currently comes from palette and transitions only. There
  is one card layout, so two demos still share a composition.

See `../../TODO.md` at the repository root.
