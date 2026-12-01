# Writing style: sound like a person who did the work

Recruiters in 2025 and 2026 report the same tells in AI-written applications:
polished but generic prose, stock verbs and phrases, claims without evidence,
keyword lists copied from the posting, and a letter whose voice does not
match the CV. The fix is not "humanizer" tricks. It is specificity: concrete
nouns, real numbers from the profile, and the occasional plain sentence.

Each rule below has its reason. `verify.py` enforces the ones marked
**(checked)**; the rest are on you.

## Punctuation and characters

- **No em dashes or en dashes in prose (checked).** Heavy dash use has become
  a widely noticed signature of model-written text. Use a comma, a colon,
  a full stop, or "and". Hyphens in compound words ("event-driven") are fine.
- **No emoji, no decorative symbols (checked).** ATS parsers drop or garble
  them, and they read as unserious in most markets.
- **No placeholders (checked):** `[Company]`, `{{name}}`, TODO, XX.
- Straight quotes are fine; do not mix styles within a document.

## Banned phrases (checked)

`verify.py` holds the full list. The families, and why:

- **Openers and closers everyone uses:** "I am writing to express my
  interest", "I am excited to apply", "thank you for your time and
  consideration". Recruiters stop reading at these.
- **Self-praise without evidence:** "proven track record", "results-driven",
  "detail-oriented", "team player", "passionate about". Show it with a
  result instead.
- **Inflated adjectives:** "cutting-edge", "state-of-the-art", "game-changer",
  "seamlessly", "synergy". They signal filler.
- **Model fingerprints:** "delve", "tapestry", "testament to", "in today's
  fast-paced", "ever-evolving landscape", "navigate the complexities",
  "unwavering", "elevate", "empower".

## Words to ration (warned when used more than twice)

"spearheaded", "leveraged", "orchestrated", "utilized", "robust",
"innovative", "pivotal", "fostered", "streamlined", "comprehensive",
"furthermore", "moreover", "additionally". Each is fine once. Stacked, they
are the "corporate robot" voice recruiters describe. Prefer the plain verb:
led, used, built, ran, cut, moved, wrote, fixed, shipped.

## Sentence shape

- **Vary bullet openers (checked: more than 2 bullets with the same first
  word warns).** Not every bullet needs to start with a past-tense verb; a
  result can lead ("2,000 orders per minute at peak after...").
- **Mix sentence lengths.** Models default to uniform medium-length
  sentences in groups of three. Allow a short one. Avoid triplets
  ("fast, reliable, and scalable") more than once per document.
- **One idea per bullet.** Do not chain three JD keywords into one sentence;
  it reads as stuffing to both people and newer ATS ranking models.
- **Concrete over abstract.** "Moved pricing lookups to Redis" beats
  "optimized data access patterns".
- **Mirror the posting's terms, not its sentences.** Use their keyword for
  the same thing; never paste their phrasing back at them.

## Voice

- CV: no "I", implied first person, past tense for past roles, present for
  the current one.
- Letter: first person, direct, a little warmth. Write the way the
  candidate would talk to a senior colleague, not the way a brochure talks.
- No claims about personality ("I am a quick learner"). Give the evidence and
  let the reader conclude.
- No meta-commentary, no "As an AI", no mention of how the document was
  made, no sign-off lines like "Generated with". The user is the author.

## Truth beats polish

A slightly plain sentence that is true and specific outperforms an elegant
one that is vague. When in doubt, cut the adjective and add the number,
if the profile has one.
