# Market presets

The config's `market` picks one. The renderer applies date formats and the
photo rule; you apply the rest when writing `application.json`.

## default (international English)

- **Dates:** CV `Mar 2021 - Present`; letter `1 December 2026`.
- **Photo:** never. In the US, UK, Ireland and Canada a photo can get an
  application discarded for anti-discrimination reasons.
- **Personal data:** no date of birth, nationality, marital status.
- **Letter:** `Dear <Name>,` when the posting names a person, otherwise
  `Dear <Company> hiring team,`. Closing `Kind regards` (no comma after it is
  also fine; pick one and keep it). Subject `Application: <Position>`.
- **Work permit / availability lines:** only when they help (visa status is
  a known question for the role).

## de (Germany, Austria, Switzerland)

From the original pipeline, adjusted to current German guidance
(Bundesagentur für Arbeit, DIN 5008 conventions):

- **Dates:** CV `03.2021 - heute`; letter date line `München, 01.12.2026`
  (from config `city`). DIN 5008 also allows `1. Dezember 2026`; the
  numeric form is used for consistency with the CV.
- **Language:** English body unless the posting is in German and asks for
  German. Salutation and closing are German either way, a convention
  German recruiters read as local awareness:
  - Salutation: `Sehr geehrte Frau <Nachname>,` / `Sehr geehrter Herr <Nachname>,`
    when named; `Sehr geehrte Damen und Herren,` otherwise. A comma follows
    the salutation, and the next paragraph starts lowercase only in German
    text; in an English body start it uppercase as normal.
  - Closing: `Mit freundlichen Grüßen` with **no comma**. The old pipeline
    wrote a comma; that is wrong under DIN 5008.
  - Subject: `Bewerbung als <Position>` (no "Betreff:" label).
- **Photo:** customary but optional and legally not required (AGG). Include
  it when the user configured one; top right of the CV. Never on the letter.
- **Work permit and availability:** always show. German recruiters check
  these first for international candidates.
- **Language levels:** CEFR (A1 to C2), plus `Muttersprache` / `Native`.
- **Letter length:** strictly one A4 page.
- **CV length:** 1 to 2 pages is the norm; up to 3 for very senior profiles.
