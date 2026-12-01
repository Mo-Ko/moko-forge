# The career profile

`<workspace>/profile/career_profile.json` is the single source of truth for
every application. It is built once, then grown over time. Quality here
caps quality everywhere: a vague profile can only produce a vague CV,
because the writer is not allowed to invent.

## Building it

Ask the user for whatever they have, as files or pasted text: an existing CV
(PDF or DOCX), a LinkedIn profile export ("Save to PDF" on their profile
page), project READMEs, performance reviews, old cover letters. More raw
material is better; the profile should hold more than any single CV shows.

Then:

1. **Extract everything**, not just what looks impressive. Old roles, side
   projects, volunteering and certificates often answer a future job's
   must-have.
2. **Normalize.** Dates as `YYYY-MM` (`end: null` for the current role).
   Standard job titles as the person actually held them. CEFR levels for
   languages.
3. **Keep achievements as stated.** Write bullets with the numbers the source
   gives. Do not round, estimate, or add numbers. Where a bullet clearly
   had an outcome but the source gives no figure, keep it without one and
   add a `pending_questions` entry ("Roughly how much did the reconciliation
   rewrite reduce runtime?").
4. **Ask the pending questions.** Show the user the list, one batch, and
   fold their answers in. Unanswered questions stay in the file; never fill
   them with plausible guesses.
5. **Write the file** and show a short summary: roles, years, top skills,
   open questions.

If the user already has a `career_profile.json` from the older pipeline
(`dates: "2021-03 - Present"` strings, `cgpa`), convert it to this shape;
`verify.py` still reads the legacy `dates` field if you have not.

Updating later: when the user mentions a new achievement, certificate or
role in conversation, offer to add it to the profile.

## Shape

See `assets/example_profile.json` for a complete fictional example.

```json
{
  "personal_info": {
    "name": "", "email": "", "phone": "", "location": "",
    "linkedin": "", "github": "", "website": "",
    "work_authorization": "", "availability": ""
  },
  "career_summary": {"title": "", "overview": "", "keywords": []},
  "skills": [{"category": "", "keywords": []}],
  "experience": [{
    "company": "", "title": "", "start": "YYYY-MM", "end": "YYYY-MM or null",
    "location": "", "summary": "", "responsibilities": [], "technologies": []
  }],
  "education": [{"institution": "", "degree": "", "start": "", "end": "", "grade": ""}],
  "certifications": [{"name": "", "institution": "", "date": ""}],
  "projects": [{
    "project_name": "", "project_url": "", "tools": [], "description": "",
    "impact_results": "", "responsibilities": [], "keywords": []
  }],
  "languages": [{"language": "", "proficiency": ""}],
  "additional_sections": {"awards": [], "volunteering": [], "publications": []},
  "pending_questions": []
}
```

Field notes:

- `responsibilities` holds achievement bullets in the user's own facts. It is
  raw material: the writer rephrases and selects per job.
- Two roles at the same company are two entries.
- `personal_info` is what the renderer prints in the header. It is never
  copied into `application.json`, so contact details cannot drift per job.
- The file is private. It lives only in the user's workspace and must never
  be copied into the plugin, a repo, or an eval set that gets shared.
