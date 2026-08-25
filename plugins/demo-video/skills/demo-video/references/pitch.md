# Pitch mode

A demo shows how a thing works. A pitch makes one specific viewer want it
enough to act. Same pipeline, same plan file, same scripts — different
structure, different copy, different ending. Read this before writing a plan
whenever the stated goal is a sale, a client, a signup, or "make people reach
out", and say out loud that you are in pitch mode so the user can correct you.

The one-sentence version: **a pitch is organised around the viewer's problem
and ends in exactly one action; a demo is organised around the product and
ends in a credit.** Every rule below falls out of that sentence.

## Three answers before any beats

A demo needs to understand the repo. A pitch also needs to understand the
sale, and only the user knows it. Ask these in the same single round as the
step 3 questions, with your best guesses prefilled:

- **Who is the one viewer?** Not a demographic — a situation. "An agency
  owner drowning in manual reporting" plans a different video than "a CTO
  evaluating vendors". If the user says "everyone", pick the likeliest buyer
  and confirm; a pitch aimed at everyone lands on no one.
- **What does that viewer get?** The outcome in their terms, with a number
  attached where one honestly exists: hours saved, steps removed, revenue
  recovered, errors gone. The product's features are your evidence for this
  outcome, never the message itself.
- **What is the one action?** Book a call, email, start a trial, buy. One.
  A card offering "visit the site, or email me, or follow" splits intent
  three ways and collects none of it. This answer becomes the cta card and
  the closing line of narration, spoken and shown at the same moment.

If beats will show pricing, client names or real results, confirm the user
is comfortable publishing them. A blurred screenshot mid-pitch reads as
having something to hide; better to reshape the beat than to redact it.

## The pitch arc

Six to seven beats, 45–75 seconds total. Shorter than a demo, because a
pitch viewer is colder than a demo viewer: nobody scrolling a feed owes you
ninety seconds.

1. **Cold open on the payoff.** The first beat is the product doing its most
   impressive thing, already in motion — not a title card. A title card asks
   the viewer to invest before showing why; scrolling thumbs decide in the
   first three seconds, so spend them on proof. Narration opens on the
   viewer's problem, not the product's name.
2. **The problem, in the viewer's words.** One beat that names the pain the
   way the buyer would describe it to a colleague. Specific beats general:
   "every Monday, four hours of copy-pasting into a spreadsheet" lands where
   "managing data is hard" does not.
3. **The turn.** The product enters as the answer to that named problem.
   This is where the title-style card can appear if one appears at all —
   the name now attaches to a problem the viewer recognises.
4. **Proof it works.** Real interaction, real data, real output on screen.
   This is the demo skill doing what it already does well; give the beat
   room. A pitch without a working-product beat is an ad, and reads like one.
5. **Proof it's real.** The strongest honest evidence available: a metric,
   a before/after, a named client, a test suite passing, a deploy log. Never
   invent, round up, or imply usage that does not exist — one falsifiable
   claim poisons every true one, and this audience checks.
6. **The ask.** The cta card, with the action spoken in the same breath it
   appears on screen. Tell the viewer exactly what happens next: "book a
   fifteen-minute call and leave with a working setup" converts; "learn
   more" is where intent goes to die.

An optional beat between 5 and 6 kills the top objection — the hesitation
the user says they hear most ("we already have a tool for this", "is my
data safe"). One sentence, answered visually if possible. Skip it if the
user cannot name a real one; an invented objection plants doubt instead of
removing it.

## Writing narration that sells without smelling

Everything in SKILL.md step 4 still applies — write for the ear, 2 words per
second, no em dashes — and `verify.py` still gates the same tell words. That
gate is not a constraint to work around; it is the strategy. Hype vocabulary
is what every low-effort promo uses, so it marks the video as one. Persuasion
that survives the gate:

- **"You" outnumbers the product's name.** Count both when you finish a
  draft. A pitch narrated as "it can, it does, it also" is a features tour;
  "you paste the link, you get the report" puts the viewer inside the story.
- **Claims carry numbers or they get cut.** "Four hours to forty seconds" is
  a pitch; "much faster" is filler. Where no honest number exists, show the
  thing happening instead of characterising it — the screen making the claim
  beats the voice making it.
- **Agitate briefly, then resolve.** One beat of problem is tension; two is
  wallowing. The emotional shape is: recognition ("that's me"), relief
  ("oh, that's fixable"), desire ("I want that"), action.
- **Say the ask plainly.** The last line is the action and the reason to take
  it now, in one breath: "Book a call this week and your first report is
  free." Softening the ask ("feel free to maybe check it out") reads as the
  author not believing the pitch either.
- **Cut the throat-clearing.** No "in this video", no "let me show you", no
  "as you can see". The first word should already be about the viewer's
  problem.

## Pacing and motion

A pitch should feel like it is going somewhere. Three plan knobs do this,
and they are ordinary config — no new machinery:

```jsonc
"config": {
  "crossfade": 0.2,        // snappier cuts than a demo's unhurried default
  "motion": "drift",       // filmed beats without an ROI zoom get a slow push
  "transition": "fade"     // optional: hard, invisible cuts read most confident
}
```

`motion: "drift"` is the pitch-mode default you should write into the plan:
it gives every filmed beat that has no ROI zoom a slow Ken Burns push
(direction seeded per beat, so a re-render repeats the same edit), which
keeps the frame alive the way the cards already keep themselves alive. A
beat can opt out with `"motion": false` — do that for dense terminal output,
where any movement fights the reading.

Keep beats between five and nine seconds. Past nine, a cold viewer's thumb
moves; under five, the caption cannot be read. Give the proof beat the top
of that range and the problem beat the bottom.

Where the pitch will live decides the frame: a feed pitch (LinkedIn,
Reels, TikTok) is better planned at `viewport` 1080x1920 from the start
than cropped after, exactly as the README's shorts guidance says — and
karaoke captions matter more here, since feeds autoplay muted.

## The cta card

A third card kind next to `title` and `closing`:

```jsonc
"cards": {
  "cta": {
    "headline": "Your Monday mornings back.",
    "sub": "Set up in one call. First report free.",
    "action": "Book a 15-minute call",
    "contact": "ada.dev/call"
  }
}
```

`action` renders as an accent-filled button — the one element styled as
"press this" — with `contact` beside it, so acting costs no search. The
card pulses the button twice and settles. Use it as the final beat
(`"card": "cta"`), give it `minDuration` enough to read twice (about six
seconds), and keep `closing` for demo plans; a plan should end in one or
the other, not both.

The repo URL appears on the cta card only if the plan sets `repo.shortUrl`.
For a commercial pitch, usually leave it unset: the card should hold exactly
one destination, and it is the one in `contact`.

## What a pitch is not

- **Not a feature list.** Three features maximum, each shown as the outcome
  it buys. The rest belongs on the site the cta points at.
- **Not a hype reel.** No claims the screen does not back, no borrowed
  urgency ("limited spots" that are not limited), no superlatives. The
  compelling thing is a real product visibly working on a real problem.
- **Not a demo with a buy button.** If the plan reads as a walkthrough until
  the last card, restructure: the problem opens, the product answers.
- **Not exempt from the checkpoint.** The storyboard approval in step 6
  still gates recording, and matters more here — the user is about to put
  this in front of buyers, and the copy carries claims only they can vouch
  for. Show the narration next to each frame and ask them to check every
  claim, not just the pictures.
