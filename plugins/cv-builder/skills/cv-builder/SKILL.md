---
name: cv-builder
description: Tailor a CV, cover letter and recruiter email to one specific job posting, using only facts from the user's own career profile, and render ATS-readable PDFs. Reads the hiring team behind the posting, picks a positioning angle, writes in a plain human voice, and verifies every employer, date, skill and number against the profile before handing over. Also builds the career profile from an existing CV or LinkedIn export, tracks applications in a CSV, and writes an interview prep and gap report. Use whenever someone wants to apply for a job: "tailor my CV for this job", "write a cover letter for this posting", "apply to this role", "here's a job link", "make my resume fit this JD", "Bewerbung schreiben", "Anschreiben für diese Stelle", or pastes a job description and asks what to send. Also use for "set up my career profile", "update my profile", "have I applied here before", or "prep me for this interview" when an application exists.
---

# CV builder

One job posting in, one tailored application out: CV and cover letter as PDF,
a short email, and a prep report, in
`<workspace>/applications/<Company>_<Role>/`.

Two ideas carry the whole skill:

**The profile is the only source of facts.** The user's
`career_profile.json` holds everything true about them. Applications select,
order and rephrase from it; they never add to it. This is what makes the
output safe to send without line-by-line checking, and `verify.py` enforces
it mechanically.

**Write for the people, not the keywords.** Before writing, read the posting
for what the hiring team fears and wants, choose a positioning angle, and
make the CV answer those fears with evidence. Keywords matter for the ATS
pass, and coverage is measured, but a CV that is only keyword-matched reads
as machine-made to the human who decides.

## Ground rules

- **Never invent.** No employer, title, date, skill, tool or number that is
  not in the profile. Missing facts become questions for the user, in the
  prep report or in conversation, never plausible guesses.
- **Personal data stays in the workspace.** Do not copy profile content,
  generated documents or the user's photo into the plugin directory, a
  repository, or anywhere outside the configured workspace.
- **Do not automate the user's accounts.** No logging into LinkedIn or job
  boards, no browser automation of their session. If a page needs login,
  ask for the text.
- **Nothing is done until `verify.py` passes.** It checks style, facts and
  the PDF as an ATS sees it. Warnings may stay if they are deliberate;
  errors may not.
- **The user sends, not you.** Never submit applications or send email on
  the user's behalf, even if a mail tool is connected. Draft only.

## Paths

`<skill>` is this skill's directory. `<py>` is the toolchain python,
`~/.cv-builder/venv/bin/python`; `setup_check.py` and `configure.py` run on
plain `python3`. Config lives at `~/.cv-builder/config.json`.

## Workflow

### 0. Config and toolchain

```bash
python3 <skill>/scripts/configure.py --show
python3 <skill>/scripts/setup_check.py
```

No config: run first-time setup, `references/setup.md`. Toolchain missing:
report and install with consent (also in setup.md).

### 1. Profile

If `<workspace>/profile/career_profile.json` is missing, build it now with
`references/profile.md`. Do not write an application from a CV the user
pasted in passing; turn it into the profile first, so the next application
gets the same facts.

### 2. Analyse the job

Read `references/job-analysis.md`, then:

```bash
python3 <skill>/scripts/tracker.py check "<url>"     # exit 3 = already applied
```

Create `<workspace>/applications/<Company>_<Role>/` (sanitize both parts;
`_2` suffix if it exists for a different posting) and write `job.json`.

Then **stop and show the user** a short brief: the team's main anxieties,
the recommended angle and the runner-up, the strongest matches, the gaps,
and your verdict (apply / apply with caveats / skip). This is the cheapest
point to correct a misread. Continue when they agree, or straight away if
they asked for a finished application in one go.

### 3. Write

Read `references/cv-writer.md`, `references/writing-style.md` and the
user's market section in `references/markets.md`. Write `application.json`
and `email.md` into the application folder. The example at
`<skill>/tests/fixtures/app_ok/application.json` shows the exact shape.

### 4. Render and verify

```bash
<py> <skill>/scripts/verify.py <app_dir> --skip-ats   # style + facts, fast
<py> <skill>/scripts/render.py <app_dir>               # HTML + tagged PDF
<py> <skill>/scripts/verify.py <app_dir>               # everything, incl. PDF read-back
```

Fix every error and re-run until `PASS`. Typical fixes: rewrite a sentence
with a dash; remove a number the profile does not contain (or ask the user
for it); cut bullets when the CV runs long or the letter spills onto page 2.
For must-have keywords reported missing: add them only where the profile
supports them; otherwise they belong in the prep report as gaps.

Look at the PDFs before handing over, not just the report: render page
images (macOS: `qlmanage -t -s 1400 -o <dir> <pdf>`) and check for awkward
breaks, a lonely heading at the bottom of page 1, or a cramped header.

### 5. Prep report

Write `<app_dir>/prep.md` for the user (not for the employer):

- **The angle:** the chosen hook in one line, and why.
- **Gaps and how to handle them:** each missing must-have, how a skeptical
  interviewer would read it, and an honest way to address it, using real
  profile evidence.
- **Questions for you:** facts that would strengthen this application but
  are not in the profile. Offer to add the answers to the profile.
- **Tell me about yourself:** a 60-second spoken pitch in the hook's terms.
- **Likely tough questions:** 3 to 5, aimed at the team's anxieties, each with
  the profile evidence to answer from.
- **Verify results:** keyword coverage and any remaining warnings.

### 6. Track and hand over

```bash
python3 <skill>/scripts/tracker.py add --company "<C>" --position "<P>" \
    --url "<url>" --folder "<app_dir>"
```

Tell the user where the files are, the one-line angle, keyword coverage,
and the top open question. Remind them to read the CV once before sending;
they know their history better than any profile.

Later, `tracker.py status <url> applied|interview|offer|rejected` keeps the
CSV current, and `tracker.py list` answers "where have I applied?".

## References

| File | Read when |
|---|---|
| `references/setup.md` | no config yet |
| `references/profile.md` | building or updating the profile; profile JSON shape |
| `references/job-analysis.md` | step 2, every time |
| `references/cv-writer.md` | step 3, every time |
| `references/writing-style.md` | step 3, every time |
| `references/markets.md` | step 3, the user's market section |
