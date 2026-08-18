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
PIP_PACKAGES = ["kokoro", "soundfile", "openai-whisper", "piper-tts"]
BREW_PACKAGES = {"ffmpeg-full": "ffmpeg-full", "espeak-ng": "espeak-ng", "woff2": "woff2"}

# Distro package names for the same tools. A stock distro ffmpeg is built with
# libass already (unlike Homebrew's default), so Linux installs plain "ffmpeg"
# rather than a "-full" variant — the check step still verifies the binary can
# actually burn captions rather than trusting the package name.
LINUX_PACKAGES = {
    "apt": {"ffmpeg": "ffmpeg", "espeak-ng": "espeak-ng", "woff2": "woff2"},
    "dnf": {"ffmpeg": "ffmpeg", "espeak-ng": "espeak-ng", "woff2": "woff2-tools"},
}


def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def brew_installed(formula: str) -> bool:
    return subprocess.run(["brew", "list", "--formula", formula],
                          capture_output=True).returncode == 0


def platform_kind() -> str:
    """darwin, linux, or windows — the three the pipeline knows about.

    Read live rather than cached at import time so a test can monkeypatch
    sys.platform and exercise each branch without a second machine.
    """
    p = sys.platform
    if p == "darwin":
        return "darwin"
    if p.startswith("linux"):
        return "linux"
    return "windows"  # win32, cygwin, msys — none of them supported today


def linux_pkg_manager() -> str | None:
    if have("apt-get") or have("apt"):
        return "apt"
    if have("dnf"):
        return "dnf"
    return None


def check(venv: Path) -> dict:
    state = {}
    kind = platform_kind()
    state["macos"] = kind == "darwin"

    if kind == "windows":
        # Nothing below is meaningful on an unsupported platform; report()
        # explains why rather than walking through per-tool probes. Kept out
        # of the dict entirely rather than stamped false, so --json stays the
        # same shape it always was on the platforms that are supported.
        return state

    if kind == "darwin":
        state["brew"] = have("brew")
    else:
        state["pkg_manager"] = linux_pkg_manager()

    state["node"] = have("node")

    if kind == "darwin":
        ffmpeg = next((c for c in FFMPEG_CANDIDATES if Path(c).exists() and _has_filters(c)), None)
        state["ffmpeg_full"] = ffmpeg
    else:
        candidate = shutil.which("ffmpeg")
        state["ffmpeg_full"] = candidate if candidate and _has_filters(candidate) else None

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
    state["whisper"] = False
    state["piper"] = False
    if state["venv"]:
        state["whisper"] = subprocess.run(
            [str(py), "-c", "import whisper"], capture_output=True).returncode == 0
        state["piper"] = subprocess.run(
            [str(py), "-c", "import piper"], capture_output=True).returncode == 0
    return state


def report_windows() -> list[str]:
    stamp_fail("Windows", "this pipeline has not been ported")
    print()
    print("Not attempting installs. A Windows port would need:")
    print("  - ffmpeg with libass, resolved by capability the way macOS/Linux do")
    print("    (a winget/choco package, not assumed — same keg-path trap as Homebrew)")
    print("  - espeak-ng and woff2 tools available on PATH the same way")
    print("  - a venv layout of Scripts\\python.exe rather than bin/python")
    print("  - install() writing to that layout instead of assuming POSIX paths")
    return ["platform"]


def report(state: dict, venv: Path) -> list[str]:
    missing = []
    print("Toolchain:\n")

    if platform_kind() == "windows":
        return report_windows()

    if state["macos"]:
        stamp_ok("macOS")
    elif state["pkg_manager"]:
        stamp_ok(f"Linux ({state['pkg_manager']})")
    else:
        stamp_fail("Linux", "no apt or dnf found on PATH — install packages by hand")
        missing.append("pkg_manager")

    if state["macos"]:
        (stamp_ok if state["brew"] else stamp_fail)("homebrew")
        if not state["brew"]:
            missing.append("brew")

    (stamp_ok if state["node"] else stamp_fail)("node", "browser capture stages")
    if not state["node"]:
        missing.append("node")

    # A stock distro ffmpeg is usually built with libass already, so Linux
    # checks the binary's own capabilities rather than assuming a keg-only
    # "-full" package the way Homebrew requires.
    ffmpeg_name = "ffmpeg-full" if state["macos"] else "ffmpeg"
    if state["ffmpeg_full"]:
        stamp_ok(ffmpeg_name, state["ffmpeg_full"])
    else:
        stamp_fail(ffmpeg_name, "no ffmpeg with libass — captions cannot be burned")
        missing.append(ffmpeg_name)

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

    if state["whisper"]:
        stamp_ok("whisper", str(venv))
    else:
        stamp_fail("whisper", "word timings for recorded and Piper narration")
        missing.append("whisper")

    if state["piper"]:
        stamp_ok("piper", "non-English narration")
    else:
        stamp_warn("piper", "required only for non-English narration; German voices install with `python -m piper.download_voices de_DE-thorsten-high --data-dir ~/.demo-video/piper`")
        missing.append("piper")

    if state["puppeteer"]:
        stamp_ok("puppeteer", "skill-local fallback browser driver")
    else:
        stamp_warn("puppeteer", "no fallback; only projects that carry puppeteer can be filmed")
        missing.append("puppeteer")

    return missing


def install(missing: list[str], venv: Path, state: dict) -> int:
    kind = platform_kind()

    if kind == "darwin":
        brew_needed = [m for m in missing if m in BREW_PACKAGES]
        if brew_needed:
            if not have("brew"):
                print("error: Homebrew is required to install " + ", ".join(brew_needed))
                return 2
            print(f"\nInstalling via Homebrew: {' '.join(brew_needed)}")
            rc = subprocess.run(["brew", "install", *brew_needed]).returncode
            if rc != 0:
                return rc

    elif kind == "linux":
        pkg_manager = state.get("pkg_manager")
        pkg_map = LINUX_PACKAGES.get(pkg_manager, {})
        pkg_needed = [m for m in missing if m in pkg_map]
        if pkg_needed:
            if not pkg_manager:
                print("error: no apt or dnf found — install by hand: " + ", ".join(pkg_needed))
                return 2
            install_cmd = (["sudo", "apt-get", "install", "-y"] if pkg_manager == "apt"
                           else ["sudo", "dnf", "install", "-y"])
            print(f"\nInstalling via {pkg_manager}: {' '.join(pkg_needed)}")
            rc = subprocess.run([*install_cmd, *(pkg_map[m] for m in pkg_needed)]).returncode
            if rc != 0:
                return rc

    if any(m in missing for m in ("kokoro", "whisper", "piper")):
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
        py = venv / "bin" / "python"
        try:
            subprocess.run([str(py), "-c",
                            "import tts_piper; tts_piper.ensure_espeak_data()"],
                           cwd=str(SKILL_ROOT / "scripts"), check=True)
        except subprocess.CalledProcessError:
            stamp_warn("espeak-ng-data",
                      f"symlink step failed — run manually: {py} -c "
                      f"\"import tts_piper; tts_piper.ensure_espeak_data()\"")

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
        if kind == "linux":
            pm = state.get("pkg_manager")
            if pm == "apt":
                print("  sudo apt-get install nodejs npm   (or use your existing version manager)")
            elif pm == "dnf":
                print("  sudo dnf install nodejs npm       (or use your existing version manager)")
            else:
                print("  install node from your distro's package manager or a version manager")
        else:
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

    if platform_kind() == "windows":
        return 1  # report_windows already said everything there is to say

    if not missing:
        print(f"\nReady. Python: {args.venv / 'bin' / 'python'}")
        return 0

    print(f"\nMissing: {', '.join(missing)}")
    if not args.install:
        print("\nRe-run with --install to fix, or install by hand:")
        if state["macos"]:
            for m in missing:
                if m in BREW_PACKAGES:
                    print(f"  brew install {BREW_PACKAGES[m]}")
        else:
            pkg_manager = state.get("pkg_manager")
            pkg_map = LINUX_PACKAGES.get(pkg_manager, {})
            install_word = "apt-get" if pkg_manager == "apt" else "dnf"
            for m in missing:
                if m in pkg_map:
                    print(f"  sudo {install_word} install {pkg_map[m]}")
        if any(m in missing for m in ("kokoro", "whisper", "piper")):
            print(f"  python3 -m venv {args.venv} && {args.venv}/bin/pip install {' '.join(PIP_PACKAGES)}")
        return 1

    rc = install(missing, args.venv, state)
    if rc != 0:
        return rc

    print("\nRe-checking:\n")
    still = report(check(args.venv), args.venv)
    return 0 if not still else 1


if __name__ == "__main__":
    sys.exit(main())
