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

**Apple Silicon and macOS only.** The pipeline assumes Homebrew paths, the
keg-only `ffmpeg-full` build, and Apple-native speech synthesis. It will not run
on Linux or Windows without work, and `setup_check.py` says so rather than
failing halfway through.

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

- The `terminal` and `code` strategies are written but have never been run.
- No cold-agent evaluation has been done; everything it has produced so far was
  driven by whoever wrote it.
- Variety across videos currently comes from palette and transitions only. There
  is one card layout, so two demos still share a composition.

See `../../TODO.md` at the repository root.
