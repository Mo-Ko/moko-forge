# CV templates

The template decides how the CV and cover letter look, never what they say.
Content always comes from `application.json`; every template renders the
same data, so switching templates never needs a rewrite.

All templates are **single column**. That is a hard rule, not a style
choice: multi-column layouts and sidebars are the most common reason ATS
parsers scramble a CV, reading straight across both columns.
`templates.py check` rejects them.

## Built-in templates

| Name | Look | Photo | Good for |
|---|---|---|---|
| `classic` | blue accents, uppercase section rules | optional, top right | default; most markets |
| `modern` | tinted header band, teal accent bars | optional | product, startup, design-aware companies |
| `minimal` | black and grey serif, centred name, "Profile" heading | never | UK, US, consulting, finance, conservative industries |
| `compact` | smaller type, tight spacing | never | early career, or when the content must fit on one page |

```bash
python3 <skill>/scripts/templates.py list                   # * marks the current default
python3 <skill>/scripts/templates.py preview <name>         # renders the fictional example
python3 <skill>/scripts/configure.py --template <name>      # change the default
```

Previews go to `<workspace>/templates/_previews/<name>/` (PDF, plus PNG on
macOS). Show the user the previews when they choose, rather than describing
the templates.

**One job, different template:** set `"template": "<name>"` in that
application's `application.json` → `meta`, then finalize again. Useful when
one posting is for a bank (minimal) and the next for a startup (modern).

## The user's own template

Templates in `<workspace>/templates/<name>/` belong to the user, survive
plugin updates, and override a built-in of the same name.

### From scratch, or tweaking a built-in

```bash
python3 <skill>/scripts/templates.py new <name> --extends classic          # CSS only
python3 <skill>/scripts/templates.py new <name> --extends classic --full   # also copy the HTML
```

Most changes (colours, fonts, spacing, heading style) are CSS only: the new
`styles.css` is layered on top of the parent's, so it only needs the rules
that differ. Copy the HTML (`--full`) only to change structure, such as
moving education above experience.

`template.json` fields:

| Field | Meaning |
|---|---|
| `name`, `description` | shown by `templates.py list` |
| `extends` | parent template (CSS and HTML fall back to it) |
| `photo` | `false` to never show a photo, whatever the market |
| `labels` | rename sections: `{"summary": "Profile", "experience": "Work History"}`. Keys: summary, skills, experience, projects, education, certifications, languages |
| `headings` | only with custom HTML whose headings differ from the labels: the section headings in page order, for the ATS check |

### From a CV design the user already likes

The user may hand you a PDF, DOCX, screenshot or HTML of a CV whose look
they want. Recreate the **look**, not the content:

1. Look at it (render a PDF to an image if needed) and note: fonts (or the
   nearest freely available ones), colours, header arrangement, heading
   style, spacing, date placement, photo placement.
2. `templates.py new <name> --extends classic`, then write `styles.css` to
   match. Use `--full` and edit `cv.html.j2` only if the structure differs.
3. **If the source is two-column or has a sidebar, do not copy that.**
   Translate it to one column (sidebar content becomes a section near the
   top) and tell the user why: the two-column version is exactly what ATS
   parsers misread.
4. Fonts: use system or Google Fonts that the user can legally use. A
   font file placed in the template folder can be referenced as
   `url("MyFont.woff2")` in `@font-face`. Never copy a commercial font
   out of a document.
5. Run `templates.py check <name>` and fix until it passes, then show the
   user the preview next to their original.
6. `configure.py --template <name>` if they want it as the default.

Never put personal data in a template. The name, contact details and photo
come from the profile at render time.

### Variables available in `cv.html.j2` and `letter.html.j2`

| Variable | Content |
|---|---|
| `person` | `personal_info` from the profile: name, email, phone, location, linkedin, github, website, work_authorization, availability |
| `cv` | the `cv` object from application.json: headline, summary, skills, experience, projects, education, certifications, languages, additional, show_work_permit, show_availability |
| `letter` | the `letter` object: recipient_lines, subject, salutation, paragraphs, closing |
| `letter_date` | the formatted date line for the market |
| `meta` | company, position, job_url |
| `labels` | section headings after the template's renames |
| `photo_uri` | file URI of the photo, or empty when the market or template says no photo |
| `css` | the layered stylesheet; include it with `<style>{{ css | safe }}</style>` |
| `market`, `template_name` | for conditional styling |
| `entry | range` filter | formatted date range for an experience or education entry |

Start from `assets/templates/_base/cv.html.j2`; it shows every variable in
use.

## What `templates.py check` enforces

- No multi-column text (`column-count`, `columns`, multi-column grids) and
  no tables. Floats, absolute positioning and hidden content are warnings.
- Renders the fictional example and reads the PDF back: name and email
  extractable exactly as written (CSS uppercasing the name fails this),
  section headings found and in order, every experience bullet extractable,
  employers present, CV at most 2 to 3 pages, letter exactly one page.
