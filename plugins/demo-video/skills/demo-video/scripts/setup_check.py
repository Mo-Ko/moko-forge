#!/usr/bin/env python3
"""
Stage: toolchain check.

Reports what the pipeline needs and what is missing. With --install it installs
the missing pieces, but only ones that come from Homebrew core or first-party
PyPI — nothing obscure, nothing from an unvetted publisher. Everything installs
into an isolated location so a project's own dependencies are never touched.

Run this first on a new machine, and any time a stage complains about a tool.

What each piece is for:
  ffmpeg-full   the only build with libass, so the only one that can burn
                captions. The default Homebrew ffmpeg lacks it and fails at the
                very last step, after a capture run has already been paid for.
  kokoro        local TTS whose per-token timings drive the captions.
  espeak-ng     kokoro's phonemiser backend.
  woff2         decodes a project's webfonts to ttf so libass can use them for
                captions. Chromium reads woff2 directly, so cards do not need it.
  node          runs the browser capture stages.
  puppeteer     the browser driver. Reused from the project when it has one.

Usage:
    setup_check.py                    report only
    setup_check.py --install          install what is missing
    setup_check.py --venv <path>      use a specific toolchain location
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import FFMPEG_CANDIDATES, _has_filters, stamp_fail, stamp_ok, stamp_warn  # noqa: E402

DEFAULT_VENV = Path.home() / ".demo-video" / "venv"
SKILL_ROOT = Path(__file__).resolve().parent.parent

# Only well-established, first-party sources. kokoro is published by the model's
# own author; soundfile and numpy are foundational packages.
PIP_PACKAGES = ["kokoro", "soundfile"]
BREW_PACKAGES = {"ffmpeg-full": "ffmpeg-full", "espeak-ng": "espeak-ng", "woff2": "woff2"}


def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def brew_installed(formula: str) -> bool:
    return subprocess.run(["brew", "list", "--formula", formula],
                          capture_output=True).returncode == 0


def check(venv: Path) -> dict:
    state = {}

    state["macos"] = sys.platform == "darwin"
    state["brew"] = have("brew")
    state["node"] = have("node")

    ffmpeg = next((c for c in FFMPEG_CANDIDATES if Path(c).exists() and _has_filters(c)), None)
    state["ffmpeg_full"] = ffmpeg
    state["espeak"] = have("espeak-ng")
    state["woff2"] = have("woff2_decompress")

    # A browser is only guaranteed if the project being filmed carries
    # puppeteer. When it does not, the skill needs its own copy, and that copy
    # is not shipped: it is 29MB of node_modules plus a Chrome download, which
    # has no business living in a git repository.
    state["puppeteer"] = (SKILL_ROOT / "node_modules" / "puppeteer").is_dir()

    py = venv / "bin" / "python"
    state["venv"] = py.exists()
    state["kokoro"] = False
    if py.exists():
        state["kokoro"] = subprocess.run(
            [str(py), "-c", "import kokoro, soundfile"], capture_output=True).returncode == 0
    return state


def report(state: dict, venv: Path) -> list[str]:
    missing = []
    print("Toolchain:\n")

    if state["macos"]:
        stamp_ok("macOS")
    else:
        stamp_fail("macOS", "this pipeline assumes macOS (Homebrew paths, keg-only ffmpeg-full)")
        missing.append("platform")

    (stamp_ok if state["brew"] else stamp_fail)("homebrew")
    if not state["brew"]:
        missing.append("brew")

    (stamp_ok if state["node"] else stamp_fail)("node", "browser capture stages")
    if not state["node"]:
        missing.append("node")

    if state["ffmpeg_full"]:
        stamp_ok("ffmpeg-full", state["ffmpeg_full"])
    else:
        stamp_fail("ffmpeg-full", "no ffmpeg with libass — captions cannot be burned")
        missing.append("ffmpeg-full")

    (stamp_ok if state["espeak"] else stamp_fail)("espeak-ng", "kokoro phonemiser")
    if not state["espeak"]:
        missing.append("espeak-ng")

    if state["woff2"]:
        stamp_ok("woff2_decompress", "project fonts for captions")
    else:
        stamp_warn("woff2_decompress", "captions will fall back to a system font")
        missing.append("woff2")

    if state["kokoro"]:
        stamp_ok("kokoro", str(venv))
    else:
        stamp_fail("kokoro", f"local TTS not importable from {venv}")
        missing.append("kokoro")

    if state["puppeteer"]:
        stamp_ok("puppeteer", "skill-local fallback browser driver")
    else:
        stamp_warn("puppeteer", "no fallback; only projects that carry puppeteer can be filmed")
        missing.append("puppeteer")

    return missing


def install(missing: list[str], venv: Path) -> int:
    brew_needed = [m for m in missing if m in BREW_PACKAGES]
    if brew_needed:
        if not have("brew"):
            print("error: Homebrew is required to install " + ", ".join(brew_needed))
            return 2
        print(f"\nInstalling via Homebrew: {' '.join(brew_needed)}")
        rc = subprocess.run(["brew", "install", *brew_needed]).returncode
        if rc != 0:
            return rc

    if "kokoro" in missing:
        if not venv.exists():
            print(f"\nCreating toolchain venv at {venv}")
            venv.parent.mkdir(parents=True, exist_ok=True)
            rc = subprocess.run([sys.executable, "-m", "venv", str(venv)]).returncode
            if rc != 0:
                return rc
        pip = venv / "bin" / "pip"
        print(f"Installing {', '.join(PIP_PACKAGES)} (this pulls torch and takes a few minutes)")
        rc = subprocess.run([str(pip), "install", "--upgrade", "pip"], capture_output=True).returncode
        rc = subprocess.run([str(pip), "install", *PIP_PACKAGES]).returncode
        if rc != 0:
            return rc

    if "puppeteer" in missing:
        if not have("npm"):
            print("\nnpm is required to install the fallback browser driver.")
        else:
            print("\nInstalling a skill-local puppeteer (reuses any Chrome already cached)")
            rc = subprocess.run(["npm", "install", "--silent", "puppeteer"],
                                cwd=str(SKILL_ROOT)).returncode
            if rc != 0:
                return rc

    if "node" in missing:
        print("\nnode is missing. Install it yourself rather than through this script:")
        print("  brew install node        (or use your existing version manager)")

    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true", help="install what is missing")
    ap.add_argument("--venv", type=Path, default=DEFAULT_VENV)
    ap.add_argument("--json", action="store_true", help="machine-readable state")
    args = ap.parse_args()

    state = check(args.venv)

    if args.json:
        print(json.dumps({**state, "venv_path": str(args.venv)}, indent=2))
        return 0

    missing = report(state, args.venv)

    if not missing:
        print(f"\nReady. Python: {args.venv / 'bin' / 'python'}")
        return 0

    print(f"\nMissing: {', '.join(missing)}")
    if not args.install:
        print("\nRe-run with --install to fix, or install by hand:")
        for m in missing:
            if m in BREW_PACKAGES:
                print(f"  brew install {BREW_PACKAGES[m]}")
        if "kokoro" in missing:
            print(f"  python3 -m venv {args.venv} && {args.venv}/bin/pip install {' '.join(PIP_PACKAGES)}")
        return 1

    rc = install(missing, args.venv)
    if rc != 0:
        return rc

    print("\nRe-checking:\n")
    still = report(check(args.venv), args.venv)
    return 0 if not still else 1


if __name__ == "__main__":
    sys.exit(main())
