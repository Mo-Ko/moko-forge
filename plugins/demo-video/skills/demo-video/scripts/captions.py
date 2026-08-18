#!/usr/bin/env python3
"""
Stage: captions.

Turns each beat's token timings into a styled ASS subtitle file plus an SRT,
writing <workspace>/captions/<id>.{ass,srt} and, once the cut exists,
<workspace>/out/captions.srt for the whole video.

Per-beat rather than one global file: beats are concatenated with crossfades, so
a beat's position in the finished cut is not known until assembly. Burning each
beat's captions before concatenation means the caption timeline is always the
beat's own, starting at zero, and cannot drift from the audio it describes.

Fonts: libass resolves families through fontconfig, and a project's webfonts are
usually npm packages it has never heard of. build.py therefore passes a fontsdir
holding fonts extracted from the project itself, so captions are set in the
product's real typeface rather than a fallback sans. When no project font can be
found the style falls back to a system family, which is fine but worth knowing.

Usage:
    captions.py --plan demo.json --workspace <dir> [--karaoke]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import Workspace, base_parser, load_plan, require_plan_workspace, resolve_config  # noqa: E402

# Default palette: warm off-white on a dark scrim reads on both light and dark
# UIs, which matters because we cannot know what the recorded app looks like.
DEFAULT_STYLE = {
    "font": "Inter",
    "size": 46,
    "text": "&H00F6F9FA",
    "dim": "&H00A09890",
    "scrim": "&H30140F0C",
    "marginV": 84,
}

MAX_CHARS = 46      # wider than this and a line starts to skim badly
MAX_WORDS = 7
TAIL = 0.28         # hold a line briefly after its last word
PUNCT = {".", ",", "!", "?", ";", ":", "…"}


def ass_time(s: float) -> str:
    s = max(0.0, s)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{sec:05.2f}"


def srt_time(s: float) -> str:
    s = max(0.0, s)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{sec:06.3f}".replace(".", ",")


def merge_punctuation(tokens: list[dict]) -> list[dict]:
    """Attach trailing punctuation to the preceding word.

    TTS emits "." and "," as their own timed tokens; left alone a caption line
    can wrap onto a lone comma.
    """
    merged: list[dict] = []
    for tok in tokens:
        if tok["text"] in PUNCT and merged:
            merged[-1] = {"text": merged[-1]["text"] + tok["text"],
                          "start": merged[-1]["start"], "end": tok["end"]}
        else:
            merged.append(dict(tok))
    return merged


def group_lines(tokens: list[dict]) -> list[list[dict]]:
    lines, current = [], []
    for tok in tokens:
        current.append(tok)
        width = sum(len(t["text"]) + 1 for t in current) - 1
        if tok["text"][-1:] in PUNCT or width >= MAX_CHARS or len(current) >= MAX_WORDS:
            lines.append(current)
            current = []
    if current:
        lines.append(current)
    return lines


def ass_header(style: dict, karaoke: bool) -> str:
    secondary = style["dim"] if karaoke else style["text"]
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {style.get("_vw", 1920)}
PlayResY: {style.get("_vh", 1080)}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{style['font']},{style['size']},{style['text']},{secondary},{style['scrim']},{style['scrim']},0,0,0,0,100,100,0.4,0,3,14,0,2,{round(style.get('_vw', 1920) * 0.125)},{round(style.get('_vw', 1920) * 0.125)},{style['marginV']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def line_text(line: list[dict], karaoke: bool) -> str:
    if not karaoke:
        return " ".join(t["text"] for t in line)
    return " ".join(
        f"{{\\k{max(1, round((t['end'] - t['start']) * 100))}}}{t['text']}" for t in line
    )


def build_beat(bid: str, ws: Workspace, style: dict, karaoke: bool) -> list[dict]:
    payload = json.loads((ws.timings / f"{bid}.json").read_text())
    tokens = merge_punctuation(payload["tokens"])
    if not tokens:
        return []

    duration = payload["duration"]
    lines = group_lines(tokens)
    events, cues = [], []
    for i, line in enumerate(lines):
        start = line[0]["start"]
        # Run each line up to the next so captions never flash a gap mid-sentence.
        end = lines[i + 1][0]["start"] if i + 1 < len(lines) else min(line[-1]["end"] + TAIL, duration)
        events.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Caption,,0,0,0,,{line_text(line, karaoke)}")
        cues.append({"start": start, "end": end, "text": " ".join(t["text"] for t in line)})

    (ws.captions / f"{bid}.ass").write_text(ass_header(style, karaoke) + "\n".join(events) + "\n")
    (ws.captions / f"{bid}.srt").write_text("\n".join(
        f"{i}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}\n"
        for i, c in enumerate(cues, 1)
    ))
    print(f"  {bid:16} {len(cues):2d} cues  {duration:5.2f}s")
    return cues


def main() -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--karaoke", action="store_true",
                    help="per-word highlight; off by default as it reads busier "
                         "than most product design languages want")
    args = ap.parse_args()
    require_plan_workspace(args)

    plan = load_plan(args.plan)
    ws = Workspace(args.workspace)
    cfg = resolve_config(plan)
    style = {**DEFAULT_STYLE, **cfg["captionStyle"]}
    # Caption geometry follows the frame: PlayRes must match the video or every
    # size and margin lands scaled, and line length must shrink as fonts grow.
    vp = plan.get("config", {}).get("viewport", {})
    style["_vw"], style["_vh"] = vp.get("width", 1920), vp.get("height", 1080)
    global MAX_CHARS, MAX_WORDS
    MAX_CHARS = style.get("maxChars", MAX_CHARS)
    MAX_WORDS = style.get("maxWords", MAX_WORDS)

    beats = plan["beats"]
    missing = [b["id"] for b in beats if not (ws.timings / f"{b['id']}.json").exists()]
    if missing:
        return int(print(f"error: no timings for {', '.join(missing)} — run narrate.py first") or 2)

    print(f"Captions for {len(beats)} beat(s){' (karaoke)' if args.karaoke else ''}:")
    all_cues = {b["id"]: build_beat(b["id"], ws, style, args.karaoke) for b in beats}

    # The whole-video SRT needs each beat's offset in the final cut, which only
    # build.py knows (crossfades overlap the beats). It writes segments.json.
    segments = ws.root / "segments.json"
    if segments.exists():
        offsets = json.loads(segments.read_text())
        entries, n = [], 1
        for beat in beats:
            base = offsets.get(beat["id"])
            if base is None:
                continue
            for cue in all_cues.get(beat["id"], []):
                entries.append(f"{n}\n{srt_time(cue['start'] + base)} --> "
                               f"{srt_time(cue['end'] + base)}\n{cue['text']}\n")
                n += 1
        (ws.out / "captions.srt").write_text("\n".join(entries))
        print(f"\nWhole-video soft track: {ws.out / 'captions.srt'} ({n - 1} cues)")
    else:
        print("\n(segments.json not written yet — the soft track is produced by build.py)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
