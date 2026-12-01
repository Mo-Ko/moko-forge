#!/usr/bin/env python3
"""Render application.json into CV and cover letter HTML + tagged PDF.

    <venv>/bin/python render.py <application_dir> [--profile P] [--market M]

Contact details always come from the career profile, never from
application.json, so a typo in a phone number cannot be introduced per job.
Writes <Name>_CV_<Company>.{html,pdf} and <Name>_CoverLetter_<Company>.{html,pdf}
into the application folder and prints their paths as JSON.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (ConfigMissing, load_config, profile_path, sanitize_filename, selected_template,  # noqa: E402
                 template_chain, template_css, template_labels, template_meta)

MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_EN_LONG = ["January", "February", "March", "April", "May", "June", "July",
                  "August", "September", "October", "November", "December"]

MARKET_RULES = {
    "default": {"present": "Present", "photo": False},
    "de": {"present": "heute", "photo": True},
}


def fmt_month(value: str | None, market: str) -> str:
    """'2023-04' -> 'Apr 2023' (default) or '04.2023' (de); None -> Present/heute."""
    if not value:
        return MARKET_RULES[market]["present"]
    value = str(value)
    parts = value.split("-")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        y, m = int(parts[0]), int(parts[1])
        return f"{m:02d}.{y}" if market == "de" else f"{MONTHS_EN[m - 1]} {y}"
    return value  # a bare year or free text is passed through untouched


def fmt_range(start: str | None, end: str | None, market: str) -> str:
    if not start:
        return fmt_month(end, market) if end else ""
    return f"{fmt_month(start, market)} - {fmt_month(end, market)}"


def letter_date(iso: str | None, market: str, city: str | None) -> str:
    d = date.fromisoformat(iso) if iso else date.today()
    if market == "de":
        text = f"{d.day:02d}.{d.month:02d}.{d.year}"
        return f"{city}, {text}" if city else text
    text = f"{d.day} {MONTHS_EN_LONG[d.month - 1]} {d.year}"
    return f"{city}, {text}" if city else text


def build_env(chain: list[Path]):
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    # Most specific template first: a custom cv.html.j2 overrides the base one.
    return Environment(loader=FileSystemLoader([str(d) for d in chain]),
                       autoescape=select_autoescape(["html", "j2"]),
                       trim_blocks=True, lstrip_blocks=True)


def render_app(app: dict, out_dir: Path, profile: dict, market: str, photo: str | None = None,
               city: str | None = None, pdf: bool = True, template: str | None = None,
               cfg: dict | None = None) -> dict:
    """Render an application dict into out_dir. Returns paths written."""
    meta, cv, letter = app["meta"], app["cv"], app.get("letter")
    person = profile["personal_info"]
    rules = MARKET_RULES[market]
    name_t = template or selected_template(cfg, app)
    chain = template_chain(name_t, cfg)
    tmeta = template_meta(chain[0])

    env = build_env(chain)
    env.filters["range"] = lambda e: fmt_range(e.get("start"), e.get("end"), market)
    use_photo = bool(photo and rules["photo"] and tmeta.get("photo", True)
                     and cv.get("include_photo", True) and Path(photo).is_file())
    ctx = {"meta": meta, "cv": cv, "letter": letter, "person": person, "market": market,
           "css": template_css(chain), "labels": template_labels(chain), "template_name": name_t,
           "photo_uri": Path(photo).resolve().as_uri() if use_photo else None,
           "letter_date": letter_date((letter or {}).get("date"), market,
                                      (letter or {}).get("city") or city)}

    name = sanitize_filename(person["name"]).replace(" ", "_")
    company = sanitize_filename(meta["company"]).replace(" ", "_")
    out = {"template": name_t}
    docs = [("cv", "cv.html.j2", f"{name}_CV_{company}")]
    if letter:
        docs.append(("letter", "letter.html.j2", f"{name}_CoverLetter_{company}"))
    out_dir.mkdir(parents=True, exist_ok=True)
    for key, tpl, stem in docs:
        html = env.get_template(tpl).render(**ctx)
        html_path = out_dir / f"{stem}.html"
        html_path.write_text(html, encoding="utf-8")
        out[f"{key}_html"] = str(html_path)
        if pdf:
            from weasyprint import HTML
            pdf_path = out_dir / f"{stem}.pdf"
            # base_url is the template folder, so a custom template can ship
            # its own fonts and images. pdf_tags gives a structure tree:
            # screen readers and the better ATS parsers read headings and
            # lists in order instead of guessing.
            HTML(string=html, base_url=str(chain[0]) + "/").write_pdf(pdf_path, pdf_tags=True)
            out[f"{key}_pdf"] = str(pdf_path)
    return out


def render(app_dir: Path, profile: dict, market: str, photo: str | None = None,
           city: str | None = None, pdf: bool = True, template: str | None = None,
           cfg: dict | None = None) -> dict:
    app = json.loads((app_dir / "application.json").read_text(encoding="utf-8"))
    return render_app(app, app_dir, profile, market, photo, city, pdf, template, cfg)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("app_dir", type=Path)
    ap.add_argument("--profile", type=Path)
    ap.add_argument("--market")
    ap.add_argument("--no-pdf", action="store_true")
    ap.add_argument("--template", help="override the configured template for this render")
    args = ap.parse_args(argv)

    try:
        cfg = load_config()
    except ConfigMissing:
        cfg = {}
    prof = args.profile or (profile_path(cfg) if cfg else None)
    if not prof or not Path(prof).exists():
        print("No career profile found; pass --profile or run setup.", file=sys.stderr)
        return 1
    profile = json.loads(Path(prof).read_text(encoding="utf-8"))
    market = args.market or cfg.get("market", "default")
    out = render(args.app_dir, profile, market, cfg.get("photo"), cfg.get("city"),
                 pdf=not args.no_pdf, template=args.template, cfg=cfg)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    from lib import use_toolchain
    use_toolchain("weasyprint", "jinja2")
    sys.exit(main())
