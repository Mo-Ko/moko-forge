#!/usr/bin/env python3
"""Start an application: duplicate check, folder, posting, job.json skeleton.

    new_application.py --company "Acme" --position "Backend Engineer" \
        [--url URL] [--posting-file posting.txt | --posting-stdin] [--force]

Exit 0 and print JSON {"app_dir", "created", "posting"} on success.
Exit 3 if the URL is already in applications.csv (unless --force), printing
when and with what status it was tracked.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import ConfigMissing, application_dir, load_config, tracker_path  # noqa: E402
from tracker import DUPLICATE, find, normalize_url  # noqa: E402

JOB_SKELETON = {
    "company": "", "position": "", "location": "", "remote": "", "seniority": "",
    "language_requirements": [], "salary": None, "job_url": "", "apply_url": "",
    "contact_person": None, "ats_platform": None, "description": "",
    "must_have_keywords": [], "nice_to_have_keywords": [], "hidden_requirements": [],
    "competency_pillars": [], "primary_pain_point": "",
    "team_profile": {
        "primary_motivator": {"value": "", "evidence": ""},
        "key_anxieties": [],
        "communication_style": {"value": "", "evidence": ""},
    },
    "narrative_vectors": [], "recommended_vector": "", "recommendation_rationale": "",
    "fit": {"strong": [], "gaps": [], "verdict": ""},
}


def same_posting(folder: Path, url: str | None) -> bool:
    job = folder / "job.json"
    if not url or not job.exists():
        return False
    existing = json.loads(job.read_text(encoding="utf-8")).get("job_url") or ""
    return bool(existing) and normalize_url(existing) == normalize_url(url)


def pick_folder(cfg: dict, company: str, position: str, url: str | None) -> tuple[Path, bool]:
    """(folder, reused). Same posting reuses its folder; a different one gets _2, _3 ..."""
    base = application_dir(cfg, company, position)
    candidate, n = base, 1
    while candidate.exists():
        if same_posting(candidate, url):
            return candidate, True
        n += 1
        candidate = base.with_name(f"{base.name}_{n}")
    return candidate, False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--company", required=True)
    ap.add_argument("--position", required=True)
    ap.add_argument("--url")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--posting-file", type=Path, help="posting text, HTML or PDF the user saved")
    src.add_argument("--posting-stdin", action="store_true", help="read pasted posting text from stdin")
    ap.add_argument("--force", action="store_true", help="continue even if the URL is already tracked")
    args = ap.parse_args(argv)

    try:
        cfg = load_config()
    except ConfigMissing as e:
        print(e, file=sys.stderr)
        return 1

    if args.url and not args.force:
        row = find(tracker_path(cfg), args.url)
        if row:
            print(f"DUPLICATE: {row['company']} / {row['position']} tracked on {row['date']} "
                  f"(status: {row['status']}, folder: {row['folder']}). Re-run with --force to continue.")
            return DUPLICATE

    folder, reused = pick_folder(cfg, args.company, args.position, args.url)
    folder.mkdir(parents=True, exist_ok=True)

    posting = None
    if args.posting_file:
        if not args.posting_file.is_file():
            print(f"Posting file not found: {args.posting_file}", file=sys.stderr)
            return 1
        posting = folder / f"posting{args.posting_file.suffix.lower() or '.txt'}"
        posting.write_bytes(args.posting_file.read_bytes())
    elif args.posting_stdin:
        posting = folder / "posting.txt"
        posting.write_text(sys.stdin.read(), encoding="utf-8")

    job_path = folder / "job.json"
    if not job_path.exists():
        job = json.loads(json.dumps(JOB_SKELETON))
        job.update(company=args.company, position=args.position, job_url=args.url or "")
        job_path.write_text(json.dumps(job, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({"app_dir": str(folder), "created": not reused,
                      "posting": str(posting) if posting else None}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
