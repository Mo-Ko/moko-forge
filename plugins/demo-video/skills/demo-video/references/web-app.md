# Capturing a web app

The default strategy. The app runs, a headless browser drives it, and each beat
becomes a clip.

## Getting the app running

Work out the start commands rather than asking the user to explain their own
project. In rough order of reliability:

1. `package.json` scripts — `dev`, `start`, `serve`
2. `docker-compose.yml` — often the whole stack in one command
3. `Procfile`, `Makefile`, `justfile`, `Taskfile.yml`
4. The README's quickstart, which is frequently out of date; treat it as a hint
5. Existing tooling in the repo — a `scripts/` directory, an e2e config with a
   `webServer` block naming the exact command and port

Then propose the commands and ports to the user, start them once confirmed, wait
for the health check, and stop anything you started when the run finishes. Do
not kill a server you did not start; a developer very often has one running
already and killing it mid-session is rude and confusing.

Health-check both the UI origin and any API the UI depends on. A frontend that
loads while its backend is down produces a video full of error states, and it is
better to fail before recording than to discover that afterwards.

## Making the app legible on video

A UI designed for a 27-inch monitor is often unreadable at 1080p, and zooming in
post only magnifies soft pixels — browser screencast delivers frames at the CSS
viewport size regardless of `deviceScaleFactor`, so there is no higher-resolution
master to crop into.

Fix it at capture time instead, using the same levers a user has:

- **Stored UI preferences.** Many apps persist panel widths, sidebar state, or a
  density setting to `localStorage`. Setting those in `config.localStorage`
  before boot is a viewer preference, not a code change, and it is by far the
  most effective single fix — a panel that goes from 420px to 720px makes its
  contents 1.7x larger *natively*, with no upscaling at all.
- **Viewport size.** A smaller CSS viewport makes everything relatively larger,
  at the cost of showing less. Worth it when the demo is about one panel.
- **The app's own zoom or density controls**, if it has them.

Only after that should you reach for `roi` zoom, and keep it modest.

## Selectors

Prefer, in order:

1. A stable attribute the app already has — `data-testid`, `role`, `aria-label`.
   Never add one; that is a code change.
2. A scoped text match: `text` plus `within` plus `closest`.
3. A structural CSS selector, accepting it is the most fragile option.

The failure that costs the most is a text match resolving to the wrong element.
A word like "Settings", "Blog" or "New" routinely appears in a nav, a sidebar and
a heading before it appears on the button you want, and the recorder takes the
first match in DOM order. The result records cleanly and shows the wrong thing.

Always run `probe.mjs` and fix everything it grades `ambiguous`.

## Slow operations

Anything that takes more than a couple of seconds and shows no progress is dead
air, and dead air is the clearest amateur signal in a screencast.

Use `waitForBusy` with the app's own loading indicator. It records the real wait
and hands the span to the encoder, which scales only the frame durations inside
it — the spinner still animates, just faster. A thirty-second call becomes about
two seconds of visible activity rather than half a minute of a frozen screen.

If there is no indicator at all, `waitForText` on something that only appears
when the operation finishes, and cover the gap with narration that explains what
is happening so the pause reads as deliberate.

## State and fixtures

Beats must not depend on each other, and re-running a beat must produce the same
frames. Two habits get you there:

- **Reset before, not after.** Put an `http` action at the top of any beat that
  mutates state. A beat that cleans up afterwards leaves the wrong state behind
  when it fails halfway.
- **Look for existing seeded state.** Many projects ship a demo database, a
  seeded account, or fixtures for their own tests. Using those makes most beats
  free and avoids the waiting entirely. Check for seed scripts, `fixtures/`,
  factory helpers, or a docker-compose service that populates data.

Watch for **placeholder data**. Plenty of apps display schema-derived examples
that read as word salad. It is fine in the app and disastrous in a demo, because
it is the one thing a viewer reads closely. The storyboard is where you catch it;
either frame it out or seed real values.

## Palette and fonts

Run `theme.mjs` against the running app before rendering cards. Sampling what
the browser actually painted beats reading config: it handles Tailwind, CSS-in-JS
and design tokens uniformly, and it picks up dark mode without being told.

It also finds font files anywhere in the repo, including built assets with
hashed names under `dist/` — which a hand-written `node_modules` path would miss
entirely.

Check its accent guess. It samples buttons and links for the primary
interactive colour, so a UI whose buttons are grey gives it nothing to find; it
reports that rather than inventing one.

Cards look markedly better set in the project's own typefaces. Look in
`node_modules/@fontsource*`, a `public/fonts` or `assets/fonts` directory, or the
`@font-face` rules in the stylesheets, and list what you find under
`config.fonts.faces`.

Chromium reads `.woff2` directly, so cards need no conversion. **libass cannot**,
so captions need a decoded `.ttf`:

```bash
cp <project>/path/to/font.woff2 <workspace>/fonts/Name.woff2
woff2_decompress <workspace>/fonts/Name.woff2 && rm <workspace>/fonts/Name.woff2
```

`build.py` passes `<workspace>/fonts` to libass automatically when it exists.
Without it captions silently fall back to a system sans — not broken, just
subtly not the product.

## Console errors

`record.mjs` reports page errors per beat. A missing favicon is noise. Anything
else is worth reading: a failed request during a beat usually means the thing
you meant to film did not actually happen.
