#!/usr/bin/env python3
"""CV templates: list, preview, check, and scaffold your own.

    templates.py list
    templates.py preview <name> [--market de] [--out DIR]   render the fictional example
    templates.py check <name>                                 preview + ATS and layout gate
    templates.py new <name> [--extends classic] [--full]      start a template in your workspace

Built-in templates live in the skill (assets/templates/). Your own live in
<workspace>/templates/<name>/ and are never touched by plugin updates:

    template.json   {"name", "description", "extends"?, "photo"?, "labels"?, "headings"?}
    styles.css      layered on top of the template it extends
    cv.html.j2      optional; only if you change the markup, not just the look
    letter.html.j2  optional
    fonts, images   optional; referenced relative to the template folder

A template is usable only after `check` passes: it renders the fictional
example profile and reads the PDF back the way an ATS would.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (ASSETS, BASE_TEMPLATE, BUILTIN_TEMPLATES, ConfigMissing, TemplateError,  # noqa: E402
                 find_template, load_config, template_chain, template_css, template_headings,
                 template_meta, user_templates_dir)

EXAMPLE_PROFILE = ASSETS / "example_profile.json"
EXAMPLE_APP = ASSETS / "example_application.json"

# Layout features that break reading order in ATS parsers. Multi-column text
# is the classic failure: the parser reads straight across both columns.
CSS_ERRORS = [
    (r"column-count\s*:\s*[2-9]", "multi-column text (column-count)"),
    (r"(?<![-\w])columns\s*:\s*[2-9]", "multi-column text (columns)"),
    (r"grid-template-columns\s*:[^;]*\s\S", "grid with several columns"),
]
CSS_WARNINGS = [
    (r"float\s*:\s*(left|right)", "float can reorder text; check the extracted order carefully"),
    (r"position\s*:\s*(absolute|fixed)", "absolutely positioned content may extract out of order"),
    (r"display\s*:\s*none", "hidden content is invisible to ATS too; make sure nothing important is hidden"),
]


def cfg_or_none() -> dict | None:
    try:
        return load_config()
    except ConfigMissing:
        return None


def all_templates(cfg: dict | None) -> list[dict]:
    rows = []
    user = user_templates_dir(cfg)
    roots = [("built-in", BUILTIN_TEMPLATES)] + ([("yours", user)] if user and user.exists() else [])
    for source, root in roots:
        for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("_")):
            if (d / "template.json").exists():
                meta = template_meta(d)
                rows.append({"name": d.name, "source": source, "path": str(d),
                             "description": meta.get("description", ""), "extends": meta.get("extends")})
    return rows


def preview(name: str, cfg: dict | None, market: str, out: Path) -> dict:
    import render
    app = json.loads(EXAMPLE_APP.read_text(encoding="utf-8"))
    app["meta"]["template"] = name
    profile = json.loads(EXAMPLE_PROFILE.read_text(encoding="utf-8"))
    # Previews use a neutral silhouette rather than anyone's real photo.
    photo = str(ASSETS / "preview_photo.svg")
    paths = render.render_app(app, out, profile, market, photo, "Berlin", True, name, cfg)
    (out / "application.json").write_text(json.dumps(app, indent=2), encoding="utf-8")
    if shutil.which("qlmanage"):  # macOS: page-one PNGs for a quick look
        for key in ("cv_pdf", "letter_pdf"):
            if key in paths:
                subprocess.run(["qlmanage", "-t", "-s", "1200", "-o", str(out), paths[key]],
                               capture_output=True)
                png = Path(paths[key] + ".png")
                if not png.exists():
                    png = out / (Path(paths[key]).name + ".png")
                if png.exists():
                    paths[key.replace("_pdf", "_png")] = str(png)
    return paths


def check(name: str, cfg: dict | None, market: str, out: Path) -> dict:
    import verify
    errors, warnings = [], []
    chain = template_chain(name, cfg)
    css = template_css(chain)
    for pattern, msg in CSS_ERRORS:
        if re.search(pattern, css, re.I):
            errors.append(f"css: {msg}")
    for pattern, msg in CSS_WARNINGS:
        if re.search(pattern, css, re.I):
            warnings.append(f"css: {msg}")
    for d in chain[:-1]:
        for tpl in ("cv.html.j2", "letter.html.j2"):
            f = d / tpl
            if f.exists() and re.search(r"<table", f.read_text(encoding="utf-8"), re.I):
                errors.append(f"{f.name}: tables break ATS parsing; use headings, paragraphs and lists")

    try:
        paths = preview(name, cfg, market, out)
    except Exception as e:  # a broken custom template should report, not crash
        return {"ok": False, "errors": errors + [f"render failed: {e}"], "warnings": warnings, "paths": {}}

    app = json.loads((out / "application.json").read_text(encoding="utf-8"))
    profile = json.loads(EXAMPLE_PROFILE.read_text(encoding="utf-8"))
    job = {"must_have_keywords": ["Python", "Kafka", "PostgreSQL", "Kubernetes"]}
    a_err, a_warn, metrics = verify.check_ats(out, app, profile, job, template_headings(chain))
    errors += a_err
    warnings += a_warn
    text, _ = verify.pdf_text(Path(paths["cv_pdf"]))
    flat = re.sub(r"\s+", " ", text)
    # Every bullet of the example must survive extraction: catches text drawn
    # as images, hidden sections, or clipped overflow.
    for e in app["cv"]["experience"]:
        for b in e["bullets"]:
            if re.sub(r"\s+", " ", b)[:40] not in flat:
                errors.append(f"ats: bullet not extractable: {b[:50]!r}...")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "metrics": metrics, "paths": paths}


def scaffold(name: str, cfg: dict, extends: str, full: bool) -> Path:
    root = user_templates_dir(cfg)
    d = root / name
    if d.exists():
        raise TemplateError(f"{d} already exists")
    find_template(extends, cfg)  # fail early on a bad parent
    d.mkdir(parents=True)
    meta = {"name": name, "extends": extends, "description": "Describe the look in one line.", "photo": True}
    (d / "template.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (d / "styles.css").write_text(
        f"/* {name}: layered on top of {extends}. Override only what should differ.\n"
        "   Keep it single-column; `templates.py check` rejects multi-column text. */\n"
        ":root { --brand: #1f5aa6; }\n", encoding="utf-8")
    if full:
        for tpl in ("cv.html.j2", "letter.html.j2"):
            shutil.copyfile(BASE_TEMPLATE / tpl, d / tpl)
    return d


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for cmd in ("preview", "check"):
        p = sub.add_parser(cmd)
        p.add_argument("name")
        p.add_argument("--market", choices=("default", "de"))
        p.add_argument("--out", type=Path)
    n = sub.add_parser("new")
    n.add_argument("name")
    n.add_argument("--extends", default="classic")
    n.add_argument("--full", action="store_true", help="also copy the HTML templates to edit markup")
    args = ap.parse_args(argv)
    cfg = cfg_or_none()

    if args.cmd == "list":
        current = (cfg or {}).get("template", "classic")
        for t in all_templates(cfg):
            mark = "*" if t["name"] == current else " "
            print(f"{mark} {t['name']:<14} [{t['source']}] {t['description']}")
        return 0

    if args.cmd == "new":
        if not cfg:
            print("Run setup first; your templates live in the workspace.", file=sys.stderr)
            return 1
        try:
            d = scaffold(args.name, cfg, args.extends, args.full)
        except TemplateError as e:
            print(e, file=sys.stderr)
            return 1
        print(json.dumps({"template_dir": str(d)}, indent=2))
        return 0

    market = args.market or (cfg or {}).get("market", "default")
    base = (Path(cfg["workspace"]).expanduser() / "templates" / "_previews") if cfg else Path.cwd() / "template_previews"
    out = args.out or base / args.name
    try:
        template_chain(args.name, cfg)
    except TemplateError as e:
        print(e, file=sys.stderr)
        return 1
    if args.cmd == "preview":
        print(json.dumps(preview(args.name, cfg, market, out), indent=2))
        return 0
    report = check(args.name, cfg, market, out)
    for e in report["errors"]:
        print(f"ERROR   {e}")
    for w in report["warnings"]:
        print(f"warning {w}")
    for k, v in report.get("metrics", {}).items():
        print(f"metric  {k}: {v}")
    print(json.dumps(report["paths"], indent=2))
    print("PASS" if report["ok"] else f"FAIL ({len(report['errors'])} errors)")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    if sys.argv[1:2] and sys.argv[1] in ("preview", "check"):
        from lib import use_toolchain
        use_toolchain("weasyprint", "jinja2", "pypdf")
    sys.exit(main())
