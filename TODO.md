# TODO

Ordered by what would actually change the output, not by effort.

## Config file and voice selection

The largest unbuilt piece, and the one requested explicitly.

- [x] `~/.config/demo-video/config.json` for everything except identity, which
      is asked per run by choice. Should cover: voice, caption style (font,
      size, position, scrim opacity), pacing (words-per-second budget,
      transition lengths, default holds, wait-compression target), encode
      settings (CRF, preset, target LUFS, resolution, fps), and which
      deliverables to produce.
- [x] Plan-level overrides win over config, config wins over built-in defaults.
      Keep the precedence explicit in `SKILL.md`; a silent three-way merge is
      hard to debug when a value is not what you expected.
- [x] Voice browser. Kokoro ships dozens (`bm_*` British, `am_*` American, and
      so on). `narrate.py --audition` already renders one line in a handful of
      candidates; extend it to list everything available and to accept a speed
      setting.
- [x] Per-beat voice override in the plan. Probably a gimmick for a closing
      line, but cheap once voices are configurable, and worth trying once before
      deciding it is a gimmick.
- [x] Decide what happens when a configured voice is not installed: fall back
      with a warning, or refuse. Falling back silently would mean a video
      narrated in the wrong voice with nothing saying so, which is the same
      class of failure as the palette bug.

## Style packs

Variety today comes from palette and transition only, so two videos still share
one composition.

- [x] Terminal / Phosphor: near-black, monospace, discrete `steps()` typing
      rather than easing, blinking block cursor, CSS scanlines.
- [x] Blueprint / Schematic: hairline grid, SVG paths that draw themselves via
      `stroke-dashoffset`, linear easing so it reads as mechanical.
- [x] Swiss Poster: flat saturated blocks, enormous type uncovered by
      `clip-path` masks rather than faded, 350-450ms and confident.
- [x] Pack chosen deterministically from the repo hash, same mechanism as the
      transition. Store the choice in the plan so it is visible and overridable.
- [x] Ambient Gradient is deliberately excluded: it needs blur, which is GPU
      path dependent and would cost byte-identical reproducibility.

## Finish eval iteration-1

The eval workspace (`~/.claude/skills/demo-video-workspace/iteration-1/`) is
half-run: one eval has both arms complete, the others stalled after metadata,
and nothing was ever graded. One pass through the skill-creator loop closes
this, exercises the `code` strategy, and produces the first cold-agent
evidence — the gaps listed under Correctness below.

- [ ] Draft assertions for the three committed evals in `evals/evals.json` —
      every `eval_metadata.json` currently has `"assertions": []`. Include one
      for the step-8 deliverables: three to five stills copied into `out/` and
      copy tailored to the destination the user named.
- [ ] Run the missing arms. `no-ui-library` end to end is the priority: it
      exercises the `code` strategy for the first time.
- [ ] Grade each run into `grading.json` (fields `text`, `passed`, `evidence`)
      and capture `timing.json` from the task notifications as runs finish.
- [ ] Aggregate with `python -m scripts.aggregate_benchmark` and review both
      tabs in the eval viewer (`generate_review.py`).
- [ ] Retroactively test the untested step-3/step-8 edit (publish-destination
      question, screenshots, per-platform copy). It shipped in violation of
      writing-skills' Iron Law — no failing test was run first — so watch a
      cold agent run an eval and confirm it asks where the demo will be
      published in the step-3 round, copies the chosen stills into `out/`, and
      tailors the copy to the named destination rather than emitting the old
      generic post text. If it does not, the wording needs tightening, not the
      agent blaming.
- [ ] Fold what the transcripts show back into `SKILL.md`, then tick the two
      Correctness bullets this pass covers.

## Correctness gaps

- [x] `verify.py` should assert card-frame determinism by hashing a few frames.
      The frame-0 fix (a throwaway capture at a *different* animation time) is
      empirical, not explained, so a Chrome update could regress it silently.
      Better to fail loudly than to ship a video nobody knows drifted.
- [x] `surface.py` executed for the first time (terminal strategy, two shipped
      videos). First runs surfaced six real bugs — raw ANSI codes, the appUrl
      gate on app-less plans, waitFor grading, frozen beat tails, fixed-size
      frames, no loudnorm — all fixed and committed. The `code` strategy is
      still unexercised; the eval pass above covers it.
- [ ] No cold-agent evaluation has been done. Everything the skill has produced
      was driven by someone who had just written it, which is the worst possible
      test of whether the instructions stand alone.

## Cross-platform support

Needed before this is genuinely usable by anyone who is not on a Mac.

- [x] `setup_check.py`: branch on platform and use `apt`/`dnf` instead of
      `brew`. The packages exist on Linux; the gate is the only blocker.
- [x] `lib.mjs` `cachedChromes()`: the cached-Chrome path is hardcoded to
      `chrome-mac-arm64/Google Chrome for Testing.app`. Linux is
      `chrome-linux64/chrome`, Windows `chrome-win64/chrome.exe`.
- [ ] Verify the ffmpeg fallback actually works on Linux (code paths are in; untested on real hardware). `lib.py` already falls
      back to `ffmpeg` on `PATH` when that build has the needed filters, so a
      distro ffmpeg with libass may need no change at all - worth confirming
      rather than assuming.
- [x] `narrate.py` prints an `afplay` hint. Cosmetic, but wrong everywhere else.
- [x] Windows is the harder case: `espeak-ng` (Kokoro's phonemiser) and
      `woff2_decompress` are not one-command installs there. Decide whether to
      support it properly or say plainly that it is unsupported.

## Smaller things

- [ ] `narrate.py --voices` still requires --plan/--workspace at the argparse
      level; the voice browser should run standalone.
- [ ] Cheap repo understanding. Currently the model reads its way through the
      tree, which dominates token cost. A documented procedure in `SKILL.md`
      was the chosen approach over a script; it still needs writing.
- [ ] Cache the repo brief and plan per commit so a re-render after a UI change
      skips understanding entirely.
- [ ] Quiet-by-default script output with `--verbose` to restore it. Every line
      of ffmpeg chatter is context the model pays for.
- [ ] README embed snippet and draft post text are described in `SKILL.md` but
      have no tooling behind them.
