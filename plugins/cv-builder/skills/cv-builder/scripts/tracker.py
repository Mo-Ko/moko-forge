#!/usr/bin/env python3
"""applications.csv: one row per application, plus a duplicate-URL check.

    tracker.py check <url>                    exit 0 = new, 3 = already applied
    tracker.py add --company X --position Y --url U [--score 0.8] [--folder F]
    tracker.py status <url> <status>          e.g. applied, interview, rejected
    tracker.py list
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import load_config, tracker_path  # noqa: E402

FIELDS = ["date", "company", "position", "url", "score", "status", "folder"]
DUPLICATE = 3

# A cell starting with one of these is run as a formula by Excel, LibreOffice
# and Google Sheets. Company and position come from job postings, which are
# untrusted, so a posting named "=HYPERLINK(...)" must not become live when the
# user opens applications.csv. Prefixing a quote makes the cell plain text.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")


def safe_cell(value) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def safe_row(row: dict) -> dict:
    return {k: safe_cell(row.get(k, "")) for k in FIELDS}

# Query parameters that identify a tracking click, not a job.
_TRACKING = {"trk", "trackingid", "refid", "ref", "src", "source", "gclid", "fbclid",
             "eboffset", "lipi", "origin", "position", "pagenum"}


def normalize_url(url: str) -> str:
    """Canonical form for duplicate checks: no scheme/www/fragment/tracking params.

    LinkedIn job links collapse to their numeric job id, since the same job
    appears under /jobs/view/<id>, ?currentJobId=<id> and localized hosts.
    """
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    query = dict(parse_qsl(parts.query))
    if host.endswith("linkedin.com"):
        job_id = query.get("currentJobId")
        if not job_id:
            segs = [s for s in parts.path.split("/") if s]
            if "view" in segs and segs.index("view") + 1 < len(segs):
                job_id = segs[segs.index("view") + 1].rsplit("-", 1)[-1]
        if job_id:
            return f"linkedin.com/jobs/view/{job_id}"
    kept = sorted((k, v) for k, v in query.items()
                  if k.lower() not in _TRACKING and not k.lower().startswith("utm_"))
    path = parts.path.rstrip("/")
    return urlunsplit(("", host, path, urlencode(kept), "")).lstrip("/")


def ensure_tracker(path: Path) -> Path:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(FIELDS)
    return path


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def find(path: Path, url: str) -> dict | None:
    key = normalize_url(url)
    for row in read_rows(path):
        if row.get("url") and normalize_url(row["url"]) == key:
            return row
    return None


def add(path: Path, company: str, position: str, url: str, score: str = "",
        folder: str = "", status: str = "drafted") -> dict:
    ensure_tracker(path)
    row = {"date": date.today().isoformat(), "company": company, "position": position,
           "url": url, "score": score, "status": status, "folder": folder}
    with path.open("a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=FIELDS).writerow(safe_row(row))
    return row


def update(path: Path, url: str = "", folder: str = "", **fields) -> bool:
    """Set fields on the row matching url (normalized) or folder. True if a row changed."""
    rows = read_rows(path)
    key = normalize_url(url) if url else None
    hit = False
    for row in rows:
        by_url = key and row.get("url") and normalize_url(row["url"]) == key
        by_folder = folder and row.get("folder") == folder
        if by_url or by_folder:
            row.update({k: v for k, v in fields.items() if v is not None})
            hit = True
    if hit:
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(safe_row(r) for r in rows)
    return hit


def set_status(path: Path, url: str, status: str) -> bool:
    return update(path, url=url, status=status)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, help="override the tracker path (tests)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("url")
    a = sub.add_parser("add")
    a.add_argument("--company", required=True); a.add_argument("--position", required=True)
    a.add_argument("--url", required=True); a.add_argument("--score", default="")
    a.add_argument("--folder", default=""); a.add_argument("--status", default="drafted")
    s = sub.add_parser("status"); s.add_argument("url"); s.add_argument("status")
    sub.add_parser("list")
    args = ap.parse_args(argv)

    path = args.csv or tracker_path(load_config())

    if args.cmd == "check":
        row = find(path, args.url)
        if row:
            print(f"DUPLICATE: {row['company']} / {row['position']} on {row['date']} "
                  f"(status: {row['status']}, folder: {row['folder']})")
            return DUPLICATE
        print("NEW")
        return 0
    if args.cmd == "add":
        if find(path, args.url):
            print("Already tracked; use `status` to update it.", file=sys.stderr)
            return DUPLICATE
        print(add(path, args.company, args.position, args.url, args.score, args.folder, args.status))
        return 0
    if args.cmd == "status":
        if not set_status(path, args.url, args.status):
            print("URL not in tracker.", file=sys.stderr)
            return 1
        return 0
    for row in read_rows(path):
        print(" | ".join(row.get(k, "") for k in FIELDS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
