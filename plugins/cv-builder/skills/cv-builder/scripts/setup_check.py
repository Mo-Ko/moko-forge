#!/usr/bin/env python3
"""Check (and, with --install, fix) the rendering toolchain.

    setup_check.py            report what is missing
    setup_check.py --install  create the venv and install what is missing
    setup_check.py --json     machine-readable state

The toolchain is a private venv at ~/.cv-builder/venv holding WeasyPrint
(HTML to tagged PDF), Jinja2 (templates) and pypdf (reading the PDF back for
the ATS check). WeasyPrint needs the Pango system library.
"""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import CONFIG_PATH, DEFAULT_VENV  # noqa: E402

PIP_PACKAGES = ["weasyprint>=62", "jinja2>=3.1", "pypdf>=4"]
IMPORT_CHECK = "import weasyprint, jinja2, pypdf; print(weasyprint.__version__)"


def pango_hint() -> str:
    system = platform.system()
    if system == "Darwin":
        return "brew install pango"
    if system == "Linux":
        if shutil.which("apt-get"):
            return "sudo apt-get install -y libpango-1.0-0 libpangoft2-1.0-0"
        if shutil.which("dnf"):
            return "sudo dnf install -y pango"
        return "install Pango with your package manager"
    return "see https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#windows"


def check(venv: Path) -> dict:
    py = venv / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")
    state = {"venv": py.exists(), "python": str(py), "packages": False,
             "weasyprint": None, "error": None, "config": CONFIG_PATH.exists()}
    if state["venv"]:
        r = subprocess.run([str(py), "-c", IMPORT_CHECK], capture_output=True, text=True)
        if r.returncode == 0:
            state["packages"] = True
            state["weasyprint"] = r.stdout.strip()
        else:
            # A missing Pango shows up here as an OSError from cffi, not as
            # an ImportError of weasyprint itself.
            state["error"] = (r.stderr.strip().splitlines() or ["unknown"])[-1]
    return state


def report(state: dict) -> list[str]:
    missing = []
    if not state["venv"]:
        missing.append("venv")
        print(f"[missing] toolchain venv ({DEFAULT_VENV})")
    elif not state["packages"]:
        missing.append("packages")
        print(f"[missing] python packages or Pango: {state['error']}")
        if state["error"] and ("pango" in state["error"].lower() or "OSError" in state["error"]):
            print(f"          Pango looks missing. Fix: {pango_hint()}")
    else:
        print(f"[ok] WeasyPrint {state['weasyprint']} in {state['python']}")
    print(f"[{'ok' if state['config'] else 'todo'}] config {CONFIG_PATH}")
    return missing


def install(venv: Path) -> int:
    if not (venv / "bin" / "python").exists() and not (venv / "Scripts" / "python.exe").exists():
        print(f"Creating venv at {venv}")
        venv.parent.mkdir(parents=True, exist_ok=True)
        rc = subprocess.run([sys.executable, "-m", "venv", str(venv)]).returncode
        if rc:
            return rc
    py = venv / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")
    return subprocess.run([str(py), "-m", "pip", "install", "-q", *PIP_PACKAGES]).returncode


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--venv", type=Path, default=DEFAULT_VENV)
    args = ap.parse_args(argv)

    state = check(args.venv)
    if args.json:
        print(json.dumps(state, indent=2))
        return 0 if state["packages"] else 1
    missing = report(state)
    if not missing:
        return 0
    if not args.install:
        print("\nRun with --install to create the venv and install packages "
              f"({', '.join(PIP_PACKAGES)}).")
        return 1
    rc = install(args.venv)
    if rc:
        print("pip install failed; see output above.", file=sys.stderr)
        return rc
    still = report(check(args.venv))
    if still:
        print(f"\nPackages installed but WeasyPrint cannot load. Usually Pango: {pango_hint()}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
