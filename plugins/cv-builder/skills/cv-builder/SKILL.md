---
name: cv-builder
description: Tailor a CV, cover letter and recruiter email to one specific job posting, using only facts from the user's own career profile, and render ATS-readable PDFs. Reads the hiring team behind the posting, picks a positioning angle, writes in a plain human voice, and verifies every employer, date, skill and number against the profile before handing over. Also builds the career profile from an existing CV or LinkedIn export, tracks applications in a CSV, and writes an interview prep and gap report. Use whenever someone wants to apply for a job: "tailor my CV for this job", "write a cover letter for this posting", "apply to this role", "here's a job link", "make my resume fit this JD", "Bewerbung schreiben", "Anschreiben für diese Stelle", or pastes a job description and asks what to send. Also use for "set up my career profile", "update my profile", "have I applied here before", "prep me for this interview" when an application exists, or "change my CV template" / "make it look like my old CV".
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
- **Templates change the look, never the content, and stay single column.**
  A template is usable only after `templates.py check` passes.
- **The user sends, not you.** Never submit applications or send email on
  the user's behalf, even if a mail tool is connected. Draft only.

## Paths

`<skill>` is the directory containing this SKILL.md (in any agent: Claude
Code, Codex, Cursor or another). Every script runs as
`python3 <skill>/scripts/<name>.py`; scripts that need the PDF toolchain
switch themselves into `~/.cv-builder/venv`. Config lives at
`~/.cv-builder/config.json`.

## Who decides what

Scripts make every decision that has a right answer: duplicate detection,
folder names, which fields are complete, date formats, page counts, keyword
coverage, whether a fact is in the profile, whether to track. You make the
judgement calls: reading the posting and the team, choosing the angle,
writing, and fixing what the gates report. Never redo a script's decision
by hand, and never skip a gate because the output looks fine.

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

### 2. Start the application and analyse the job

Fetch the posting (see `references/job-analysis.md` for login-walled
sites), save the text to a temporary file, then:

```bash
python3 <skill>/scripts/new_application.py --company "<C>" --position "<P>" \
    --url "<url>" --posting-file <saved posting>
```

Exit 3 means the user already has this posting in `applications.csv`: tell
them when and with what status, and continue only if they ask (`--force`).
Otherwise it prints `app_dir`, with `posting.*` and a `job.json` skeleton
inside. Fill `job.json` following `references/job-analysis.md`, then:

```bash
python3 <skill>/scripts/verify.py <app_dir> --stage job
```

Fix until `PASS`, then **stop and show the user** a short brief: the team's
main anxieties, the recommended angle and the runner-up, the strongest
matches, the gaps, and the verdict. On `skip`, stop there and explain why.
This is the cheapest point to correct a misread. Continue when they agree,
or straight away if they asked for a finished application in one go.

### 3. Write

Read `references/cv-writer.md`, `references/writing-style.md` and the
user's market section in `references/markets.md`. Write `application.json`
and `email.md` into `app_dir`. `<skill>/tests/fixtures/app_ok/` has a
complete example of every file. Then the fast check:

```bash
python3 <skill>/scripts/verify.py <app_dir> --stage draft    # job + style + facts
```

Fix every error. Typical fixes: rewrite a sentence with a dash; remove a
number the profile does not contain (or ask the user for it); replace a
skill the profile does not list.

### 4. Prep report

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

Do not write verify numbers into it; finalize adds them.

### 5. Finalize

```bash
python3 <skill>/scripts/finalize.py <app_dir>
```

Renders the PDFs, runs every gate including the PDF read-back, saves
`verify.json`, writes the measured results into `prep.md`, and adds the
`applications.csv` row. It refuses (exit 1, nothing tracked) while any
error remains: fix and re-run. Must-have keywords reported missing are added
only where the profile supports them; otherwise they stay as gaps in
`prep.md`. If the CV runs long or the letter spills onto page 2, cut bullets.

Look at the PDFs before handing over, not just the report: render page
images (macOS: `qlmanage -t -s 1400 -o <dir> <pdf>`; elsewhere any PDF
viewer) and check for awkward breaks, a lonely heading at the bottom of a
page, or a cramped header.

### 6. Hand over

Tell the user where the files are, the one-line angle, keyword coverage,
and the top open question. Remind them to read the CV once before sending;
they know their history better than any profile.

Later, `tracker.py status <url> applied|interview|offer|rejected` keeps the
CSV current, and `tracker.py list` answers "where have I applied?".

### Templates, any time

"Show me other designs", "use the modern one for this", "make it look like
my old CV": follow `references/templates.md`. A different template for one
job is `meta.template` in its `application.json` plus a re-run of
`finalize.py`; no content changes.

## References

| File | Read when |
|---|---|
| `references/setup.md` | no config yet |
| `references/profile.md` | building or updating the profile; profile JSON shape |
| `references/job-analysis.md` | step 2, every time |
| `references/cv-writer.md` | step 3, every time |
| `references/writing-style.md` | step 3, every time |
| `references/markets.md` | step 3, the user's market section |
| `references/templates.md` | choosing, previewing or building a CV template |
