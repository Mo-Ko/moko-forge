# cv-builder

A Claude Code plugin that turns one job posting into one tailored
application: CV and cover letter as ATS-readable PDFs, a short email to the
hiring manager, and a private prep report with gaps, a 60-second pitch and
likely tough questions.

It is built around two ideas:

- **Your career profile is the only source of facts.** You build
  `career_profile.json` once from your existing CV or LinkedIn export.
  Every application selects and rephrases from it, and a verification
  script rejects any employer, date, skill or number that is not in it.
- **Write for the hiring team, not just the keyword scanner.** Each posting
  is read for what the team wants and worries about; the CV is positioned to
  answer that, then checked for keyword coverage the honest way.

## Install

```
/plugin marketplace add Mo-Ko/moko-forge
/plugin install cv-builder@moko-forge
```

### Other agents (Codex, Cursor, others)

The skill itself is a standard `SKILL.md` folder plus plain Python scripts,
so it is not tied to Claude Code. Only the `/plugin` installer is. Copy the
skill folder instead:

```bash
git clone https://github.com/Mo-Ko/moko-forge
# Codex: user skills (also read by Cursor)
mkdir -p ~/.codex/skills && cp -R moko-forge/plugins/cv-builder/skills/cv-builder ~/.codex/skills/
# Cursor only
mkdir -p ~/.cursor/skills && cp -R moko-forge/plugins/cv-builder/skills/cv-builder ~/.cursor/skills/
# Claude Code without the plugin system
mkdir -p ~/.claude/skills && cp -R moko-forge/plugins/cv-builder/skills/cv-builder ~/.claude/skills/
```

Recent Codex versions also read `~/.agents/skills/`; Cursor also loads
skills from `~/.claude/skills/` and `~/.codex/skills/`, so one copy can
serve several agents. For any other agent, point it at `SKILL.md` (for
example from `AGENTS.md`). Every script is run as `python3 <skill>/scripts/x.py`
and switches into the toolchain venv itself, so no agent-specific setup is
needed. The skill was developed and evaluated with Claude; output quality
with other models has not been measured.

Then just ask: *"tailor my CV for this job"* with a link or the posting text.
The first run asks where to keep your files and which job market you apply
in, sets up a small Python toolchain (with your consent), and builds your
profile.

## What you get per job

```
~/job-hunt/applications/<Company>_<Role>/
  job.json                       posting analysis and positioning
  application.json               the CV and letter content
  <Name>_CV_<Company>.pdf/.html
  <Name>_CoverLetter_<Company>.pdf/.html
  email.md
  prep.md                        for you, not the employer (gaps, pitch, questions)
  verify.json                    the gate report
~/job-hunt/applications.csv      one row per application, duplicate check
```

## Checks before anything is handed over

Every decision with a right answer is made by a script, not the model:

| Script | Decides |
|---|---|
| `new_application.py` | duplicate posting (LinkedIn-aware), folder name, job.json skeleton |
| `verify.py --stage job` | the job analysis is complete and evidenced before anything is written |
| `verify.py --stage draft` | style and facts, before rendering |
| `finalize.py` | renders, runs every gate, writes measured results into prep.md, tracks only on pass |

The gates in `scripts/verify.py`:

| Gate | Catches |
|---|---|
| Style | em/en dashes, stock phrases ("I am writing to express", "proven track record", "cutting-edge"), placeholders, emoji, repeated bullet openers, overused verbs |
| Facts | employers, titles, dates, degrees, certificates, language levels, skills and numbers that are not in your profile |
| ATS | reads the PDF back as text: name and email extractable, section order intact, no broken glyphs, CV length, one-page letter, must-have keyword coverage |

PDFs are rendered by WeasyPrint as tagged PDFs from a single-column
template, the layout ATS parsers handle best.

## Templates

Four built-in designs, all single column so ATS parsers read them in order:
`classic` (default), `modern`, `minimal` (serif, no photo) and `compact`
(aims for one page). Preview any of them with the fictional example profile:

```
python3 skills/cv-builder/scripts/templates.py preview modern
```

You can also bring your own: create a template in `~/job-hunt/templates/`
by hand (`templates.py new mine --extends classic`), or give Claude a CV
whose look you like and it rebuilds that design as a template. Your
templates survive plugin updates. Every template must pass
`templates.py check`, which rejects multi-column layouts and tables and
reads the rendered PDF back as an ATS would. Switch the default with
`configure.py --template <name>`, or use a different one for a single job.

## Markets

- `default`: international English, no photo.
- `de`: Germany/Austria/Switzerland: German salutation and closing
  (DIN 5008, no comma after "Mit freundlichen Grüßen"), `Ort, DD.MM.YYYY`,
  `MM.YYYY - heute`, optional photo, work permit and availability lines.

## Requirements

- Claude Code
- Python 3.9+ and Pango (`brew install pango` on macOS; `libpango` on Linux)
- The plugin creates `~/.cv-builder/venv` with WeasyPrint, Jinja2 and pypdf.

## Privacy

Everything stays local. Your profile, photo and applications live in the
workspace folder you choose, never inside the plugin. Nothing is uploaded
except what Claude Code itself sends to the model, and the plugin never logs
into job boards or sends email for you.

## Development

```
~/.cv-builder/venv/bin/python -m pytest skills/cv-builder/tests
```

Eval prompts are in `skills/cv-builder/evals/evals.json` and use the
fictional profile in `assets/example_profile.json`. Keep any evals that use a
real profile outside the repository.
