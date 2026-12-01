#!/usr/bin/env python3
"""Finish an application: render, run the full gate, record results, track.

    finalize.py <application_dir> [--no-track]

Order of work, all deterministic:
1. render CV and cover letter to HTML and tagged PDF
2. run every check (job, style, facts, ATS) and save verify.json
3. on failure: print the errors and exit 1. Nothing is tracked.
4. on success: write the measured results into prep.md (between markers, so
   re-running replaces them) and add or update the applications.csv row.

The application is done only when this exits 0.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import ConfigMissing, load_config, profile_path, tracker_path  # noqa: E402
import tracker  # noqa: E402

START, END = "<!-- verify:start -->", "<!-- verify:end -->"


def results_block(report: dict) -> str:
    m = report["metrics"]
    lines = [START, "## Verify results", ""]
    lines.append(f"- Gate: {'PASS' if report['ok'] else 'FAIL'}")
    if "must_have_coverage" in m:
        missing = ", ".join(m.get("must_have_missing") or []) or "none"
        lines.append(f"- Must-have keyword coverage: {m['must_have_coverage']:.0%} (missing: {missing})")
    if "cv_pages" in m:
        lines.append(f"- CV pages: {m['cv_pages']}; letter pages: {m.get('letter_pages', 'n/a')}")
    if report["warnings"]:
        lines.append("- Warnings left in place:")
        lines += [f"  - {w}" for w in report["warnings"]]
    else:
        lines.append("- No warnings.")
    lines.append(END)
    return "\n".join(lines)


def update_prep(prep: Path, block: str) -> None:
    text = prep.read_text(encoding="utf-8")
    if START in text and END in text:
        text = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: block, text, flags=re.S)
    else:
        # Replace a hand-written "Verify results" section if one exists.
        text = re.sub(r"\n## Verify results\n.*?(?=\n## |\Z)", "", text, flags=re.S).rstrip()
        text += "\n\n" + block
    prep.write_text(text.rstrip() + "\n", encoding="utf-8")


def track(csv_path: Path, app_dir: Path, meta: dict, job: dict, coverage) -> str:
    url = meta.get("job_url") or job.get("job_url") or ""
    company, position = meta.get("company", ""), meta.get("position", "")
    score = "" if coverage is None else str(coverage)
    known = (url and tracker.find(csv_path, url)) or any(
        r.get("folder") == str(app_dir) for r in tracker.read_rows(csv_path))
    if known:
        # A re-run after fixes must not leave the first run's score behind;
        # the status the user set (applied, interview...) is kept.
        tracker.update(csv_path, url=url, folder=str(app_dir), score=score)
        return "already tracked (score updated)"
    tracker.add(csv_path, company, position, url, score, str(app_dir))
    return "tracked"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("app_dir", type=Path)
    ap.add_argument("--no-track", action="store_true")
    args = ap.parse_args(argv)
    app_dir = args.app_dir.resolve()

    try:
        cfg = load_config()
    except ConfigMissing as e:
        print(e, file=sys.stderr)
        return 1
    for name in ("job.json", "application.json", "email.md", "prep.md"):
        if not (app_dir / name).exists():
            print(f"Missing {name} in {app_dir}. Write it before finalizing.", file=sys.stderr)
            return 1

    import render
    import verify
    profile = json.loads(profile_path(cfg).read_text(encoding="utf-8"))
    paths = render.render(app_dir, profile, cfg.get("market", "default"), cfg.get("photo"),
                          cfg.get("city"), cfg=cfg)
    report = verify.verify(app_dir, profile, stage="final", cfg=cfg)
    (app_dir / "verify.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    verify.print_report(report)
    if not report["ok"]:
        print("\nNot finalized: fix the errors above, then run finalize.py again.")
        return 1

    update_prep(app_dir / "prep.md", results_block(report))
    app = json.loads((app_dir / "application.json").read_text(encoding="utf-8"))
    job = json.loads((app_dir / "job.json").read_text(encoding="utf-8"))
    status = "not tracked (--no-track)" if args.no_track else track(
        tracker_path(cfg), app_dir, app.get("meta", {}), job, report["metrics"].get("must_have_coverage"))

    print(json.dumps({"app_dir": str(app_dir), **paths, "prep": str(app_dir / "prep.md"),
                      "tracker": status}, indent=2))
    return 0


if __name__ == "__main__":
    from lib import use_toolchain
    use_toolchain("weasyprint", "jinja2", "pypdf")
    sys.exit(main())
