# Job analysis: reading the posting and the people behind it

Output: `<application_dir>/job.json`. Everything downstream (positioning,
keyword coverage, the prep report) reads from it, so get this right before
writing a word of the CV.

## Getting the posting

1. The duplicate check is done by `new_application.py` (SKILL.md step 2),
   not by you. On exit 3, tell the user when they applied and stop unless
   they say go on.
2. Fetch the URL. Company career pages, Greenhouse, Lever, Personio,
   SmartRecruiters, Workday and StepStone usually fetch fine.
3. LinkedIn, Indeed and anything behind a login or consent wall usually do
   not. Do not try to work around this and do not automate the user's
   browser session. Ask them to paste the posting text, or to save the page
   as PDF or HTML and give you the path.
4. Keep the full original text in `job.json` under `description`. Strip only
   cookie banners, navigation and tracking junk. Requirements buried in a
   "Benefits" or "About us" block still matter.

## What to extract

Separate what the posting **says** from what you **infer**, and quote the
posting as evidence for every inference. An inference without a quote is a
guess, and guesses compound: a wrong read of the team's anxiety produces a CV
that answers a question nobody asked.

- **Facts:** company, position, location, remote/hybrid, seniority, language
  requirements, salary if stated, apply URL, contact person if named.
- **must_have_keywords:** the 5 to 12 hard requirements, in the posting's own
  wording ("PostgreSQL", not "relational databases"). ATS matching is
  literal. `verify.py` measures CV coverage of exactly this list.
- **nice_to_have_keywords:** preferred skills.
- **hidden_requirements:** skills the role clearly needs but the posting does
  not say, inferred from scope (a "first backend hire" needs to own on-call
  whether or not it says so). Each with the clue that led you there.
- **competency_pillars:** the 3 to 5 clusters the job is really about.
- **primary_pain_point:** the one problem this hire is meant to solve. Postings
  usually say it twice: once in the intro and once in the first
  responsibility.

## Reading the hiring team

This is what made the original pipeline work, and the part generic CV tools
skip. Profile the people who will read the application:

- **primary_motivator:** growth, stability, quality, speed, cost, compliance.
  With a quote.
- **key_anxieties:** 2 or 3 fears behind the posting (a legacy system nobody
  understands, a team that keeps losing seniors, a regulator, a deadline).
  With quotes. The CV's job is to quietly answer these.
- **communication_style:** data-driven, process-minded, product/user-minded,
  relationship-minded. Read it from tone and structure: a posting full of
  metrics wants numbers; one full of "we" and values wants collaboration
  stories.

## Narrative vectors

Draft **two or three** different ways to position this candidate for this
job. Typical families (pick what fits; do not force all of them):

| Vector | Pitch | Fits when |
|---|---|---|
| Technical depth | the person who makes the hard system work | architecture and scale dominate the posting |
| Business impact | the engineer whose work moves revenue/users | product language, metrics, growth stage |
| Operational reliability | stable, safe, measurable | regulated, legacy, incident-heavy contexts |
| Builder / first hire | ownership end to end | startup, small team, "wear many hats" |
| Multiplier | mentoring, hiring, raising the bar | lead/staff roles, team growth signals |

For each vector give a one-line **hook**, which profile evidence carries it,
and its **risk** (what a skeptical reader might conclude: "too
hands-off", "only knows startups"). Then choose a **recommended_vector** and say
why, citing the team profile. The secondary vector is not discarded: the
writer borrows from it to cover the primary's risk (see cv-writer.md,
"inoculation").

Run the vectors against the **actual profile**, not an idealized candidate.
A vector the profile cannot back with at least two concrete achievements is
not viable, however well it matches the posting.

## Market and format signals

- Language of the posting, and whether German is required or nice to have.
- Work authorization signals (EU only, sponsorship offered).
- ATS platform if visible from the URL or page (Greenhouse, Workday,
  Personio, SmartRecruiters). Only useful as a hint: Workday and older Taleo
  installs parse PDFs worst, so keep the layout plain.

## job.json shape

`new_application.py` writes this skeleton; you fill it. `verify.py --stage job`
checks it is complete: quoted evidence for every team inference, at least two
vectors with risks and profile evidence (unless the verdict is skip), and a
verdict starting with `apply`, `apply with caveats` or `skip`.

```json
{
  "company": "", "position": "", "location": "", "remote": "",
  "seniority": "", "language_requirements": [], "salary": null,
  "job_url": "", "apply_url": "", "contact_person": null, "ats_platform": null,
  "description": "<full posting text>",
  "must_have_keywords": [], "nice_to_have_keywords": [],
  "hidden_requirements": [{"skill": "", "clue": ""}],
  "competency_pillars": [], "primary_pain_point": "",
  "team_profile": {
    "primary_motivator": {"value": "", "evidence": ""},
    "key_anxieties": [{"value": "", "evidence": ""}],
    "communication_style": {"value": "", "evidence": ""}
  },
  "narrative_vectors": [{"name": "", "hook": "", "profile_evidence": [], "risk": ""}],
  "recommended_vector": "", "recommendation_rationale": "",
  "fit": {"strong": [], "gaps": [], "verdict": ""}
}
```

`fit.verdict` is your honest read: apply, apply with caveats, or skip. If
the gaps are disqualifying (a hard requirement the profile cannot meet,
e.g. a required license or native German), say so before writing anything.
The user's time is better spent on the next posting.

## What was dropped from the original prompt, and why

- `keywordDensity` targets and `allowSyntheticPlacement`: density targets
  produce keyword-stuffed CVs that recruiters flag as AI-written, and
  "synthetic placement" means adding keywords the profile cannot back.
  Coverage is now measured honestly by `verify.py`, and missing keywords
  become prep-report items instead of invented claims.
- Database bookkeeping fields (`posterId`, `companyLogo`, `descriptionHTML`).
- Model-specific instructions. They described the model, not the task.
