# Skill: demo-video

Part of the **demo-video** plugin. See the plugin README for requirements,
installation and platform support; this file is about using the skill.

## Invoking it

There is nothing to type. Ask for what you want:

> make a demo video for this repo
> I need something for the top of my README
> record a walkthrough of this app for LinkedIn
> re-record the demo, the UI changed
> make a pitch video that gets clients to book a call

That last one switches the skill into **pitch mode**: same pipeline, but the
video is organised around the buyer's problem instead of the product — cold
open on the payoff, problem before product, proof on screen, and a `cta` end
card with one action and the exact place to take it. It also asks three extra
questions up front (who the one viewer is, what they get, the one action) and
turns on faster cuts plus a slow drift on every filmed shot, so nothing sits
static. The playbook lives in `references/pitch.md`.

## The workflow

Eight stages. Everything before the approval checkpoint is cheap; everything
after it is not, which is why the checkpoint sits where it does.

| | Stage | What happens |
|---|---|---|
| 0 | Toolchain | `setup_check.py` reports what is missing, installs only with consent |
| 1 | Understand | Reads the repo and states its understanding **before** planning |
| 2 | Strategy | `web`, `terminal` or `code`, chosen by what the project's users look at |
| 3 | Gather | Identity, publish destination, demo language, who narrates, app startup, quota costs |
| 4 | Plan | Writes `demo.json`, then derives the palette and fonts from the project |
| 5 | Narrate | Local TTS (Kokoro for English, Piper for German) or your own recording; prints each beat's real duration to tune against |
| 6 | **Approve** | Probe every selector, render a storyboard, **stop for you** |
| 7 | Record, assemble, verify | Capture, cut, and a measured pass/fail gate |
| 8 | Deliver | The MP4, chosen stills, and copy written for that destination |

## Files it writes

Everything lands in `~/.demo-videos/<repo-name>/`. **The repository being filmed
is never written to**, so a demo can be made of a repo you only have read access
to.

```
~/.demo-videos/<repo>/
  demo.json          the plan: every shot, what is said, what is clicked
  storyboard.png     one frame per beat, for the approval checkpoint
  probe/             a screenshot of every element the plan targets
  audio/ timings/    narration and its word-level timings
  cards/ clips/      rendered cards and per-beat capture
  out/demo.mp4       the finished video
  out/demo-social.mp4  optional 9:16 or 1:1 crop
  out/captions.srt
```

For a TikTok or Reels short, set `config.viewport` to 1080x1920 instead of
cropping: the frame, cards and caption geometry all follow the plan, and
`captions.py --karaoke` switches to per-word highlights.

## Language and voice

Three knobs, same precedence everywhere (beat > plan `config` > user config >
default):

- `language` — `"en"` (Kokoro) or `"de"` (Piper, `de_DE-thorsten-high`
  recommended). Budget ~1.7 words/sec for German narration vs 2.0 for English.
- `voice` — any installed Kokoro or Piper voice. Browse and install more with
  `narrate.py --voices-available --language de` and `--install-voice <name>`;
  installs are gated on a machine-compatibility check.
- `narrationSource` — `"tts"` (default) or `"recorded"`: `narrate.py` lists
  the beats still missing your voice and prints the exact
  `record_voice.py --beat <id>` command for each.

Mismatches refuse loudly — a Kokoro voice with `language: "de"`, an
uninstalled Piper model, or a silent take all stop the run with the fix named.

## Scripts

Each takes `--plan` and `--workspace`. They run from the skill directory and are
not copied into your project.

| Script | Stage |
|---|---|
| `setup_check.py` | toolchain report, consented install |
| `theme.mjs` | derive palette and fonts from the project (`--write` merges into the plan) |
| `narrate.py` | narration + word timings (`--audition` compares voices; `--voices-available` / `--install-voice` browse and install the Piper catalog) |
| `record_voice.py` | record a beat in your own voice, or ingest a WAV with `--from-file` |
| `align.py` | whisper word timings for audio the TTS did not time |
| `captions.py` | ASS + SRT from those timings |
| `cards.mjs` | animated title, closing and cta cards, captured deterministically |
| `probe.mjs` | resolves every selector, reports ambiguity |
| `storyboard.mjs` | contact sheet of each beat's end state |
| `surface.py` | builds a terminal or editor surface for projects with no UI |
| `record.mjs` | browser capture with a synthetic cursor |
| `build.py` | zoom, drift motion, transitions, captions, encode, social crop |
| `verify.py` | measured pass/fail gate |

## References

Read the one matching your project before writing a plan; each describes a
genuinely different capture approach.

- `references/plan-schema.md` — the plan format, every action verb, a worked example
- `references/pitch.md` — pitch mode: the arc, the copy rules, pacing, the cta card
- `references/web-app.md` — browser capture, selectors, app startup, fonts
- `references/cli-tool.md` — terminal capture for CLI tools
- `references/library-api.md` — code-and-output demos for projects with no UI

## When something goes wrong

**Captions are in the wrong font.** libass cannot read `.woff2`. Decode the
project's font to `.ttf` into `<workspace>/fonts/` and `build.py` will find it.

**A beat filmed the wrong thing.** Almost always an unscoped text selector
matching a nav or sidebar entry earlier in the DOM. Run `probe.mjs`; fix
anything it grades `ambiguous` by adding a `within` scope.

**"Could not find Chrome (ver. X)."** A puppeteer copy pinned a browser that was
never downloaded. `launchBrowser` falls back to any cached build, so this only
surfaces when none exists: `npx puppeteer browsers install chrome`.

**The voice spells a word letter by letter.** All-caps words the TTS does not
know (README) come out as letters. Set the sound with a phoneme link in the
narration, `[README](/ɹˈidmi/)`; the caption keeps the original spelling.

**Dead air in the finished cut.** A beat's visuals ran out before its narration.
Lengthen the actions rather than the tolerance.

**A panel is too small to read.** Do not zoom harder. Browser screencast delivers
frames at CSS viewport size regardless of `deviceScaleFactor`, so there is no
higher-resolution master to crop into. Widen the panel at capture time using a
stored UI preference in `config.localStorage`.

## Known gaps

- The `code` strategy is written but has never been run. `terminal` has now
  shipped real videos; its first run surfaced six bugs, so expect `code` to
  need the same shakedown.
- Variety across videos comes from palette and transitions only. One card
  layout, so two demos still share a composition.
- No cold-agent evaluation. Everything it has produced was driven by whoever
  wrote it, which is the weakest possible test of whether these instructions
  stand on their own.
