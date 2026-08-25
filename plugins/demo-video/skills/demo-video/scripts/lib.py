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

# Built-in defaults for every config key a plan or the user config file can
# set. `crossfade` defaults to None rather than a number: unset means each
# transition picks its own length (see build.py's TRANSITION_SECONDS), and a
# numeric default here would silently pin every cut to one duration. `langCode`
# is similarly None — narrate.py derives it from the voice when unset. `language`
# is the human-facing setting (en, de, etc.), while `langCode` stays the Kokoro-internal a/b knob.
# `narrationSource` ("tts" or "recorded") follows the same beat > plan config >
# user config > default precedence as everything else here; narrate.py reads
# it per beat via narration_source(), falling back to this resolved value.
# Identity (name, site) is deliberately absent: it is asked per run, not configured.
# `motion` ("off" or "drift") is whether filmed beats with no ROI zoom get a slow
# Ken Burns push instead of sitting fully static; "off" keeps existing plans
# rendering byte-for-byte as before, and pitch plans opt in.
CONFIG_DEFAULTS: dict = {
    "voice": "bm_george",
    "langCode": None,
    "language": "en",
    "narrationSource": "tts",
    "speed": 1.0,
    "captionStyle": {},
    "crossfade": None,
    "fps": 30,
    "deviceScaleFactor": 2,
    "targetLufs": -16.0,
    "deliverables": {},
    "motion": "off",
}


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


def config_path() -> Path:
    """~/.config/demo-video/config.json, honouring XDG_CONFIG_HOME."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "demo-video" / "config.json"


def load_user_config() -> dict:
    path = config_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        sys.exit(f"error: config at {path} is not valid JSON — {exc}")


def resolve_config(plan: dict) -> dict:
    """Merge precedence: plan['config'] > user config file > built-in default.

    Implemented once and used by every stage — a per-script ad hoc merge is
    how one stage quietly drifts from another's idea of a default. Dict-valued
    keys (captionStyle, deliverables) merge key-by-key, same as a plan's
    config has always merged onto DEFAULT_STYLE; scalar keys take the
    highest-precedence layer that actually set one.
    """
    user_cfg = load_user_config()
    plan_cfg = plan.get("config") or {}
    resolved: dict = {}
    for key, default in CONFIG_DEFAULTS.items():
        layers = [default, user_cfg.get(key), plan_cfg.get(key)]
        if isinstance(default, dict):
            merged: dict = {}
            for layer in layers:
                if isinstance(layer, dict):
                    merged.update(layer)
            resolved[key] = merged
        else:
            value = default
            for layer in layers[1:]:
                if layer is not None:
                    value = layer
            resolved[key] = value
    return resolved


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
    """--plan/--workspace are optional here so a handful of standalone flags
    (narrate.py's --voices/--voices-available/--install-voice,
    record_voice.py's --list-devices) can run without either. Every stage
    that actually needs them must call require_plan_workspace(args) itself
    before touching args.plan or args.workspace — see that function.
    """
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--plan", type=Path, help="path to demo.json")
    ap.add_argument("--workspace", type=Path, help="where outputs are written")
    ap.add_argument("--beat", help="restrict to a single beat id")
    return ap


def require_plan_workspace(args: argparse.Namespace) -> None:
    """Fail with one clear line when --plan/--workspace are missing.

    base_parser() stopped marking these required=True so a few flags could
    run standalone (see its docstring). Every other code path still needs
    both, and must call this before load_plan(args.plan) or
    Workspace(args.workspace) — otherwise a missing flag surfaces as a
    confusing TypeError/AttributeError deep inside those instead of here.
    """
    missing = [name for name, value in
               (("--plan", args.plan), ("--workspace", args.workspace))
               if value is None]
    if missing:
        sys.exit(f"error: {' and '.join(missing)} required for this command")


def stamp_ok(label: str, detail: str = "") -> None:
    print(f"  \033[32m✓\033[0m {label}{('  ' + detail) if detail else ''}")


def stamp_warn(label: str, detail: str = "") -> None:
    print(f"  \033[33m!\033[0m {label}{('  ' + detail) if detail else ''}")


def stamp_fail(label: str, detail: str = "") -> None:
    print(f"  \033[31m✗\033[0m {label}{('  ' + detail) if detail else ''}")


def stamp_skip(label: str, detail: str = "") -> None:
    print(f"  \033[36m·\033[0m {label}{('  ' + detail) if detail else ''}")
