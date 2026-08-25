#!/usr/bin/env python3
"""
Stage: assembly.

Produces, in <workspace>/out/:
    demo.mp4          1080p H.264, burned captions, soft subtitle track
    demo-social.mp4   optional 9:16 or 1:1 crop
    captions.srt      whole-video soft track
and <workspace>/segments.json, each beat's offset in the finished cut.

Two passes. Pass one renders each beat to a self-contained clip at its final
duration with zoom, captions and cards applied. Pass two crossfades those clips
and encodes once. Splitting it this way means a bad beat costs one re-render
rather than the whole video, and keeps each filter graph small enough to debug.

Fitting video to narration. Narration length is fixed once generated; capture is
elastic. Each beat's target is max(narration, capture):
  - capture shorter: slow the video with setpts, up to STRETCH_MAX. Slowing a
    near-static screencast ~30% is invisible; freezing the final frame for two
    seconds reads as the video having hung. Past the cap it holds and says so.
  - capture longer: pad the audio with silence. Letting the payoff beat run past
    its line is usually deliberate.

Zoom. ROI boxes are measured live during capture. The push-in eases in, holds
and eases out, capped at ZOOM_MAX: browser screencast delivers frames at the CSS
viewport size regardless of deviceScaleFactor, so there is no higher-resolution
master to zoom into and anything more aggressive just magnifies soft pixels. The
capture still renders at 2x and downsamples, so type is supersampled — that is
where sharpness comes from, not from the zoom. If a panel is too small to read,
widen it at capture time (a viewer preference) rather than zooming harder.

Usage:  build.py --plan demo.json --workspace <dir> [--include-optional] [--social 9:16]
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (  # noqa: E402
    Workspace, base_parser, duration_of, find_ffmpeg, load_plan,
    require_plan_workspace, resolve_config, run,
)

W, H, FPS = 1920, 1080, 30
ZOOM_MAX, ZOOM_IN, ZOOM_OUT = 1.85, 0.7, 0.5
STRETCH_MAX = 1.6
# How far the optional drift travels over a whole beat. Matches the cards'
# CSS drift (scale 1.035) closely enough that a card beat and a filmed beat
# read as the same editing hand.
DRIFT_ZOOM = 1.045

# Transitions that read as a deliberate edit rather than an effect. The list is
# deliberately short. Everything omitted was either checked and rejected or
# belongs to a family that dates a video instantly:
#   dissolve  - midpoint is random-pixel static, reads as a corrupted signal
#   pixelize  - midpoint is a mosaic that destroys legibility
#   circleopen/close, radial - muddy blends with both images visible at once
#   zoomin    - blows out to near-white on a light card
#   wind/slice/squeeze/diag*/rectcrop/vert*/horz* - the PowerPoint-1997 drawer
SAFE_TRANSITIONS = [
    "fade",          # invisible and unimpeachable; the right default
    "smoothleft",    # soft gradient-edged wipe: designed, not effecty
    "smoothright",
    "smoothup",
    "coverleft",     # new content slides over the old; app-navigation feel
    "coverup",
]


# How long each transition needs to read as a move rather than a snap. A fade
# has no direction, so it can be brief; anything that travels has to cover the
# frame, and the same 250ms that feels invisible on a fade feels like a jump cut
# on a slide. These sit inside the 150-500ms bracket that short-form editing
# guidance supports, at opposite ends of it.
TRANSITION_SECONDS = {
    "fade": 0.30,
    "smoothleft": 0.50, "smoothright": 0.50, "smoothup": 0.50,
    "coverleft": 0.55, "coverup": 0.55,
}

# Rough direction, so consecutive cuts do not all travel the same way. A video
# where every transition slides right-to-left reads as a single canned effect
# applied repeatedly rather than as an edit.
TRANSITION_AXIS = {
    "fade": "none",
    "smoothleft": "x", "coverleft": "x",
    "smoothright": "x-rev",
    "smoothup": "y", "coverup": "y",
}


def plan_seed(plan: dict) -> str:
    return plan.get("config", {}).get("seed") or plan.get("repo", {}).get("name", "demo")


def seeded_transitions(plan: dict, cuts: int) -> list[str]:
    """One transition per cut, varied but deterministic.

    Two properties matter and they pull against each other. Variety: four cuts
    sharing one transition looks like a template. Reproducibility: re-rendering
    after a UI change must produce the same edit, so this cannot be random.
    Hashing seed+index gives both - the same project always cuts the same way,
    and the cuts differ from each other.

    Consecutive repeats and consecutive same-direction moves are both skipped,
    which is what stops a run of slides that all travel right-to-left.
    """
    explicit = plan.get("config", {}).get("transition")
    if explicit:
        return [explicit] * cuts

    seed = plan_seed(plan)
    chosen: list[str] = []
    for i in range(cuts):
        digest = hashlib.sha256(f"{seed}:{i}".encode()).digest()
        order = sorted(SAFE_TRANSITIONS, key=lambda t: digest[SAFE_TRANSITIONS.index(t) % len(digest)])
        pick = next(
            (t for t in order
             if (not chosen or t != chosen[-1])
             and (not chosen or TRANSITION_AXIS[t] == "none"
                  or TRANSITION_AXIS[t] != TRANSITION_AXIS[chosen[-1]])),
            order[0],
        )
        chosen.append(pick)
    return chosen


def zoom_filter(roi: dict, total: float, zoom_max: float) -> str:
    pad = roi.get("pad", 24)
    cx, cy = roi["x"] + roi["width"] / 2, roi["y"] + roi["height"] / 2
    box_w, box_h = roi["width"] + 2 * pad, roi["height"] + 2 * pad
    if box_w <= 0 or box_h <= 0:
        return ""

    z = max(1.0, min(zoom_max, min(W / box_w, H / box_h)))
    if z <= 1.02:
        return ""

    fin, fout = max(1, int(ZOOM_IN * FPS)), max(1, int(ZOOM_OUT * FPS))
    frames = max(fin + fout + 1, int(total * FPS))
    hold_end = frames - fout

    # smoothstep in and out so the move has no visible corners
    ease_in = f"(3*pow(on/{fin},2)-2*pow(on/{fin},3))"
    ease_out = f"(3*pow((({frames}-on)/{fout}),2)-2*pow((({frames}-on)/{fout}),3))"
    zexpr = (f"if(lt(on,{fin}),1+{z-1:.5f}*{ease_in},"
             f"if(lt(on,{hold_end}),{z:.5f},1+{z-1:.5f}*{ease_out}))")
    # Keep the crop window inside the frame at every zoom level.
    xexpr = f"max(0,min(iw*zoom-{W},{cx:.2f}*zoom-{W/2:.2f}))"
    yexpr = f"max(0,min(ih*zoom-{H},{cy:.2f}*zoom-{H/2:.2f}))"
    return f"zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':d=1:s={W}x{H}:fps={FPS}"


def wants_drift(beat: dict, cfg: dict) -> bool:
    """Whether this filmed beat gets the slow push when it has no ROI zoom.

    A beat's own `motion` key wins (true/"drift" opts in, false/"off" opts
    out), then the resolved config's `motion`. The default is off so that a
    plan written before this option existed re-renders exactly as it did.
    """
    per_beat = beat.get("motion")
    if per_beat is not None:
        return per_beat not in (False, "off")
    return cfg.get("motion", "off") == "drift"


def drift_filter(beat_id: str, seed: str, captured: float) -> tuple[str, str]:
    """A slow Ken Burns move across the whole clip, so no shot sits static.

    Direction is hashed from seed+beat id, the same idiom as
    seeded_transitions(): deterministic per plan (a re-render repeats the
    same edit) while consecutive beats still vary. The window is anchored
    slightly left of centre, where UIs put their primary content — the same
    42% anchor the cards' CSS drift uses.

    Returns (filter, note). The filter must sit FIRST in the beat's chain,
    before any setpts: zoompan restamps its output at a constant fps, so
    running it after a setpts slowdown would silently discard the slowdown.
    On the raw clip that restamp is a no-op — record.mjs encodes at the same
    constant fps.
    """
    frames = max(1, int(captured * FPS))
    digest = hashlib.sha256(f"{seed}:{beat_id}:drift".encode()).digest()
    z = DRIFT_ZOOM
    if digest[0] % 2 == 0:
        zexpr, note = f"1+{z - 1:.5f}*(in/{frames})", "drift in"
    else:
        zexpr, note = f"{z:.5f}-{z - 1:.5f}*(in/{frames})", "drift out"
    xexpr = "0.42*iw*(1-1/zoom)"
    yexpr = "0.5*ih*(1-1/zoom)"
    return (f"zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':d=1:s={W}x{H}:fps={FPS}", note)


def render_beat(beat: dict, ws: Workspace, plan: dict, cfg: dict, ffmpeg: str,
                fontsdir: Path | None) -> tuple[Path, float]:
    bid = beat["id"]
    stage = ws.dir("stage") / f"{bid}.mp4"
    audio = ws.audio / f"{bid}.wav"
    timings = json.loads((ws.timings / f"{bid}.json").read_text())
    narration = timings["duration"]

    clip = ws.clips / f"{bid}.mp4"
    card = beat.get("card")
    card_png = ws.cards / f"{card}.png" if card else None

    filters, notes = [], []

    card_seq = ws.cards / str(card) if card else None
    has_seq = bool(card_seq and card_seq.is_dir() and any(card_seq.glob("f*.png")))

    if has_seq and not clip.exists():
        # Animated card: a rendered frame sequence. The motion is authored in
        # CSS and captured deterministically, so there is nothing to add here
        # beyond holding the last frame if the beat outruns the sequence.
        target = max(narration, beat.get("minDuration", 0))
        n = len(list(card_seq.glob("f*.png")))
        inputs = ["-framerate", str(FPS), "-i", str(card_seq / "f%05d.png")]
        seq_len = n / FPS
        if target > seq_len + 0.05:
            filters.append(f"tpad=stop_mode=clone:stop_duration={target - seq_len:.3f}")
        notes.append(f"card ({n} frames)")
    elif card_png and card_png.exists() and not clip.exists():
        # Still card, for a plan rendered before cards.mjs gained frame capture.
        target = max(narration, beat.get("minDuration", 0))
        inputs = ["-loop", "1", "-framerate", str(FPS), "-t", f"{target:.3f}", "-i", str(card_png)]
        frames = max(1, int(target * FPS))
        filters.append(f"zoompan=z='1+0.035*(on/{frames})':x='iw/2-(iw/zoom/2)'"
                       f":y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}")
        notes.append("card (still)")
    else:
        captured = duration_of(clip, ffmpeg)
        target = max(narration, captured)
        inputs = ["-i", str(clip)]

        roi_path = ws.roi / f"{bid}.json"
        zf = ""
        if roi_path.exists():
            zf = zoom_filter(json.loads(roi_path.read_text()), target, beat.get("zoomMax", ZOOM_MAX))

        # Drift only where no ROI push-in already provides the motion, and
        # before any setpts (see drift_filter on why the order is load-bearing).
        if not zf and wants_drift(beat, cfg):
            df, note = drift_filter(bid, plan_seed(plan), captured)
            filters.append(df)
            notes.append(note)

        if captured + 0.05 < target:
            factor = target / captured
            if factor <= STRETCH_MAX:
                filters.append(f"setpts={factor:.5f}*PTS")
                notes.append(f"slowed x{factor:.2f}")
            else:
                filters.append(f"tpad=stop_mode=clone:stop_duration={target-captured:.3f}")
                notes.append(f"held {target-captured:.1f}s")

        if zf:
            filters.append(zf)
            notes.append("zoom")

    ass = ws.captions / f"{bid}.ass"
    if ass.exists():
        spec = f"subtitles={ass.as_posix()}"
        if fontsdir:
            spec += f":fontsdir={fontsdir.as_posix()}"
        filters.append(spec)
        notes.append("captions")

    # JPEG screencast frames are full-range; without an explicit conversion the
    # master is tagged yuvj420p and levels shift on players that honour the tag.
    filters.append(f"scale={W}:{H}:flags=lanczos:in_range=full:out_range=tv,"
                   f"setsar=1,fps={FPS},format=yuv420p")

    run([
        ffmpeg, "-y", "-loglevel", "error", *inputs, "-i", str(audio),
        "-filter_complex",
        f"[0:v]{','.join(f for f in filters if f)}[v];"
        f"[1:a]apad,atrim=0:{target:.3f},asetpts=N/SR/TB[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{target:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(stage),
    ], f"rendering {bid}")

    print(f"  {bid:16} {target:5.2f}s   {', '.join(notes) if notes else 'as captured'}")
    return stage, target


def concat(clips: list[tuple[str, Path, float]], out: Path, ffmpeg: str,
           transitions: list[str], durations: list[float], target_lufs: float = -16.0) -> None:
    if len(clips) == 1:
        shutil.copy(clips[0][1], out)
        return

    inputs = [x for _, path, _ in clips for x in ("-i", str(path))]
    parts, vprev, aprev = [], "0:v", "0:a"
    # Each cut can have its own length, so the running offset subtracts that
    # cut's duration rather than one shared value. Getting this wrong drifts the
    # audio a fraction of a second per beat, which compounds silently.
    offset = clips[0][2] - durations[0]
    for i in range(1, len(clips)):
        v, a, t, d = f"v{i}", f"a{i}", transitions[i - 1], durations[i - 1]
        parts.append(f"[{vprev}][{i}:v]xfade=transition={t}:duration={d}:offset={offset:.3f}[{v}]")
        parts.append(f"[{aprev}][{i}:a]acrossfade=d={d}:c1=tri:c2=tri[{a}]")
        vprev, aprev = v, a
        if i < len(clips) - 1:
            offset += clips[i][2] - durations[i]

    # Normalise the mix to the loudness verify.py gates on (configurable via
    # encode.targetLufs; -16 by default). Voices land at different natural
    # levels (bm_george sits near -16 LUFS, am_michael near -17.3), and the
    # gate must not depend on which voice the plan picked.
    parts.append(f"[{aprev}]loudnorm=I={target_lufs:g}:TP=-1.5:LRA=11[aout]")
    run([
        ffmpeg, "-y", "-loglevel", "error", *inputs,
        "-filter_complex", ";".join(parts),
        "-map", f"[{vprev}]", "-map", "[aout]", "-ar", "48000",
        # libx264 over hardware encoding for the master: VideoToolbox is faster
        # but weaker per bit, and text edges are exactly where that shows.
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-tune", "stillimage",
        "-pix_fmt", "yuv420p", "-color_range", "tv", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out),
    ], "final encode")


def social_crop(src: Path, dst: Path, ratio: str, ffmpeg: str) -> None:
    """A centre crop loses the sides, so bias toward the middle-left where UIs
    put their primary content, and letterbox rather than crop when in doubt."""
    w, h = (1080, 1920) if ratio == "9:16" else (1080, 1080)
    run([
        ffmpeg, "-y", "-loglevel", "error", "-i", str(src),
        "-vf", f"scale={w}:-1:flags=lanczos,"
               f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x111111,setsar=1",
        "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-tune", "stillimage",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", str(dst),
    ], f"{ratio} crop")


def main() -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--include-optional", action="store_true")
    ap.add_argument("--social", choices=["9:16", "1:1"], help="also render a social crop")
    ap.add_argument("--keep-stage", action="store_true")
    args = ap.parse_args()
    require_plan_workspace(args)

    ffmpeg = find_ffmpeg()
    plan = load_plan(args.plan)
    ws = Workspace(args.workspace)
    cfg = resolve_config(plan)
    # The output frame is whatever the plan filmed, not a constant: a 9:16
    # short is composed vertically, and pillarboxing it into 16:9 would undo
    # the composition while every gate still read "1080p, fine". viewport is
    # not a covered config key — it is tied to the actual capture, not a
    # machine-wide preference.
    global W, H, FPS
    vp = plan.get("config", {}).get("viewport", {})
    W, H = vp.get("width", 1920), vp.get("height", 1080)
    FPS = cfg["fps"]
    # --social explicitly given wins; otherwise a plan or the user config can
    # opt every render of this repo into a social crop without repeating the flag.
    social_ratio = args.social or cfg["deliverables"].get("social")
    if social_ratio not in (None, "9:16", "1:1"):
        return int(print(
            f"error: deliverables.social must be '9:16' or '1:1', got {social_ratio!r}"
        ) or 2)

    fontsdir = ws.root / "fonts"
    fontsdir = fontsdir if fontsdir.exists() and any(fontsdir.iterdir()) else None

    beats = [b for b in plan["beats"] if args.include_optional or not b.get("optional")]

    print(f"Rendering {len(beats)} beat(s):")
    rendered = []
    for beat in beats:
        bid = beat["id"]
        if not (ws.audio / f"{bid}.wav").exists() or not (ws.timings / f"{bid}.json").exists():
            print(f"  {bid:16} SKIPPED — no narration (run narrate.py)")
            continue
        card_png = ws.cards / f"{beat.get('card')}.png" if beat.get("card") else None
        if not (ws.clips / f"{bid}.mp4").exists() and not (card_png and card_png.exists()):
            print(f"  {bid:16} SKIPPED — no capture and no card")
            continue
        path, target = render_beat(beat, ws, plan, cfg, ffmpeg, fontsdir)
        rendered.append((bid, path, target))

    if not rendered:
        return int(print("error: nothing to assemble") or 2)

    print(f"\nJoining {len(rendered)} beat(s)…")
    final = ws.out / "demo.mp4"
    cuts = max(0, len(rendered) - 1)
    transitions = seeded_transitions(plan, cuts)
    # A plan or the user config may pin the length; otherwise each transition
    # gets the time its kind needs.
    pinned = cfg["crossfade"]
    durations = [pinned if pinned else TRANSITION_SECONDS.get(t, 0.35) for t in transitions]
    concat(rendered, final, ffmpeg, transitions, durations, cfg["targetLufs"])

    # Offsets for the soft track, on the same arithmetic as the xfade chain so
    # the SRT lines up with the burned captions.
    offsets, running = {}, 0.0
    for i, (bid, _, target) in enumerate(rendered):
        offsets[bid] = running
        running += target - (durations[i] if i < len(rendered) - 1 else 0)
    (ws.root / "segments.json").write_text(json.dumps(offsets, indent=2))

    subprocess.run([sys.executable, str(Path(__file__).parent / "captions.py"),
                    "--plan", str(args.plan), "--workspace", str(ws.root)],
                   capture_output=True, text=True)

    srt = ws.out / "captions.srt"
    if srt.exists():
        muxed = ws.out / "demo-subbed.mp4"
        run([ffmpeg, "-y", "-loglevel", "error", "-i", str(final), "-i", str(srt),
             "-map", "0", "-map", "1", "-c", "copy", "-c:s", "mov_text",
             "-metadata:s:s:0", "language=eng", "-movflags", "+faststart", str(muxed)],
            "subtitle mux")
        muxed.replace(final)

    if social_ratio:
        social = ws.out / "demo-social.mp4"
        social_crop(final, social, social_ratio, ffmpeg)
        print(f"  social ({social_ratio}): {social}")

    if not args.keep_stage:
        shutil.rmtree(ws.root / "stage", ignore_errors=True)

    print(f"\n{final}")
    print(f"  {duration_of(final, ffmpeg):.2f}s   {final.stat().st_size/1_048_576:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
