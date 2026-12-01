#!/usr/bin/env python3
"""Gate an application before it is called done. Three checks, one report.

    <venv>/bin/python verify.py <application_dir> [--profile P] [--json]

1. style   - prose in application.json and email.md: dashes, placeholders,
             stock AI phrasing, repeated bullet openers.
2. facts   - every employer, title, date, degree, certificate, language,
             listed skill and number must exist in the career profile.
3. ats     - read the rendered PDFs back as plain text: contact details and
             section headings present and in order, no broken glyphs, page
             limits, and coverage of the job's must-have keywords.

Exit 0 = no errors (warnings allowed), 1 = errors. Fix errors and re-run;
do not hand over an application that has not passed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (DEFAULT_LABELS, ConfigMissing, load_config, profile_path, selected_template,  # noqa: E402
                 template_chain, template_headings)

# --- style -----------------------------------------------------------------

# Hard errors: unambiguous problems a human would never ship.
DASHES = {"—": "em dash", "–": "en dash", "―": "horizontal bar"}
PLACEHOLDER = re.compile(r"\[[^\]]{3,}\]|\{\{|\}\}|\bTODO\b|\bTBD\b|lorem ipsum|XX+\b", re.I)
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")

# Phrases that read as machine-written or as filler. Each is an error because
# a recruiter skimming 200 letters stops reading at exactly these.
BANNED = [
    "i am writing to express", "i am excited to apply", "i am thrilled", "i was thrilled",
    "proven track record", "results-driven", "results driven", "detail-oriented",
    "team player", "go-getter", "think outside the box", "hit the ground running",
    "fast-paced environment", "dynamic environment", "cutting-edge", "cutting edge",
    "state-of-the-art", "game-changer", "game changer", "synergy", "synergies",
    "leverage cross-functional", "leveraged cross-functional", "passionate about",
    "delve", "tapestry", "testament to", "in today's", "ever-evolving", "ever-changing",
    "navigate the complexities", "unwavering", "seamlessly", "elevate", "empower",
    "i believe i would be a great fit", "perfect fit", "dream job", "as an ai",
    "i hope this letter finds you", "thank you for your time and consideration",
    "tenacious", "rockstar", "ninja", "guru", "wizard",
]
# Words that are fine once and a tell when they pile up.
WATCH = ["spearheaded", "leveraged", "leveraging", "orchestrated", "utilized", "utilize",
         "robust", "innovative", "pivotal", "foster", "fostered", "meticulous", "honed",
         "showcase", "showcasing", "landscape", "realm", "comprehensive", "transformative",
         "streamlined", "furthermore", "moreover", "additionally"]
WATCH_LIMIT = 2


def prose_items(app: dict) -> list[tuple[str, str]]:
    """(location, text) for every human-readable string in application.json."""
    out: list[tuple[str, str]] = []
    cv, letter = app.get("cv", {}), app.get("letter") or {}
    for key in ("headline", "summary"):
        if cv.get(key):
            out.append((f"cv.{key}", cv[key]))
    for sec in ("experience", "projects"):
        for i, e in enumerate(cv.get(sec, [])):
            for k in ("summary",):
                if e.get(k):
                    out.append((f"cv.{sec}[{i}].{k}", e[k]))
            for j, b in enumerate(e.get("bullets", [])):
                out.append((f"cv.{sec}[{i}].bullets[{j}]", b))
    for i, a in enumerate(cv.get("additional", [])):
        out.append((f"cv.additional[{i}]", a))
    for key in ("subject", "salutation", "closing"):
        if letter.get(key):
            out.append((f"letter.{key}", letter[key]))
    for i, p in enumerate(letter.get("paragraphs", [])):
        out.append((f"letter.paragraphs[{i}]", p))
    return out


def check_style(items: list[tuple[str, str]], extra_text: str = "") -> tuple[list, list]:
    errors, warnings = [], []
    all_items = list(items) + ([("email.md", extra_text)] if extra_text else [])
    blob = " ".join(t for _, t in all_items).lower()
    for where, text in all_items:
        low = text.lower()
        for ch, name in DASHES.items():
            if ch in text:
                errors.append(f"{where}: {name} - rewrite the sentence (comma, full stop or 'and')")
        if PLACEHOLDER.search(text):
            errors.append(f"{where}: placeholder left in text: {PLACEHOLDER.search(text).group(0)!r}")
        if EMOJI.search(text):
            errors.append(f"{where}: emoji")
        for phrase in BANNED:
            if re.search(rf"(?<![a-z]){re.escape(phrase)}(?![a-z])", low):
                errors.append(f"{where}: stock phrase {phrase!r}")
    for word in WATCH:
        n = len(re.findall(rf"\b{re.escape(word)}\b", blob))
        if n > WATCH_LIMIT:
            warnings.append(f"'{word}' used {n} times (limit {WATCH_LIMIT}); vary or cut")
    openers: dict[str, int] = {}
    for where, text in items:
        if ".bullets[" in where:
            first = re.sub(r"[^a-z]", "", text.split()[0].lower()) if text.split() else ""
            openers[first] = openers.get(first, 0) + 1
    for verb, n in openers.items():
        if verb and n > 2:
            warnings.append(f"{n} bullets start with '{verb}'; vary the openers")
    return errors, warnings


# --- facts -----------------------------------------------------------------

def norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def flatten(obj) -> str:
    if isinstance(obj, dict):
        return " ".join(flatten(v) for v in obj.values())
    if isinstance(obj, list):
        return " ".join(flatten(v) for v in obj)
    return "" if obj is None else str(obj)


_LEGACY_DATES = re.compile(r"^\s*(\S+)\s*(?:-|–|—|to)\s*(\S+)\s*$", re.I)


def start_end(entry: dict) -> tuple[str | None, str | None]:
    """Profile entries use start/end; older profiles use 'dates': '2021-03 - Present'."""
    if "start" in entry or "end" in entry:
        return entry.get("start"), entry.get("end")
    m = _LEGACY_DATES.match(entry.get("dates") or "")
    if not m:
        return None, None
    end = m.group(2)
    return m.group(1), None if end.lower() in ("present", "heute", "now", "current") else end


NUMBER = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)*)")


def check_facts(app: dict, profile: dict) -> tuple[list, list]:
    errors, warnings = [], []
    cv = app.get("cv", {})
    pflat = flatten(profile)
    pnorm = norm(pflat)
    allowed_numbers = {str(n) for n in app.get("meta", {}).get("allowed_numbers", [])}

    pexp = [(norm(e.get("company")), norm(e.get("title")), *start_end(e)) for e in profile.get("experience", [])]
    for i, e in enumerate(cv.get("experience", [])):
        c, t = norm(e.get("company")), norm(e.get("title"))
        match = [p for p in pexp if p[0] == c]
        if not match:
            errors.append(f"cv.experience[{i}]: company {e.get('company')!r} not in profile")
            continue
        if not any(p[1] == t for p in match):
            errors.append(f"cv.experience[{i}]: title {e.get('title')!r} at {e.get('company')!r} not in profile")
            continue
        p = next(p for p in match if p[1] == t)
        if (e.get("start"), e.get("end")) != (p[2], p[3]):
            errors.append(f"cv.experience[{i}]: dates {e.get('start')}..{e.get('end')} differ from "
                          f"profile {p[2]}..{p[3]}")

    pedu = {(norm(e.get("institution")), norm(e.get("degree"))): start_end(e) for e in profile.get("education", [])}
    for i, e in enumerate(cv.get("education", [])):
        key = (norm(e.get("institution")), norm(e.get("degree")))
        if key not in pedu:
            errors.append(f"cv.education[{i}]: {e.get('degree')!r} at {e.get('institution')!r} not in profile")
        elif (e.get("start"), e.get("end")) != pedu[key]:
            errors.append(f"cv.education[{i}]: dates differ from profile {pedu[key]}")

    pcert = {norm(c.get("name")) for c in profile.get("certifications", [])}
    for i, c in enumerate(cv.get("certifications", [])):
        if norm(c.get("name")) not in pcert:
            errors.append(f"cv.certifications[{i}]: {c.get('name')!r} not in profile")

    plang = {norm(l.get("language")): norm(l.get("proficiency")) for l in profile.get("languages", [])}
    for i, l in enumerate(cv.get("languages", [])):
        lang = norm(l.get("language"))
        if lang not in plang:
            errors.append(f"cv.languages[{i}]: {l.get('language')!r} not in profile")
        elif norm(l.get("proficiency")) != plang[lang]:
            errors.append(f"cv.languages[{i}]: level {l.get('proficiency')!r} differs from profile")

    for g in cv.get("skills", []):
        for item in g.get("items", []):
            if norm(item) and norm(item) not in pnorm:
                errors.append(f"cv.skills: {item!r} appears nowhere in the profile")

    for where, text in prose_items(app):
        if where.startswith("letter.") and where.endswith(("salutation", "closing")):
            continue
        for num in NUMBER.findall(text):
            if num in allowed_numbers:
                continue
            if not re.search(rf"(?<![\d.,]){re.escape(num)}(?![\d])", pflat):
                errors.append(f"{where}: number {num!r} not found in profile (fabricated metric?)")
    return errors, warnings


# --- ats -------------------------------------------------------------------

BROKEN = re.compile("[�ﬀ-ﬆ]")  # replacement char, unmapped ligatures


def pdf_text(path: Path) -> tuple[str, int]:
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    return "\n".join((p.extract_text() or "") for p in reader.pages), len(reader.pages)


def check_ats(app_dir: Path, app: dict, profile: dict, job: dict | None,
              headings: list[str] | None = None) -> tuple[list, list, dict]:
    headings = headings or list(DEFAULT_LABELS.values())
    errors, warnings, metrics = [], [], {}
    cv_pdfs = sorted(app_dir.glob("*_CV_*.pdf"))
    letter_pdfs = sorted(app_dir.glob("*_CoverLetter_*.pdf"))
    if not cv_pdfs:
        return ["no CV PDF found; run render.py first"], warnings, metrics
    text, pages = pdf_text(cv_pdfs[-1])
    metrics["cv_pages"] = pages
    flat = re.sub(r"\s+", " ", text)
    person = profile.get("personal_info", {})
    for key in ("name", "email"):
        if person.get(key) and person[key] not in flat:
            errors.append(f"ats: {key} {person[key]!r} not extractable from the CV PDF")
    if BROKEN.search(text):
        errors.append("ats: broken glyphs or unmapped ligatures in extracted text (font problem)")
    # Headings are matched as whole lines (case-insensitive, CSS may
    # uppercase them), so the word "experience" in a bullet does not count.
    wanted = [h.upper() for h in headings]
    lines = [re.sub(r"\s+", " ", ln).strip().upper() for ln in text.splitlines()]
    found = []
    for ln in lines:
        hit = next((h for h in wanted if ln == h or (ln.startswith(h) and len(ln) <= len(h) + 15)), None)
        if hit and hit not in found:
            found.append(hit)
    if found != [h for h in wanted if h in found]:
        errors.append(f"ats: section headings extract out of order: {found} (expected order {wanted})")
    exp_label = next((h for h in wanted if "EXPERIENCE" in h or "WORK" in h or "EMPLOYMENT" in h), wanted[2] if len(wanted) > 2 else None)
    if app.get("cv", {}).get("experience") and exp_label and exp_label not in found:
        errors.append(f"ats: experience heading {exp_label!r} not found in extracted text")
    for e in app.get("cv", {}).get("experience", []):
        if norm(e.get("company")) not in norm(flat):
            errors.append(f"ats: employer {e.get('company')!r} missing from extracted text")
    if pages > 2:
        (errors if pages > 3 else warnings).append(f"ats: CV is {pages} pages (aim for 2)")
    if letter_pdfs:
        _, lpages = pdf_text(letter_pdfs[-1])
        metrics["letter_pages"] = lpages
        if lpages > 1:
            errors.append(f"ats: cover letter is {lpages} pages; it must fit on one")

    must = (job or {}).get("must_have_keywords") or []
    if must:
        low = norm(flat)
        hit = [k for k in must if norm(k) and norm(k) in low]
        missing = [k for k in must if k not in hit]
        metrics["must_have_coverage"] = round(len(hit) / len(must), 2)
        metrics["must_have_missing"] = missing
        if missing:
            warnings.append(f"ats: must-have keywords not in CV: {missing} "
                            "(add only if the profile supports them; otherwise address in prep.md)")
    return errors, warnings, metrics


# --- job analysis ------------------------------------------------------------

VERDICTS = ("apply", "apply with caveats", "skip")


def check_job(job: dict) -> tuple[list, list]:
    """job.json must be complete before the brief is shown or anything is written."""
    errors, warnings = [], []
    for key in ("company", "position", "description", "primary_pain_point"):
        if not str(job.get(key) or "").strip():
            errors.append(f"job.{key} is empty")
    must = job.get("must_have_keywords") or []
    if not isinstance(must, list) or not must:
        errors.append("job.must_have_keywords: list the posting's hard requirements in its own wording")
    elif len(must) > 15:
        warnings.append(f"job.must_have_keywords has {len(must)} items; keep the 5 to 12 that are truly required")
    team = job.get("team_profile") or {}
    anx = team.get("key_anxieties") or []
    if not anx:
        errors.append("job.team_profile.key_anxieties is empty")
    for i, a in enumerate(anx):
        if not str(a.get("evidence") or "").strip():
            errors.append(f"job.team_profile.key_anxieties[{i}] has no quoted evidence")
    for key in ("primary_motivator", "communication_style"):
        if not str((team.get(key) or {}).get("evidence") or "").strip():
            errors.append(f"job.team_profile.{key} has no quoted evidence")

    fit = job.get("fit") or {}
    verdict = str(fit.get("verdict") or "").strip().lower()
    kind = next((v for v in sorted(VERDICTS, key=len, reverse=True) if verdict.startswith(v)), None)
    if not kind:
        errors.append(f"job.fit.verdict must start with one of {list(VERDICTS)}")
    vectors = job.get("narrative_vectors") or []
    if kind != "skip":
        if len(vectors) < 2:
            errors.append("job.narrative_vectors: need at least two viable angles")
        names = [v.get("name") for v in vectors]
        if job.get("recommended_vector") not in names:
            errors.append("job.recommended_vector must be the name of one of the narrative_vectors")
        for i, v in enumerate(vectors):
            if not v.get("risk"):
                errors.append(f"job.narrative_vectors[{i}] has no risk")
            if not v.get("profile_evidence"):
                errors.append(f"job.narrative_vectors[{i}] has no profile_evidence")
    return errors, warnings


def job_verdict(job: dict) -> str | None:
    verdict = str((job.get("fit") or {}).get("verdict") or "").strip().lower()
    return next((v for v in sorted(VERDICTS, key=len, reverse=True) if verdict.startswith(v)), None)


# --- main ------------------------------------------------------------------

STAGES = ("job", "draft", "final")


def verify(app_dir: Path, profile: dict | None = None, skip_ats: bool = False, stage: str | None = None,
           cfg: dict | None = None) -> dict:
    """stage: job = job.json only; draft = job + style + facts; final = everything."""
    stage = stage or ("draft" if skip_ats else "final")
    job_path = app_dir / "job.json"
    job = json.loads(job_path.read_text(encoding="utf-8")) if job_path.exists() else None
    errors, warnings, metrics = [], [], {}
    if job is not None:
        j_err, j_warn = check_job(job)
        errors += j_err
        warnings += j_warn
    elif stage == "job":
        errors.append("no job.json in the application folder")
    if stage == "job":
        return {"ok": not errors, "stage": stage, "errors": errors, "warnings": warnings, "metrics": metrics}

    app = json.loads((app_dir / "application.json").read_text(encoding="utf-8"))
    email = (app_dir / "email.md").read_text(encoding="utf-8") if (app_dir / "email.md").exists() else ""
    s_err, s_warn = check_style(prose_items(app), email)
    f_err, f_warn = check_facts(app, profile or {})
    errors += s_err + f_err
    warnings += s_warn + f_warn
    if stage == "final":
        headings = template_headings(template_chain(selected_template(cfg, app), cfg))
        a_err, a_warn, metrics = check_ats(app_dir, app, profile or {}, job, headings)
        errors += a_err
        warnings += a_warn
    return {"ok": not errors, "stage": stage, "errors": errors, "warnings": warnings, "metrics": metrics}


def print_report(report: dict) -> None:
    for e in report["errors"]:
        print(f"ERROR   {e}")
    for w in report["warnings"]:
        print(f"warning {w}")
    for k, v in report["metrics"].items():
        print(f"metric  {k}: {v}")
    print("PASS" if report["ok"] else f"FAIL ({len(report['errors'])} errors)")


def load_profile(path: Path | None) -> dict:
    if path is None:
        path = profile_path(load_config())
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("app_dir", type=Path)
    ap.add_argument("--profile", type=Path)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--stage", choices=STAGES, default="final",
                    help="job: job.json only; draft: + style and facts; final: + PDF read-back")
    ap.add_argument("--skip-ats", action="store_true", help="same as --stage draft")
    args = ap.parse_args(argv)
    stage = "draft" if args.skip_ats else args.stage

    profile = None
    if stage != "job":
        try:
            profile = load_profile(args.profile)
        except ConfigMissing as e:
            print(e, file=sys.stderr)
            return 1
    try:
        cfg = load_config()
    except ConfigMissing:
        cfg = None
    report = verify(args.app_dir, profile, stage=stage, cfg=cfg)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_report(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    from lib import use_toolchain
    if "--stage" not in sys.argv or "final" in sys.argv:
        use_toolchain("pypdf")
    sys.exit(main())
