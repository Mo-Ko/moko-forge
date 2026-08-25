# The plan file

One JSON file, `demo.json`, in the workspace. Every stage reads it. Editing it
and re-running is the whole reproducibility story, so prefer expressing an
intention here over hard-coding it in a script.

## Contents

- [Top level](#top-level)
- [config](#config)
- [cards](#cards)
- [beats](#beats)
- [Action verbs](#action-verbs)
- [Worked example](#worked-example)

## Top level

```jsonc
{
  "repo": {
    "name": "MockGen",                       // shown on the cards
    "root": "/Users/me/code/mockgen",        // absolute; scripts resolve deps from here
    "shortUrl": "github.com/me/mockgen",     // closing card only
    "commit": "c532048",                     // stamped so staleness is detectable
    "branch": "master"
  },
  "identity": { "name": "Ada Lovelace", "site": "ada.dev" },
  "strategy": "web",                         // web | terminal | code
  "config": { },
  "cards":  { },
  "beats":  [ ]
}
```

`repo.commit` matters more than it looks. The plan encodes selectors and layout
assumptions about one state of the code. Stamping the commit means a later run
can notice HEAD has moved and warn that the plan may be stale, instead of
silently filming a UI that no longer matches.

## config

```jsonc
{
  "viewport": { "width": 1920, "height": 1080 },
  "deviceScaleFactor": 2,      // renders at 2x and downsamples: supersampled text
  "fps": 30,
  "appUrl": "http://localhost:5173",
  "healthChecks": ["http://127.0.0.1:8000/health"],
  "crossfade": 0.25,
  "motion": "drift",           // "off" (default) | "drift": filmed beats with no
                               // ROI zoom get a slow seeded Ken Burns push, so no
                               // shot sits static. Pitch plans should set this.
  "accent": "#16324F",         // cursor and click-ripple colour
  "voice": "bm_george",        // bm_* British, am_* American; or de_DE-* for Piper
  "language": "en",            // "en" (Kokoro) or "de" (Piper); default "en"
  "narrationSource": "tts",    // "tts" (synthesized) or "recorded" (user's own); default "tts"
  "langCode": "b",

  // Viewer preferences applied before the app boots. This is how to make a
  // cramped panel readable without touching application code — set the same
  // key the app itself persists.
  "localStorage": { "app_sidebar_w": 200, "app_rail_w": 720 },

  // Fonts found in the project, used for the cards. Chromium reads woff2
  // directly. Captions go through libass, which cannot, so build.py looks for
  // decoded .ttf files in <workspace>/fonts/ instead.
  "fonts": {
    "display": "Fraunces Variable",
    "sans": "Inter Variable",
    "mono": "JetBrains Mono Variable",
    "faces": [
      { "family": "Inter Variable", "file": "/abs/path/inter-latin-normal.woff2" }
    ]
  },

  "captionStyle": { "font": "Inter", "size": 46 },

  // terminal / code strategies only
  "surface": { "title": "zsh", "prompt": "$", "fontSize": 25 }
}
```

## cards

```jsonc
{
  "theme": { "ground": "#FAF9F6", "ink": "#1A1917", "accent": "#16324F" },
  "pack": "editorial",
  "title":   { "headline": "Describe an API.", "quiet": "Get a live mock.",
               "sub": "Every frontend starts the same way: waiting on an API that doesn't exist yet." },
  "closing": { "headline": "Chat to a live,", "quiet": "stateful API mock.",
               "chips": ["FastAPI", "Vue 3", "OpenAPI 3.0"] },
  "cta":     { "headline": "Your Monday mornings back.",
               "sub": "Set up in one call. First report free.",
               "action": "Book a 15-minute call", "contact": "ada.dev/call" }
}
```

`quiet` is the second line, set in a lighter ink — it gives a two-line headline
some typographic movement without needing a second element.

`pack` picks the card's visual style: `editorial` (the default look above),
`phosphor` (near-black CRT terminal, monospace, typing reveal), `blueprint`
(hairline grid, self-drawing frame) or `swiss` (flat saturated blocks,
enormous clip-path type). Omit it and `cards.mjs` derives one deterministically
from `repo.name` and writes its choice back into this file, the same way
`theme.mjs --write` does — so re-running the same plan repeats the same pack,
and you can always override the written value by hand.

`cta` is the pitch-mode end card (see `references/pitch.md`): `action` renders
as an accent-filled button and `contact` as the destination beside it — one
action, one place to take it. A plan ends on `closing` **or** `cta`, not both,
and the beat that shows it says `"card": "cta"` like any other card beat.

Keep the closing card to four groups or fewer (name, headline, chips, credit).
Identity is rendered as **one line**, not stacked elements: a card is scanned as
a few spatial chunks, and one row costs about a second and a half of screen time
where three stacked ones cost three. The repo URL appears only on the closing
card; on the title card you have not earned the click yet.

## beats

```jsonc
{
  "id": "05-payoff",              // sort order comes from the array, not the name
  "title": "POST then GET it back",
  "narration": "POST a new post, then GET it back by id. Your entity returns.",
  "roi": ".response pre",         // CSS selector to zoom toward; null for full frame
  "roiAll": false,                // union every match rather than taking the first
  "roiPad": 32,
  "zoomMax": 2.4,                 // override the global cap for this beat
  "motion": false,                // opt this beat out of config.motion's drift
                                  // (or true / "drift" to opt one beat in)
  "minDuration": 6.2,             // hold at least this long (cards with a lot to read)
  "optional": true,               // excluded unless --include-optional
  "card": "closing",              // renders a card instead of filming the app
  "narrationSource": "recorded",  // per-beat override of config.narrationSource
  "voice": "de_DE-thorsten-high", // Piper model or Kokoro prefix; overrides config
  "actions": [ ]
}
```

A beat with `card` and no `actions` is generated from the card image and never
recorded. A beat with `actions` is filmed.

**Fit the actions to the narration.** `narrate.py` prints each beat's real
duration; make the visuals last about as long. When visuals finish early the
assembler slows the clip slightly, and past ~1.6x it holds the final frame
instead — which reads as the video having stalled.

## Action verbs

Leading `goto` / `http` / `localStorage` actions run **before** recording starts,
so setup never lands in frame.

| Verb | Fields | Notes |
|---|---|---|
| `goto` | `url`, `settle` | defaults to `config.appUrl` |
| `waitFor` | `selector`, `timeout` | |
| `waitForText` | `text`, `timeout` | when no stable selector exists |
| `waitForBusy` | `selector`, `compressTo`, `timeout` | wait for a spinner to appear then vanish, and compress that span in the edit |
| `hold` | `ms`, `drift` | drifts the cursor slightly unless `drift:false` |
| `click` / `clickText` | `selector` \| `text` + `within` + `closest`, `after` | |
| `moveTo` | same as click | cursor only |
| `hoverEach` | `selector`, `limit`, `dwell`, `glide` | motion without scrolling |
| `type` | `selector`, `text`, `delay` | `text` is the payload, not a locator |
| `setValue` | `selector`, `value` | replaces contents and asserts the result |
| `select` | `selector`, `value` | `<select>` elements |
| `press` | `key` | e.g. `Enter` |
| `scroll` | `selector`, `distance`, `duration` | eased; wheel events look stuttery |
| `http` | `url`, `method`, `body`, `expectStatus` | reset fixtures the UI cannot |
| `localStorage` | `entries` | viewer preferences |
| `assertText` | `text` | fail rather than film the wrong state |

**On text selectors.** `text` alone matches the first node in DOM order
containing that string — which is very often a nav item or sidebar entry, not
the button you meant. Scope it:

```jsonc
{ "do": "clickText", "text": "Blog", "within": ".starters", "closest": "button" }
```

`probe.mjs` reports any locator that matches more than once. Fix those before
recording; an ambiguous match does not crash, it just films the wrong thing.

## Worked example

```jsonc
{
  "repo": { "name": "MockGen", "root": "/Users/me/code/mockgen",
            "shortUrl": "github.com/me/mockgen", "commit": "c532048" },
  "identity": { "name": "Ada Lovelace", "site": "ada.dev" },
  "strategy": "web",
  "config": {
    "viewport": { "width": 1920, "height": 1080 }, "deviceScaleFactor": 2, "fps": 30,
    "appUrl": "http://localhost:5173",
    "healthChecks": ["http://127.0.0.1:8000/health"],
    "voice": "bm_george", "langCode": "b", "crossfade": 0.25,
    "localStorage": { "mockgen_rail_w": 720 }
  },
  "cards": {
    "title":   { "headline": "Describe an API.", "quiet": "Get a live mock.",
                 "sub": "Every frontend starts the same way: waiting on an API that doesn't exist yet." },
    "closing": { "headline": "Chat to a live,", "quiet": "stateful API mock.",
                 "chips": ["FastAPI", "Vue 3", "SQLite-backed state"] }
  },
  "beats": [
    {
      "id": "01-problem", "card": "title",
      "narration": "Every frontend starts the same way. Waiting on an API that doesn't exist yet.",
      "roi": null, "actions": []
    },
    {
      "id": "02-describe",
      "narration": "Describe what you need in plain English, and it asks what it doesn't know.",
      "roi": ".conversation", "roiPad": 40,
      "actions": [
        { "do": "goto" },
        { "do": "waitFor", "selector": ".starters" },
        { "do": "hold", "ms": 700 },
        { "do": "clickText", "text": "Blog", "within": ".starters", "closest": "button" },
        { "do": "waitForBusy", "selector": ".typing", "compressTo": 2.2, "timeout": 60000 },
        { "do": "hold", "ms": 2400 }
      ]
    },
    {
      "id": "03-payoff",
      "narration": "POST a new post, then GET it back by id. Your entity returns. This is state, not a fixture.",
      "roi": null,
      "actions": [
        { "do": "http", "url": "http://127.0.0.1:8000/mocks/demo/reset", "method": "POST" },
        { "do": "goto" },
        { "do": "clickText", "text": "Playground", "closest": "button" },
        { "do": "select", "selector": ".method", "value": "POST" },
        { "do": "setValue", "selector": ".url", "value": "http://127.0.0.1:8000/mocks/demo/posts" },
        { "do": "click", "selector": ".send" },
        { "do": "waitFor", "selector": ".response pre" },
        { "do": "hold", "ms": 1700 }
      ]
    },
    {
      "id": "04-closing", "card": "closing", "minDuration": 6.2,
      "narration": "MockGen. FastAPI, Vue, and a stateful mock engine.",
      "roi": null, "actions": []
    }
  ]
}
```
