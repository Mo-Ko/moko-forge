---
name: demo-video
description: Produce a narrated, captioned demo or pitch video of a local code repository — understand what the project does, plan the shots, record the app, and assemble a finished MP4 with title, closing or call-to-action cards. Use this whenever someone wants to show off or sell a project on video: "make a demo video", "record a walkthrough of this repo", "I need a video for my README", "screencast this app", "something to put on LinkedIn / in a job application", "show this project in action", or when they ask for a portfolio piece, product demo, or launch video for code they have locally. Also use it for selling — "make a pitch video", "a sales video for my product", "a video that gets clients to reach out / buy / book a call", "promo video for my SaaS" — where it structures the video as a pitch ending in one call to action. Also use it when they ask to re-record or update an existing demo after a UI change. Applies to web apps, CLI tools, and libraries alike — the skill picks the right capture approach per project.
---

# Demo video from a repository

Turn a local repo into a short, narrated, captioned demo. The whole pipeline is
local and free: narration from a local TTS model, capture from a headless
browser, assembly with ffmpeg.

Two ideas do most of the work here, and everything else follows from them.

**Narration is authored first and everything else is fitted to it.** Narration
length is fixed the moment it is generated; visuals are elastic. Write the words,
measure them, then make the shots fit. The reverse — recording first, then
writing narration to match — means every re-record invalidates the audio.

**A plan file is the source of truth.** One JSON file describes every shot: what
is said, what is clicked, where to zoom. Change it and re-run. Nothing important
lives only in a script or in your head, which is what makes the video
regenerable after a UI change rather than something you re-shoot by hand.

## Ground rules

These are not stylistic preferences. Each one is a specific failure that is easy
to ship and hard to notice.

- **Never modify the repo you are filming.** Not to add test IDs, not to tweak
  layout. The demo must show the thing that actually ships. When a panel is too
  cramped to read, change it the way a *user* could — a viewport size, a stored
  UI preference — not by editing source.
- **Write nothing into the repo at all.** Plan, renders and temp files live in a
  workspace under `~/.demo-videos/<repo-name>/`. A demo can then be made of a
  repo you only have read access to.
- **Fail loudly rather than film the wrong thing.** A click that misses produces
  a beat where the narration claims something happened and the screen never
  changed. That is the most expensive bug in this pipeline because nothing
  crashes. Assert, and stop.
- **Verify by measuring.** "Looks fine" is not a check. `verify.py` measures
  loudness, dead air, colour range and language, and it is the last step.
- **The cards must look like the project, not like your last video.** Derive the
  palette and typefaces from the repo being filmed. A card in someone else's
  colours reads as a template dropped on top of the work, and the mismatch is
  most obvious at the cut between the card and the first real frame.
- **Only well-established dependencies.** Everything installs from Homebrew core
  or first-party PyPI. Before installing any package, confirm the package name
  really belongs to the project you think it does.

## Workflow

### 0. Check the toolchain

```bash
python3 <skill>/scripts/setup_check.py            # report
python3 <skill>/scripts/setup_check.py --install  # fix, with consent
```

Do not install without asking. Report what is missing and why, then install
what the user agrees to. macOS only — the paths and the keg-only ffmpeg-full
assumption do not hold elsewhere.

### 1. Understand the repo, and say so out loud

Read enough to describe the project in three sentences: what problem it solves,
what the single most impressive thing it does is, and how a user actually
exercises that. Look at the README, the entry points, the routes or commands,
and the tests. Tests are unusually good at revealing what the author thinks the
important behaviour is.

Then state your understanding to the user before planning anything. If you have
misread the project, everything downstream is wasted, and a one-paragraph
summary is the cheapest possible place to find that out.

The thing you are hunting for is **the argument** — the one moment that makes
someone believe the project is worth their attention. A demo that lists features
is forgettable; a demo that proves one non-obvious claim is not. Find that
moment and give it the most room.

### 1b. Demo or pitch?

Same pipeline, two different videos, and the difference is the goal, not the
repo. A **demo** shows how the thing works — README, portfolio, job
application. A **pitch** exists to make a specific viewer act — buy, book a
call, reach out — and is organised around that viewer's problem rather than
around the product.

When the stated goal is selling ("get clients", "promote my SaaS", "make
people reach out"), read `references/pitch.md` before planning and say you
are in pitch mode. It changes the arc (cold open on the payoff, problem
before product, a `cta` card instead of `closing`), adds three questions to
step 3 (who the one viewer is, what they get, the one action), and turns on
faster pacing and per-beat motion. Everything else below applies unchanged —
including the approval checkpoint and the verify gate.

### 2. Choose a capture strategy

| Project shape | Strategy | Read before planning |
|---|---|---|
| Web app, dashboard, anything with a UI | `web` | `references/web-app.md` |
| CLI tool, TUI, anything run in a terminal | `terminal` | `references/cli-tool.md` |
| Library, SDK, API with no interface | `code` | `references/library-api.md` |

Pick by what the *user* of the project actually looks at. A web framework's
users look at code, not at the framework's own homepage. Say which strategy you
chose and why, and read the matching reference before writing the plan — each
describes a genuinely different capture approach.

### 3. Gather what only the user knows

Ask for these together, in one round, with sensible suggestions prefilled:

- **Identity for the cards** — name and personal site. Suggest `git config
  user.name` and let them correct it.
- **Where the demo will be published** — README, Upwork or freelance portfolio,
  LinkedIn, a job application; they can pick several. This answer decides which
  deliverables step 8 produces and, more importantly, who the written copy is
  for: an Upwork client reads outcomes, a LinkedIn feed reads story, a README
  reads facts. Asking now costs one line; asking after the video exists means
  rewriting copy that could have been written for the right reader the first
  time.
- **How to start the app** (web strategy) — propose the exact commands from
  `package.json`, `docker-compose.yml`, a Procfile or the README, and the URL
  and health endpoint you expect. Start them once they confirm, and shut down
  anything you started when you are done.
- **Anything that costs money or quota.** If beats would trigger paid API calls,
  count them and say so before spending. Prefer pre-existing fixture state: a
  seeded database or an already-populated record makes most beats free and
  removes the waiting from the video at the same time.
- **Which language the demo speaks** — suggest the config file's `language`
  (or English when unset). English narrates with Kokoro; German narrates with
  a Piper voice (`de_DE-thorsten-high` is the tested default). Budget ~1.7
  words per second for German narration — German words run longer than the
  2 wps English budget.
- **Who narrates** — a synthesized voice, or the user's own recording. If
  they choose to speak, each beat is captured with `record_voice.py --beat
  <id>` (or `--from-file` for takes recorded elsewhere) after the plan is
  approved; timings come from local whisper alignment, so captions work the
  same either way.
- **Pitch mode only** — the three answers from `references/pitch.md`: the
  one viewer, the outcome they get (with an honest number where one exists),
  and the one action the video asks for. Ask them in this same round.

### 4. Write the plan

Write `demo.json` into the workspace. `references/plan-schema.md` has the full
schema and a worked example; read it before writing your first plan.

Shape the story in six to eight beats. A useful default arc:

1. Title card and the problem the project solves
2. The first real interaction
3. The thing it produces
4. Proof it is real, not a mock-up
5. **The argument** — the one moment from step 1, given the most room
6. Closing card

A pitch plan follows the arc in `references/pitch.md` instead — cold open on
the payoff, problem, turn, proof, ask — and ends on the `cta` card rather
than `closing`.

Writing the narration is the part that most affects how the result feels:

- **Write for the ear.** Contractions, short sentences, no subordinate clauses
  stacked three deep. Read it aloud; if you run out of breath, cut it.
- **Say what is on screen, not what the architecture is.** Depth belongs in the
  README. Ninety seconds buys one idea.
- **Avoid the tells.** No em dashes. Avoid *delve, seamless, leverage, robust,
  unlock, harness, testament,* and "not just X, but Y". `verify.py` checks for
  these, but writing them in and cleaning up later wastes a narration pass.
- **Spell identifiers the way they should appear in captions.** Timings map onto
  your exact text, so `POST /posts` stays `POST /posts` in the captions.
- **All-caps words the voice does not know get spelled letter by letter.**
  README comes out as r-e-a-d-m-e. Genuine initialisms are fine (DM, API), and
  so are ordinary words in caps (FORGE), but for anything else set the sound
  inline with a phoneme link: `[README](/ɹˈidmi/)`, `[JSON](/ʤˈAsən/)`. The
  override changes only the audio — the token text, and therefore the caption,
  keeps the original spelling. Get the phonemes right by checking, not by ear:
  KPipeline returns each token's phonemes, so print them for the line before
  rendering (misaki vowels: `i` ee, `ɛ` eh, `A` ay, `I` eye, `O` oh).

Budget roughly **2 words per second** of narration. Then set each beat's actions
so the visuals last about as long as its line — a beat whose visuals finish early
leaves a frozen screen, and there is no fixing that in the edit.

### 4b. Derive the card design from the project

```bash
node <skill>/scripts/theme.mjs --plan <plan> --workspace <ws> --write
```

Samples the running app for the colours it actually paints — background, panel,
border, text, and the accent used on buttons and links — then finds the font
files in the repo and writes all of it into the plan. Computed styles are ground
truth: they survive Tailwind, CSS-in-JS, design tokens and dark mode, because
they are what the browser painted rather than what a config declares.

With the app not running it falls back to reading `tailwind.config`, `:root`
custom properties and SCSS variables, which is weaker — a declared colour is not
necessarily a used one — so prefer sampling live.

Read what it reports before accepting it. Accent detection is the part most
likely to be wrong: it looks for the colour of the primary interactive
affordance, and a project whose buttons are plain grey has no accent to find. It
says so when that happens, and then you set `cards.theme.accent` by hand.

### 5. Narrate first

```bash
<venv>/bin/python <skill>/scripts/narrate.py --plan <plan> --workspace <ws>
```

This is fast, free and offline. It prints each beat's real duration, which is
what you tune the action timings against. Run it before recording anything.

For voice choice, `--audition` renders one line in several voices, and accepts
`--speed`. Neutral mid-register reads as documentary; bright "explainer"
voices undercut a technical demo. `narrate.py --voices` lists every voice
actually installed, grouped by prefix (`bm_*` British, `am_*` American, and so
on).

The user may pick any voice, not just the defaults. `narrate.py
--voices-available --language de` lists the full installable catalog with a
per-voice machine-compatibility verdict (platform, ONNX runtime, disk) and
quality tier. Never agree to install a voice before running that check and
showing the verdict; a blocked voice is refused with its reason, and a
low-quality tier gets a spoken warning before consent. Install with
`narrate.py --install-voice <name>` only after the user confirms.

Machine-wide defaults — the voice you always reach for, its speed, caption
style, crossfade length, fps, target loudness, whether to always render a
social crop — belong in `~/.config/demo-video/config.json` (respects
`XDG_CONFIG_HOME`), not in every plan. Precedence is strict and the same
everywhere it applies: **a beat's own `voice` > the plan's `config` > this
file > the built-in default.** Identity — name, personal site — is not a key
here; it is asked per run in step 3, because it belongs to the video, not the
machine. A voice named anywhere in that chain that is not actually installed
refuses with a non-zero exit naming the voice and `--voices`, rather than
letting Kokoro silently fetch whatever it can reach.

Non-English narration uses Piper rather than Kokoro: pick a Piper voice
(`de_DE-*` for German), installed once with `narrate.py --install-voice
<voice>` (which checks machine compatibility first; it wraps `python -m
piper.download_voices`). A Kokoro voice with a non-English `language`, an
uninstalled Piper model, or a voice/language mismatch refuses with a
non-zero exit — never a silent fallback to English. Piper output and
recorded narration get word timings from `align.py` (local whisper); the
language is passed from config, never auto-detected.

### 6. Probe, storyboard, then stop for approval

```bash
node <skill>/scripts/probe.mjs      --plan <plan> --workspace <ws>
node <skill>/scripts/storyboard.mjs --plan <plan> --workspace <ws>
node <skill>/scripts/cards.mjs      --plan <plan> --workspace <ws>
```

**The probe is not optional.** It resolves every selector the plan references and
reports ambiguous or missing ones. Ambiguity is the failure that matters: a word
like "Blog" often appears in a nav or sidebar *earlier in the DOM* than the
button you meant, so an unscoped text match clicks the wrong element, the beat
records happily, and you find out when you watch the finished video. Fix every
ambiguous match with a `within` scope before recording.

**The storyboard is what the user approves.** It renders each beat's end state
into one contact sheet. A JSON plan cannot tell you the response pane is showing
placeholder gibberish, or that a leftover row from an earlier run is in shot, or
that the panel you care about is too small to read. A picture can.

Show the user the contact sheet, the narration text, and the beat durations.
Wait for approval. This checkpoint exists because everything after it is
expensive and everything before it is cheap.

### 7. Record, assemble, verify

```bash
node <skill>/scripts/record.mjs    --plan <plan> --workspace <ws>
<venv>/bin/python <skill>/scripts/captions.py --plan <plan> --workspace <ws>
<venv>/bin/python <skill>/scripts/build.py    --plan <plan> --workspace <ws> [--social 9:16]
<venv>/bin/python <skill>/scripts/verify.py   --plan <plan> --workspace <ws>
```

Beats are independent, so a bad one costs `--beat <id>` and a rebuild, not a
whole re-record.

`verify.py` is the gate. Do not report the video as finished until it passes.
When it flags something, fix the cause rather than the measurement: dead air
means a beat's visuals ran out before its narration, not that the threshold is
wrong.

### 8. Hand over the deliverables

Alongside `out/demo.mp4`, always produce:

- **A README embed snippet.** A relative-path video tag or link, ready to paste.
- **Screenshots.** Three to five full-resolution stills, chosen rather than
  sampled: the title card, the argument beat, and the payoff. The storyboard
  stage already wrote one per beat to `<workspace>/storyboard/<beat-id>.png`;
  copy the chosen ones into `out/` with names that say what they show. Every
  platform that takes a video also takes images, and a still is what survives
  when autoplay does not.

Then write the copy for each destination gathered in step 3. The video is the
same; the reader is not:

| Destination | What to write |
|---|---|
| Upwork / freelance portfolio | A client-facing description: the problem, the outcome, what you personally built. Lead with the result, not the stack — a client buys the outcome and hires the skills. |
| LinkedIn or other social | A short post: one-line hook, two or three sentences of story, link in the body where it is clickable rather than burned into a frame. Render the `--social 9:16` crop to go with it. |
| README / GitHub | Facts: what it does, the embed snippet, one screenshot below the video for readers whose connection never plays it. |
| Job application | One tight paragraph tying the demo to the role: what the video proves you can do, in the vocabulary of the posting. |
| Sales / client outreach (pitch mode) | The pitch in text form for the message that carries the video: the viewer's problem in one line, the outcome with its number, and the same single action as the cta card. Never introduce a second ask the video did not make. |

Then tell them the measured facts — duration, size, loudness, what verify
reported — and what you deliberately left out.

## Things that will bite you

Collected from real failures. Each cost a full recording run to find.

**A leftover dev server on the expected port poisons the theme.** Both cold
evaluation runs against web apps found an unrelated project already serving on
the documented port, and `theme.mjs` happily sampled the wrong app's palette.
Check what is actually answering (`curl` it, `lsof -i :PORT`) before sampling,
and re-derive by hand when in doubt.

**Two ffmpeg builds coexist on macOS.** The default Homebrew one has no libass
and cannot burn captions; it fails at the very last step, after capture. All
scripts resolve `/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg` explicitly. Never
invoke a bare `ffmpeg`.

**Text selectors match earlier DOM nodes than you expect.** Scope with `within`.
The probe catches this; heed it.

**`Cmd+A` is not select-all in headless Chromium**, and triple-click does not
reliably replace a long input value. Both leave the caret mid-string so new text
is appended and the field is visibly mangled. Use `setValue`, which selects via
the DOM and asserts the result.

**Browser screencast frames come out at the CSS viewport size** no matter what
`deviceScaleFactor` says. There is no higher-resolution master to zoom into.
Rendering at 2x still helps — the downsample supersamples the type — but if a
panel is unreadable, make it physically bigger at capture time rather than
zooming harder.

**Content at the frame edge cannot be centred by zooming.** The crop window
clamps against the edge and drags in whatever is next to it. Either widen the
element or shoot it full-frame.

**A slow operation with no progress indicator is dead air.** Record it and let
`waitForBusy` compress the span — the encoder scales only the frame durations
inside it, so a thirty-second model call becomes two seconds of sped-up activity
rather than half a minute of a frozen screen.

**Placeholder data ruins the payoff.** Many apps show schema-derived example
data that reads as word salad. Check what is actually on screen in the
storyboard, and frame it out or seed real data.

**A beat ending in a hold produces byte-identical frames**, which reads as the
video having stalled. `hold` drifts the cursor a few pixels for exactly this
reason; do not disable it without a reason.

## Reference files

- `references/plan-schema.md` — the plan format, every action verb, worked example
- `references/pitch.md` — pitch mode: the arc, the copy rules, the cta card
- `references/web-app.md` — browser capture, selectors, app startup
- `references/cli-tool.md` — terminal capture
- `references/library-api.md` — code-and-output demos for projects with no UI

## Scripts

All take `--plan` and `--workspace`. Run them from the skill directory; they are
not copied into the target repo.

| Script | Stage |
|---|---|
| `setup_check.py` | toolchain report and consented install |
| `narrate.py` | narration + word timings (`--audition` to compare voices) |
| `captions.py` | ASS + SRT from timings |
| `theme.mjs` | derive palette and fonts from the project (`--write` merges into the plan) |
| `cards.mjs` | title and closing cards |
| `probe.mjs` | selector resolution and ambiguity report |
| `storyboard.mjs` | contact sheet of each beat's end state |
| `record.mjs` | browser capture with synthetic cursor |
| `build.py` | zoom, crossfades, captions, encode, social crop |
| `align.py` | whisper word timings for audio the TTS did not time |
| `record_voice.py` | capture or ingest the user's own narration (`--list-devices`, `--from-file`) |
| `verify.py` | measured pass/fail gate |
