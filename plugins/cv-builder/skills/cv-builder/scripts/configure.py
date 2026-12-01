#!/usr/bin/env python3
"""Write the cv-builder config and create the workspace.

Claude asks the setup questions (references/setup.md) and passes the answers
here; this script never prompts, so it behaves the same in every session.

    configure.py --workspace ~/job-hunt --market de [--photo ~/me.jpg]
    configure.py --show
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (CONFIG_PATH, DEFAULT_TEMPLATE, MARKETS, ConfigMissing, TemplateError,  # noqa: E402
                 find_template, load_config, save_config)
from tracker import ensure_tracker  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", type=Path)
    ap.add_argument("--market", choices=MARKETS)
    ap.add_argument("--photo", help="path to a portrait, or 'none'")
    ap.add_argument("--city", help="city for the letter's date line, e.g. München")
    ap.add_argument("--template", help="default CV template (see templates.py list)")
    ap.add_argument("--show", action="store_true", help="print the current config and exit")
    args = ap.parse_args(argv)

    if args.show:
        try:
            print(json.dumps(load_config(), indent=2, ensure_ascii=False))
            return 0
        except ConfigMissing as e:
            print(e, file=sys.stderr)
            return 1

    try:
        cfg = load_config()
    except ConfigMissing:
        cfg = {}

    if args.workspace is None and "workspace" not in cfg:
        ap.error("--workspace is required on first setup")
    if args.workspace is not None:
        cfg["workspace"] = str(args.workspace.expanduser().resolve())
    cfg["market"] = args.market or cfg.get("market", "default")
    if args.city is not None:
        cfg["city"] = args.city
    if args.template is not None:
        try:
            find_template(args.template, cfg)
        except TemplateError as e:
            print(e, file=sys.stderr)
            return 1
        cfg["template"] = args.template
    cfg.setdefault("template", DEFAULT_TEMPLATE)

    ws = Path(cfg["workspace"])
    (ws / "profile").mkdir(parents=True, exist_ok=True)
    (ws / "applications").mkdir(parents=True, exist_ok=True)
    (ws / "templates").mkdir(parents=True, exist_ok=True)

    if args.photo is not None:
        if args.photo.lower() == "none":
            cfg["photo"] = None
        else:
            src = Path(args.photo).expanduser()
            if not src.is_file():
                print(f"Photo not found: {src}", file=sys.stderr)
                return 1
            # Copy into the workspace so the config never depends on a file
            # the user might move or delete later.
            dest = ws / "profile" / f"photo{src.suffix.lower()}"
            shutil.copyfile(src, dest)
            cfg["photo"] = str(dest)
    cfg.setdefault("photo", None)

    save_config(cfg)
    ensure_tracker(ws / "applications.csv")
    print(f"Config written to {CONFIG_PATH}")
    print(json.dumps(cfg, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
