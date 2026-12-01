# moko-forge — Claude Code plugin marketplace

**moko-forge** is a [Claude Code](https://claude.com/claude-code) plugin
marketplace by Mohsin Kokab ([kokab.dev](https://kokab.dev)). It currently
ships two plugins:

- **demo-video**: an AI agent skill that turns any local code repository
  into a narrated, captioned demo video (MP4) — entirely on your machine, with
  free local text-to-speech (Kokoro-82M for English, Piper for German — or your
  own recorded voice), Puppeteer screen recording, and ffmpeg assembly. No API
  keys, no cloud uploads, no paid tiers.
- **cv-builder**: tailors a CV, cover letter and email to one job posting
  using only facts from your own career profile, renders ATS-readable PDFs,
  and verifies every claim before handing over.

This repository is a **plugin marketplace**: `.claude-plugin/marketplace.json`
lists what it offers, and each plugin lives under `plugins/`.

## Install

Inside Claude Code, add the marketplace once, then install whichever plugins you
want:

```
/plugin marketplace add Mo-Ko/moko-forge
/plugin install demo-video@moko-forge
/plugin install cv-builder@moko-forge
```

Check it worked with `/plugin` — installed plugins and the skills they bring
appear in the list. Skills are invoked by describing what you want rather than
by name, so after installing `demo-video` you can just say *"make a demo video
for this repo"*.

Update later, or work against a local checkout:

```
/plugin marketplace update moko-forge
/plugin marketplace add /path/to/moko-forge     # local development
```

## Platform support

**cv-builder** runs wherever Python 3.9+ and Pango do: macOS and Linux are
covered by `setup_check.py`; Windows works with WeasyPrint's documented
Windows setup.

**demo-video: today macOS on Apple Silicon.** The plugin will *install* anywhere Claude Code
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

## Plugins and skills

### demo-video

Turns a local repository into a short narrated, captioned demo video suitable
for the top of a README, a LinkedIn post, or a job application. Everything runs
on your machine: no API keys, no paid tiers, nothing uploaded.

**Skills in this plugin**

| Skill | What it does | Say something like |
|---|---|---|
| `demo-video` | Understands a repo, plans the shots, records the app, and assembles a finished MP4 with animated title and closing cards | *"make a demo video for this repo"*, *"I need a video for my README"*, *"record a walkthrough for LinkedIn"* |

**Documentation**

- Plugin: [`plugins/demo-video/README.md`](plugins/demo-video/README.md) — requirements, what it installs, platform support
- Skill: [`plugins/demo-video/skills/demo-video/README.md`](plugins/demo-video/skills/demo-video/README.md) — the workflow, scripts, troubleshooting

The whole pipeline is local and free. Narration comes from Kokoro-82M running on
device, which matters for a reason beyond cost: its per-token timings map onto
*your* script's graphemes, so `POST /posts` stays `POST /posts` in the captions
rather than being expanded into words that appear nowhere in what you wrote.

Narration is not English-only and not synthetic-only: set `language: "de"` and
it renders through a Piper voice instead, or say you want to narrate yourself
and it records your microphone per beat — either way local whisper alignment
keeps the word-level captions. Any Piper catalog voice can be installed on
demand, behind a machine-compatibility check that refuses or warns before
downloading anything.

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

### cv-builder

One job posting in, one tailored application out: CV and cover letter as
tagged, ATS-readable PDFs, a short email to the hiring manager, and a private
prep report. Built from a personal pipeline that was used for 100+ real
applications, rewritten as a skill.

**Skills in this plugin**

| Skill | What it does | Say something like |
|---|---|---|
| `cv-builder` | Builds your career profile once, reads each posting for what the hiring team wants and fears, picks a positioning angle, writes and renders the application, and verifies style, facts and PDF parsing | *"tailor my CV for this job"*, *"write a cover letter for this posting"*, *"Anschreiben für diese Stelle"*, *"have I applied here before?"* |

**It never invents.** Your `career_profile.json` is the only source of facts.
`verify.py` rejects any employer, title, date, skill or number that is not in
it, bans the stock phrases and dashes recruiters now read as AI-written, and
reads the rendered PDF back as an ATS would. Markets: international English,
or `de` with DIN 5008 letter conventions, optional photo, and work-permit line.

Requirements are Python 3.9+ and Pango. See
[`plugins/cv-builder/README.md`](plugins/cv-builder/README.md) and
`plugins/cv-builder/skills/cv-builder/SKILL.md`.

## Contributing

After cloning, wire up the repository's leak-guard hooks once (git does not
sync hook configuration):

```
git config core.hooksPath .githooks
```

The hooks run [gitleaks](https://github.com/gitleaks/gitleaks) plus
machine-derived personal-data checks before every commit and push; CI re-scans
on every push as the last net. See `.gitleaks.toml` and
`scripts/leak-guard.sh`.

## Dependency licences

Nothing is vendored here. Plugins install their tools onto your machine and
invoke them, which is why this repository can carry a permissive licence ([MIT](LICENSE)) while
some of the tools it calls are copyleft.

| Permissive | |
|---|---|
| kokoro, misaki, Kokoro-82M weights, transformers, puppeteer | Apache-2.0 |
| soundfile, torch, numpy | BSD-3-Clause |
| spaCy, woff2 | MIT |
| WeasyPrint, Jinja2, pypdf (cv-builder) | BSD-3-Clause |
| Pango (cv-builder, system library) | LGPL-2.1, dynamically loaded |

| Copyleft | | How it is used |
|---|---|---|
| ffmpeg-full | GPL-3.0-or-later | invoked as a subprocess |
| espeak-ng | GPL-3.0-or-later | loaded by Kokoro's phonemiser |
| phonemizer-fork | GPL-3.0-or-later | imported in-process by kokoro |
| num2words | LGPL | library use |

Chrome for Testing is proprietary (Google's terms), free to use, and downloaded
by puppeteer.

Invoking a GPL program through its CLI does not make the caller a derivative
work, which is why plenty of permissively-licensed tools shell out to ffmpeg.
**If you ever bundle these binaries into a distributable** - a Docker image, a
PyInstaller build, an installer package - you would be *distributing* GPL code
and the obligations would attach to the whole work. Keep them as things the user
installs. Conventional reading, not legal advice.

## Notes

`plugins/demo-video/skills/demo-video/package.json` deliberately does not exist.
An earlier copy pinned a puppeteer version whose Chrome build had never been
downloaded, and the resulting launch failure was swallowed by a fallback path —
producing a white palette for a dark website. The skill now resolves puppeteer
from the project being filmed and falls back to any cached Chrome, so no
dependency is declared here at all.
