"""
Shared plumbing for the demo-video pipeline.

Every stage takes the same two arguments: a plan file and a workspace. Keeping
that contract in one place means a stage can be re-run on its own without
reconstructing state, which is what makes a bad beat cost one re-render instead
of a whole video.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Two ffmpeg builds commonly coexist on macOS. The default Homebrew one is built
# without libass/freetype, so it cannot draw text or burn subtitles — and it
# fails only at the caption step, long after you have paid for a capture run.
# ffmpeg-full is keg-only, meaning deliberately absent from PATH, so a bare
# `ffmpeg` silently resolves to the wrong binary. Always resolve explicitly.
FFMPEG_CANDIDATES = [
    "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg",
    "/usr/local/opt/ffmpeg-full/bin/ffmpeg",
]

REQUIRED_FILTERS = ("subtitles", "zoompan", "xfade", "loudnorm")


def find_ffmpeg(strict: bool = True) -> str:
    """Return an ffmpeg that can actually render text, or explain what is wrong."""
    for candidate in FFMPEG_CANDIDATES:
        if Path(candidate).exists() and _has_filters(candidate):
            return candidate

    fallback = shutil.which("ffmpeg")
    if fallback and _has_filters(fallback):
        return fallback

    if not strict:
        return fallback or "ffmpeg"

    sys.exit(
        "error: no ffmpeg with subtitle support found.\n"
        "       The default Homebrew ffmpeg is built without libass and cannot burn captions.\n"
        "       Install the full build:  brew install ffmpeg-full"
    )


def _has_filters(binary: str) -> bool:
    try:
        out = subprocess.run(
            [binary, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return all(f" {name} " in out for name in REQUIRED_FILTERS)


def ffprobe_for(ffmpeg: str) -> str:
    probe = Path(ffmpeg).with_name("ffprobe")
    return str(probe) if probe.exists() else "ffprobe"


def duration_of(path: Path, ffmpeg: str) -> float:
    out = subprocess.run(
        [ffprobe_for(ffmpeg), "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    ).stdout.strip()
    # Some locales emit a decimal comma; normalise rather than crash on float().
    return float(out.replace(",", ".")) if out else 0.0


def run(cmd: list[str], what: str = "command") -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit(f"{what} failed:\n  {' '.join(cmd[:12])} …\n{proc.stderr[-1500:]}")


class Workspace:
    """Everything a run produces, kept outside the repo being filmed.

    The repo is never written to. That keeps the harness honest — it cannot
    accidentally modify the thing it is documenting — and means a demo can be
    made of a repo you only have read access to.
    """

    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()

    def dir(self, *parts: str) -> Path:
        path = self.root.joinpath(*parts)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def file(self, *parts: str) -> Path:
        path = self.root.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def audio(self) -> Path: return self.dir("audio")
    @property
    def timings(self) -> Path: return self.dir("timings")
    @property
    def captions(self) -> Path: return self.dir("captions")
    @property
    def clips(self) -> Path: return self.dir("clips")
    @property
    def cards(self) -> Path: return self.dir("cards")
    @property
    def roi(self) -> Path: return self.dir("roi")
    @property
    def out(self) -> Path: return self.dir("out")


def load_plan(path: Path) -> dict:
    try:
        plan = json.loads(Path(path).read_text())
    except FileNotFoundError:
        sys.exit(f"error: no plan at {path}. Write the plan before running this stage.")
    except json.JSONDecodeError as exc:
        sys.exit(f"error: plan at {path} is not valid JSON — {exc}")

    if not plan.get("beats"):
        sys.exit("error: plan has no beats.")
    return plan


def beats_of(plan: dict, only: str | None = None, include_optional: bool = False) -> list[dict]:
    beats = plan["beats"]
    if only:
        picked = [b for b in beats if b["id"] == only]
        if not picked:
            sys.exit(f"error: no beat with id {only!r}. Have: {', '.join(b['id'] for b in beats)}")
        return picked
    if not include_optional:
        beats = [b for b in beats if not b.get("optional")]
    return beats


def base_parser(description: str) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--plan", required=True, type=Path, help="path to demo.json")
    ap.add_argument("--workspace", required=True, type=Path, help="where outputs are written")
    ap.add_argument("--beat", help="restrict to a single beat id")
    return ap


def stamp_ok(label: str, detail: str = "") -> None:
    print(f"  \033[32m✓\033[0m {label}{('  ' + detail) if detail else ''}")


def stamp_warn(label: str, detail: str = "") -> None:
    print(f"  \033[33m!\033[0m {label}{('  ' + detail) if detail else ''}")


def stamp_fail(label: str, detail: str = "") -> None:
    print(f"  \033[31m✗\033[0m {label}{('  ' + detail) if detail else ''}")


def stamp_skip(label: str, detail: str = "") -> None:
    print(f"  \033[36m·\033[0m {label}{('  ' + detail) if detail else ''}")
