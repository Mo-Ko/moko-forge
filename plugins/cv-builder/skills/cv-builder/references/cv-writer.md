# Writing the application

Inputs: `career_profile.json`, `job.json`, the market preset (markets.md),
and the style rules (writing-style.md, which you have read before starting).
Output: `<application_dir>/application.json` and `email.md`. The renderer
turns `application.json` into HTML and PDF; you never write HTML yourself.

## The one rule everything else serves

**The profile is the only source of facts.** No employer, title, date,
degree, certificate, language level, skill, tool or number may appear unless
it is in `career_profile.json`. You frame, select, order and rephrase. You do
not invent, round up, merge two achievements into a bigger one, or upgrade
"contributed to" into "led".

`verify.py` enforces the checkable part (employers, titles, dates,
education, certificates, languages, listed skills, every number). It cannot
check the rest, such as scope ("led" vs "helped") or causality ("which
cut costs" when the profile never said so), so hold yourself to it. If a
change would make the CV stronger but needs a fact the profile lacks, put it
in the prep report as a question for the user, not in the CV.

The number check only sees digits. Numbers written as words ("six years",
"two teams") are not checked, so they get the same scrutiny from you.

Numbers derived from the profile (years of experience computed from dates)
are allowed only if exactly computable. List them in `meta.allowed_numbers`
with the reasoning in your head, not in the file. Never estimate a metric.

## Strategy first: plan before writing

From `job.json`, take the `recommended_vector` and its runner-up.

1. **Primary narrative.** Every section serves the recommended vector's hook.
   Choose which roles, bullets and projects to show by asking "does this
   prove the hook, or answer one of the team's key anxieties?"
2. **Inoculation.** The primary vector has a named risk. Find one concrete
   item in the profile, usually from the runner-up vector's evidence, that
   answers that risk, and place it where it reads as natural support, not as
   a defensive aside. Example: hook is "pragmatic platform modernizer", risk
   is "not forward-looking"; inoculate with one bullet about an open-source
   tool the candidate built.
3. **Anxieties.** For each of the team's key anxieties, at least one bullet
   should be evidence against it. Not every bullet needs a job.
4. **Critical skills.** If a must-have keyword exists only in an older role
   that you would otherwise cut, keep that role (shortened). Losing a hard
   requirement to save space is the worst trade on the page.
5. **Transferable skills.** Where the profile has no direct match for a
   pillar, use the nearest honest equivalent (same pattern, scale or domain)
   and phrase it as what it is ("event-driven order processing" for an
   "event streaming" pillar), never as the thing it is not.

## CV content (`application.json` → `cv`)

- **headline:** `<Target-relevant title> | <specialization from the hook>`.
  The title must be one the candidate held or a plain description of their
  level ("Senior Backend Engineer"); never the job's title if they have
  not held it.
- **summary:** 2 to 4 sentences, first person implied (no "I"), no adjectives
  about character. Lead with the hook, back it with one concrete result,
  end with what they want to do next if it fits the job. 45 to 80 words.
- **skills:** 3 to 5 groups, 3 to 8 items each, most relevant first. Use the
  profile's term for each skill. The fact check accepts spelling variants
  ("Postgres" for "PostgreSQL") but not synonyms ("K8s" for "Kubernetes"),
  and the full name matches ATS searches for either. Leave
  out commodity tools (Git, Jira, VS Code, "Microsoft Office") unless the
  posting asks for them.
- **experience:** most relevant 3 to 5 roles, reverse chronological, exact
  `company`, `title`, `start`, `end` copied from the profile. 2 to 5 bullets
  for recent roles, 1 to 2 for older ones. Each bullet: what you did, how,
  and the result if the profile has one. 12 to 30 words. Vary the opening
  verbs. `technologies`: the stack actually used in that role, relevant
  first, at most 8.
- **projects:** 0 to 3, only if they support the hook or cover a gap.
- **education, certifications, languages:** copy from the profile. Show
  certifications only if they are relevant or the posting values them.
- **show_work_permit / show_availability:** true when the posting signals
  they matter (non-EU candidate in the EU, "start ASAP"), or always for the
  `de` market.
- **include_photo:** follows the market preset; the user can override.

Target length: 1 page for under ~5 years of experience, 2 pages otherwise.
`verify.py` errors at more than 3 pages and warns at 3.

## Cover letter (`application.json` → `letter`)

One A4 page, 220 to 330 words, 3 to 5 paragraphs, no bullet points.

1. **Opening:** name the role and one specific reason it fits, something
   from the posting's pain point. Not "I am writing to apply".
2. **Proof:** the strongest one or two achievements that answer the pain
   point, told with enough context to be a small story (situation, what
   they did, what changed).
3. **Fit or inoculation:** the second strength, or the honest bridge over the
   main gap ("I have not used Flink in production; I have run Kafka Streams
   at 2,000 events per minute and know the failure modes it shares").
4. **Close:** one sentence of genuine interest in something specific to the
   company, and an invitation to talk. No "thank you for your time and
   consideration".

Fields: `date` (ISO, today), `city` (optional, from config), `recipient_lines`
(company, team or named contact, address, each only as the posting gives
it: do not add a legal form like "GmbH" or a street the posting does not
state),
`subject`, `salutation` (named person when the posting names one), `paragraphs`,
`closing`. Salutation, closing and subject wording come from the market preset.

## Email (`email.md`)

A short message for sending the application directly to a person: subject
line, 60 to 120 words, two short paragraphs, no attachments list beyond
"CV and cover letter attached". Plain text, same rules as the letter. If no
contact address is known, still write it; the user may find one.

## Self-review before running verify

Read the CV as the hiring manager profiled in `job.json`, in 30 seconds:

- Can you tell what this person is, and why for this job, from the top third?
- Does each key anxiety have an answer somewhere?
- Would any sentence make you think "a model wrote this"? Rewrite it.
- Do the CV and the letter sound like the same person? A polished letter
  next to a dry CV is a known AI tell.

Then run `verify.py --stage draft` (SKILL.md step 3) and fix every error it reports.
