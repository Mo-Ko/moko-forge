# First-time setup

Runs once, when `configure.py --show` reports no config. Keep it to one
round of questions: use the agent's structured question tool if it has one
(AskUserQuestion in Claude Code), otherwise ask in one chat message.

## 1. Toolchain

```bash
python3 <skill>/scripts/setup_check.py
```

If anything is missing, say what and why (WeasyPrint turns the HTML into a
tagged, text-based PDF that ATS parsers can read; Pango is its text
engine), then with the user's consent:

```bash
python3 <skill>/scripts/setup_check.py --install
```

Pango is a system library the script cannot install for the user; it
prints the right command (`brew install pango` on macOS). Never run `sudo`
yourself.

## 2. Questions

Ask together, with these defaults:

| Question | Default | Why it matters |
|---|---|---|
| Where should applications and your profile live? | `~/job-hunt` | Private data stays out of the plugin and any repo. Suggest a folder the user backs up. |
| Which job market do you mainly apply in? | `default` (international English) | `de` adds German letter conventions, photo, work-permit line (markets.md). |
| Include a photo? (only asked for `de`) | no | Customary in DACH, never elsewhere. Ask for the image path. |
| City for the letter's date line? (only `de`) | from their location | "München, 01.12.2026". |
| Which CV template? | `classic` | `classic`, `modern`, `minimal`, `compact`, or their own (references/templates.md). Offer to render previews; for `de` with a photo, `minimal` and `compact` show none. |

## 3. Write it

```bash
python3 <skill>/scripts/configure.py --workspace <dir> --market <default|de> \
    [--photo <path>|none] [--city <city>] [--template <name>]
```

This writes `~/.cv-builder/config.json`, creates `<dir>/profile/`,
`<dir>/applications/`, `<dir>/templates/` and `<dir>/applications.csv`, and copies the photo
into the profile folder. Re-run it any time to change a setting; unspecified
options keep their values.

If the user wants their own template (for example, the look of a CV they
already have), set it up after the profile with references/templates.md.

## 4. Next

If `<dir>/profile/career_profile.json` does not exist, continue with the
profile (profile.md) before anything else.
