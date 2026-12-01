# cv-builder

**One job posting in, one tailored application out, built only from facts
you can prove.** CV and cover letter as ATS-readable PDFs, a short email to
the hiring manager, and a private prep report with your gaps, a 60-second
pitch and the questions you are likely to get.

<!-- demo:start -->
![From a career of 11 roles, 14 projects and 46 skills, cv-builder picks what this job needs: 4 roles, 3 projects, 23 skills, and writes the summary for this team](media/picks-from-career.png)

*Give it your whole career once. For each job it picks the proof that job needs, and every line comes from your own history.*

![The same career produces two different CVs for a backend role and a lead role](media/two-jobs-two-cvs.png)
<!-- demo:end -->

Most AI CV tools write confident text that invents what you cannot prove,
and it sounds like everyone else's. cv-builder is built the other way round:

- **It never invents.** You build `career_profile.json` once from your
  existing CV or LinkedIn export. Every application selects and rephrases
  from it, and a script rejects any employer, date, skill or number that is
  not in it, before anything is rendered.
- **It writes for the people, not just the keyword scanner.** Each posting
  is read for what the hiring team wants and worries about, with quotes from
  the posting as evidence. The CV is positioned to answer that, then keyword
  coverage is measured honestly.
- **It sounds like you, not a model.** Stock phrases ("I am writing to
  express", "proven track record"), dashes and other AI tells are rejected.

![A typical AI draft checked against your real history: invented numbers, skills you never had and stock phrases are struck out](media/ai-draft-checked.png)
- **It tells you when not to apply.** If a hard requirement is missing, you
  get a skip verdict instead of four pages of spin.
- **Scripts make every decision that has a right answer.** Duplicate check,
  folder names, date formats, page limits, ATS read-back, tracking. The model
  only does the judgement work.
- **Local and private.** Your profile and applications stay in a folder you
  choose. Nothing logs into job boards or sends email for you.

## Requirements

- **Claude Code** (or Codex or Cursor, see [Other agents](#other-agents-codex-cursor-others))
- **Python 3.9 or newer**: check with `python3 --version`
- **Pango**, the text engine WeasyPrint uses to make PDFs:
  - macOS: `brew install pango`
  - Debian/Ubuntu: `sudo apt-get install -y libpango-1.0-0 libpangoft2-1.0-0`
  - Fedora: `sudo dnf install -y pango`
  - Windows: follow WeasyPrint's [Windows instructions](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#windows)

The first run creates a private Python environment at `~/.cv-builder/venv`
with WeasyPrint, Jinja2 and pypdf, after asking you.

## Install

```
/plugin marketplace add Mo-Ko/moko-forge
/plugin install cv-builder@moko-forge
```

Update later with `/plugin marketplace update moko-forge`.

## Quick start: your first 5 minutes

1. **Ask for an application.** In Claude Code, paste a job link or the
   posting text and say *"tailor my CV for this job"*.
2. **Answer the setup questions** (once): where to keep your files
   (default `~/job-hunt`), which market you apply in (international English
   or Germany/DACH), and which CV template you want. Ask to see the template
   previews if you are unsure.
3. **Give it your career history** (once): your current CV as PDF or DOCX, a
   LinkedIn "Save to PDF" export, or notes. Claude turns it into
   `~/job-hunt/profile/career_profile.json` and asks about anything missing,
   such as a metric or a language level. It never fills gaps with guesses.
4. **Read the brief.** Before writing, you get the hiring team's main worries
   (quoted from the posting), the angle it recommends and the runner-up,
   your strongest matches, your gaps, and a verdict: apply, apply with
   caveats, or skip. Correct it here if it misread something.
5. **Get the application.** Claude writes the CV, letter and email, then the
   checks run. Nothing is handed over until they pass. You get the folder
   path, the angle in one line, your keyword coverage and the top open
   question.

Read the CV once before you send it. You know your history better than any
profile.

### Things you can say

| Say | What happens |
|---|---|
| "tailor my CV for this job" + link or text | a new application |
| "have I applied here before?" | duplicate check against your tracker |
| "show me the templates" | previews of every template with example data |
| "use the modern template for this one" | re-renders one application, same content |
| "make it look like my old CV" + file | builds your own template from that design |
| "mark Acme as interview" | updates the status in `applications.csv` |
| "where have I applied?" | lists the tracker |
| "add my new AWS certificate to my profile" | updates the profile for every future application |
| "prep me for the Acme interview" | opens or extends that application's prep report |

## What you get per job

```
~/job-hunt/applications/<Company>_<Role>/
  job.json                       posting analysis, team profile, angles, verdict
  application.json               the CV and letter content
  <Name>_CV_<Company>.pdf/.html
  <Name>_CoverLetter_<Company>.pdf/.html
  email.md                       short message to the hiring manager
  prep.md                        for you: angle, gaps, pitch, tough questions, check results
  verify.json                    the full check report
~/job-hunt/applications.csv      one row per application
~/job-hunt/profile/              your career profile and photo
~/job-hunt/templates/            your own templates, if any
```

## The checks

Every decision with a right answer is made by a script, not the model:

| Script | Decides |
|---|---|
| `new_application.py` | duplicate posting (understands LinkedIn's many URL forms), folder name, job.json skeleton |
| `verify.py --stage job` | the job analysis is complete and evidenced before anything is written |
| `verify.py --stage draft` | style and facts, before rendering |
| `finalize.py` | renders, runs every check, writes the measured results into prep.md, tracks only on pass |

What `verify.py` catches:

| Check | Catches |
|---|---|
| Style | em/en dashes, stock phrases, placeholders, emoji, repeated bullet openers, overused verbs |
| Facts | employers, titles, dates, degrees, certificates, language levels, skills and numbers that are not in your profile |
| ATS | reads the PDF back as text: name and email extractable, sections in order, no broken glyphs, CV length, one-page letter, must-have keyword coverage |

![Left: the rendered CV. Right: the text an ATS extracts from the PDF, in reading order, with every must-have keyword from the posting found](media/ats-read-back.png)

## Templates

Four built-in designs, all single column, because multi-column layouts are
the most common reason ATS parsers scramble a CV:

| Template | Look |
|---|---|
| `classic` (default) | blue accents, optional photo |
| `modern` | tinted header band, teal accents |
| `minimal` | black and grey serif, never a photo |
| `compact` | smaller type, aims for one page |

Ask Claude to *"show me the templates"* to get previews with example data.
You can also bring your own: give Claude a CV whose look you like and it
rebuilds that design as a single-column template in `~/job-hunt/templates/`.
Every template must pass a check that renders example data and reads the PDF
back the way an ATS would.

## Markets

- `default`: international English, no photo.
- `de`: Germany, Austria, Switzerland: German salutation and closing (DIN
  5008, no comma after "Mit freundlichen Grüßen"), `Ort, DD.MM.YYYY`,
  `MM.YYYY - heute`, optional photo, work permit and availability lines.

## Troubleshooting

| Problem | Fix |
|---|---|
| `OSError` / "cannot load library" mentioning pango or gobject | Pango is missing: install it (see Requirements) and run again |
| A LinkedIn or Indeed link will not load | those sites need a login; paste the posting text, or save the page as PDF and give Claude the file |
| "number not found in profile" for something true | the number is missing from your profile; add it there once and it is available for every application |
| "appears nowhere in the profile" for a skill you have | same: add the skill to your profile |
| CV runs to 3 pages | ask for a shorter version, or switch to the `compact` template |
| A must-have keyword is reported missing | it is only added where your profile supports it; otherwise it is listed in prep.md as a gap to address in the interview |
| "already tracked" / duplicate | you applied before; Claude shows when and with what status, and continues only if you ask |

## FAQ

**What does it cost?** Nothing beyond your normal Claude usage. The PDF
tools are free and run locally.

**Does it send applications or emails?** No. It drafts; you send.

**Where is my data?** In the workspace you chose at setup (default
`~/job-hunt`), and the settings in `~/.cv-builder/config.json`. Nothing is
stored inside the plugin. To start over, delete both.

**Which model?** It was built and tested with Claude. Other agents can run
it (below), but output quality there has not been measured.

**Can it write the CV in German?** The CV and letter body are English; the
`de` market adds German letter conventions. Fully German applications are not
supported yet.

**How do I uninstall it?** `claude plugin uninstall cv-builder@moko-forge`,
then delete `~/.cv-builder/` and your workspace if you no longer want them.

## Other agents (Codex, Cursor, others)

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
example from `AGENTS.md`). Every script runs as `python3 <skill>/scripts/x.py`
and switches into the toolchain venv itself.

## Limitations

- CVs and letter bodies are written in English.
- Tested with Claude; other models are untested.
- No scraping behind logins (LinkedIn, Indeed): paste the text instead.
- The fact check sees digits, names and dates. Scope words like "led"
  versus "helped" are kept honest by the writing rules, not by a script, so
  read the CV before sending.

## Development

```
~/.cv-builder/venv/bin/python -m pytest skills/cv-builder/tests
python3 skills/cv-builder/scripts/templates.py check <name>
```

Eval prompts are in `skills/cv-builder/evals/evals.json` and use the
fictional profile in `assets/example_profile.json`. Keep any evals that use a
real profile outside the repository.

## License

MIT, see [LICENSE](../../LICENSE).
