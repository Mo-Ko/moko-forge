#!/usr/bin/env python3
"""
Stage: verification. Run this before telling anyone the video is done.

Measures the finished file against the things that actually decide whether a
demo looks professional, and prints a pass/fail table. Exits non-zero if a
must-pass check fails, so "done" is a measurement rather than an impression.

The checks, and why each is here:

  container       1920x1080 H.264 yuv420p at the target fps. yuv420p matters
                  because JPEG-sourced pipelines drift to full-range yuvj420p,
                  which shifts levels on players that honour the tag.
  faststart       moov atom before mdat, so the file streams instead of
                  requiring a full download before playback.
  loudness        integrated LUFS within tolerance of the target. Raw TTS is
                  inconsistent; -16 LUFS is the web/streaming convention and is
                  what makes the video sit correctly next to other content.
  captions        a soft subtitle track is present. Burned captions serve
                  autoplay; the soft track serves accessibility and search.
  dead air        spans of byte-identical frames. This is the single clearest
                  amateur/professional tell in a screencast. Measured at high
                  sensitivity so that small motion (a drifting cursor) counts as
                  alive, and only genuinely frozen frames are reported.
  language        em dashes and the vocabulary that reads as machine-drafted, in
                  every caption the viewer will see, scanned against the plan's
                  configured language. Beats recorded in the user's own voice
                  are exempt; an unrecognised language warns instead of
                  scanning silently. Cheap to check, and the kind of thing
                  nobody notices until someone does.
  card determinism  when cards.mjs recorded cards/hashes.json, re-hashes those
                  frame files on disk and compares. Catches a Chrome update
                  that silently regresses the frame-0 capture workaround
                  between the card render and the final build. Skipped, not
                  failed, on an older workspace that predates hashes.json.

Usage: verify.py --plan demo.json --workspace <dir> [--target-lufs -16] [--strict]
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (  # noqa: E402
    Workspace, base_parser, duration_of, ffprobe_for, find_ffmpeg, load_plan,
    require_plan_workspace, resolve_config, stamp_fail, stamp_ok, stamp_skip, stamp_warn,
)

# Vocabulary that reads as machine-drafted to a technical audience, per
# narration language. Keyed by the same `language` config value narrate.py
# already resolves (see lib.CONFIG_DEFAULTS), so a scan in an unknown
# language returns no hits rather than false-flagging on English tells —
# tells_known() lets the caller decide whether that silence is meaningful.
TELLS: dict[str, list[str]] = {
    "en": [
        "delve", "seamless", "leverage", "robust", "elevate", "unlock",
        "harness", "testament", "in today's", "dive into",
    ],
    "de": [
        "nahtlos", "revolutionär", "entfesseln", "eintauchen",
        "leistungsstark", "bahnbrechend", "meistern",
    ],
}

# Punctuation tells that read as machine-drafted regardless of language.
# The em dash is the loudest single tell of the whole scan.
DASH_TELLS = {"—": "em dash", "–": "en dash"}

# The "not just X, but Y" cadence, and its idiomatic equivalent per language.
# German needs both halves present — "nicht nur" alone is common, ordinary
# German and would false-flag on its own.
CONTRAST_PHRASE: dict[str, tuple[tuple[str, ...], str]] = {
    "en": (("not just",), "'not just X, but Y'"),
    "de": (("nicht nur", "sondern auch"), "'nicht nur ... sondern auch'"),
}


def tells_known(language: str) -> bool:
    return language in TELLS


DEAD_AIR_LIMIT = 1.6      # seconds; a reading hold is fine, a stall is not
FREEZE_SENSITIVITY = "-80dB"


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.warnings: list[str] = []

    def check(self, ok: bool, label: str, detail: str = "", fatal: bool = True) -> None:
        if ok:
            stamp_ok(label, detail)
        elif fatal:
            stamp_fail(label, detail)
            self.failures.append(label)
        else:
            stamp_warn(label, detail)
            self.warnings.append(label)


def probe_streams(video: Path, ffprobe: str) -> dict:
    out = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
        capture_output=True, text=True,
    ).stdout
    return json.loads(out) if out.strip() else {}


def integrated_lufs(video: Path, ffmpeg: str) -> float | None:
    proc = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(video),
         "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    for line in reversed(proc.stderr.splitlines()):
        if "I:" in line and "LUFS" in line:
            try:
                return float(line.split("I:")[1].split("LUFS")[0].strip())
            except (IndexError, ValueError):
                return None
    return None


def freeze_spans(video: Path, ffmpeg: str) -> list[tuple[float, float]]:
    proc = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(video),
         "-vf", f"freezedetect=n={FREEZE_SENSITIVITY}:d={DEAD_AIR_LIMIT}", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    starts, spans = [], []
    for line in proc.stderr.splitlines():
        if "freeze_start" in line:
            starts.append(float(line.rsplit(":", 1)[1]))
        elif "freeze_duration" in line and starts:
            spans.append((starts.pop(0), float(line.rsplit(":", 1)[1])))
    return spans


def scan_language(texts: dict[str, str], language: str = "en") -> list[str]:
    words = TELLS.get(language, [])
    phrase_parts, phrase_label = CONTRAST_PHRASE.get(language, ((), ""))
    hits = []
    for where, text in texts.items():
        low = text.lower()
        for char, label in DASH_TELLS.items():
            if char in text:
                hits.append(f"{where}: {label}")
        for token in words:
            if token in low:
                hits.append(f"{where}: '{token}'")
        if phrase_parts and all(part in low for part in phrase_parts):
            hits.append(f"{where}: {phrase_label}")
    return hits


def beat_timing_source(ws: Workspace, beat_id: str) -> str | None:
    """The "source" field of a beat's timing JSON, or None if it can't be read.

    "recorded" means the user's own voice (Task 6); the tell scan is a check
    against machine-drafted prose and has nothing to say about someone's own
    words, so those beats are excluded before the scan ever sees them.
    """
    path = ws.timings / f"{beat_id}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError:
        return None
    return data.get("source") if isinstance(data, dict) else None


def faststart(video: Path, ffprobe: str) -> bool:
    proc = subprocess.run([ffprobe, "-v", "trace", "-i", str(video)],
                          capture_output=True, text=True)
    for line in proc.stderr.splitlines():
        if "type:'moov'" in line:
            return True
        if "type:'mdat'" in line:
            return False
    return False


def check_card_determinism(ws: Workspace, report: Report) -> None:
    """Re-hash the frame files cards.mjs sampled and compare to what it recorded.

    hashes.json is written by cards.mjs alongside the frame sequences; its
    absence just means the workspace predates that change, not that anything
    is wrong, so it is reported as skipped rather than failed.
    """
    hashes_path = ws.cards / "hashes.json"
    if not hashes_path.exists():
        stamp_skip("card determinism", "no cards/hashes.json — older workspace, skipping")
        return

    try:
        hashes = json.loads(hashes_path.read_text())
    except json.JSONDecodeError as exc:
        report.check(False, "card determinism", f"hashes.json is not valid JSON — {exc}")
        return

    mismatches = []
    for kind, samples in hashes.items():
        for position, entry in samples.items():
            frame = ws.cards / kind / entry["file"]
            if not frame.exists():
                mismatches.append(f"{kind} {position} ({entry['file']}) missing on disk")
                continue
            actual = hashlib.sha256(frame.read_bytes()).hexdigest()
            if actual != entry["sha256"]:
                mismatches.append(f"{kind} {position} ({entry['file']}) hash mismatch")

    report.check(not mismatches, "card determinism",
                 "; ".join(mismatches) if mismatches
                 else f"{len(hashes)} card(s), frames match recorded hashes")


def main() -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--target-lufs", type=float, default=None,
                     help="override the configured target (plan > config > -16.0)")
    ap.add_argument("--tolerance", type=float, default=1.0)
    ap.add_argument("--strict", action="store_true",
                    help="treat dead air and language tells as failures too")
    args = ap.parse_args()
    require_plan_workspace(args)

    ffmpeg = find_ffmpeg()
    ffprobe = ffprobe_for(ffmpeg)
    plan = load_plan(args.plan)
    ws = Workspace(args.workspace)

    video = ws.out / "demo.mp4"
    if not video.exists():
        return int(print(f"error: no video at {video}. Run build.py first.") or 2)

    cfg = resolve_config(plan)
    want_fps = cfg["fps"]
    target_lufs = args.target_lufs if args.target_lufs is not None else cfg["targetLufs"]
    report = Report()

    print(f"Verifying {video}\n")

    info = probe_streams(video, ffprobe)
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    subs = [s for s in streams if s.get("codec_type") == "subtitle"]

    dur = duration_of(video, ffmpeg)
    size_mb = video.stat().st_size / 1_048_576

    vp = plan.get("config", {}).get("viewport", {})  # not a covered config key
    want_w, want_h = vp.get("width", 1920), vp.get("height", 1080)
    report.check(v.get("codec_name") == "h264" and v.get("width") == want_w and v.get("height") == want_h,
                 "container", f"{v.get('codec_name')} {v.get('width')}x{v.get('height')}")
    report.check(v.get("pix_fmt") == "yuv420p", "pixel format",
                 f"{v.get('pix_fmt')} (yuvj420p shifts levels on some players)")
    actual_fps = v.get("r_frame_rate", "0/1")
    report.check(actual_fps == f"{want_fps}/1", "frame rate", actual_fps)
    report.check(a is not None, "audio track", a.get("codec_name") if a else "none")
    report.check(faststart(video, ffprobe), "faststart", "moov before mdat")
    report.check(bool(subs), "soft subtitles",
                 subs[0].get("codec_name") if subs else "none — accessibility and search suffer",
                 fatal=False)
    check_card_determinism(ws, report)

    lufs = integrated_lufs(video, ffmpeg)
    if lufs is None:
        report.check(False, "loudness", "could not measure", fatal=False)
    else:
        report.check(abs(lufs - target_lufs) <= args.tolerance,
                     "loudness", f"{lufs:.1f} LUFS (target {target_lufs:g} ±{args.tolerance:g})")

    spans = freeze_spans(video, ffmpeg)
    if spans:
        worst = max(s[1] for s in spans)
        detail = f"{len(spans)} span(s) over {DEAD_AIR_LIMIT}s, longest {worst:.1f}s at {spans[0][0]:.1f}s"
        report.check(False, "dead air", detail, fatal=args.strict)
    else:
        report.check(True, "dead air", f"no spans over {DEAD_AIR_LIMIT}s")

    texts = {
        f"beat {b['id']}": b["narration"]
        for b in plan["beats"]
        if beat_timing_source(ws, b["id"]) != "recorded"
    }
    for kind, card in (plan.get("cards") or {}).items():
        if kind == "theme" or not isinstance(card, dict):
            continue
        for field in ("headline", "quiet", "sub"):
            if card.get(field):
                texts[f"card {kind}.{field}"] = card[field]

    language = cfg["language"]
    if not tells_known(language):
        report.check(False, "language",
                     f"no tell list for '{language}' — scan skipped", fatal=False)
    else:
        hits = scan_language(texts, language)
        report.check(not hits, "language",
                     "; ".join(hits[:4]) + (f" (+{len(hits)-4} more)" if len(hits) > 4 else "")
                     if hits else "no em dashes or machine-drafted vocabulary",
                     fatal=args.strict)

    print(f"\n  {dur:.1f}s · {size_mb:.1f} MB · {len(plan['beats'])} beats")

    if report.failures:
        print(f"\n\033[31m{len(report.failures)} check(s) failed:\033[0m {', '.join(report.failures)}")
        return 1
    if report.warnings:
        print(f"\n\033[33mPassed with {len(report.warnings)} warning(s):\033[0m {', '.join(report.warnings)}")
        return 0
    print("\n\033[32mAll checks passed.\033[0m")
    return 0


if __name__ == "__main__":
    sys.exit(main())
