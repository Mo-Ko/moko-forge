#!/usr/bin/env python3
"""
Stage: narration.

Renders each beat's narration with Kokoro-82M locally, writing per beat:

    <workspace>/audio/<id>.wav       loudness-normalised to -16 LUFS
    <workspace>/timings/<id>.json    {duration, tokens: [{text, start, end}]}

Why a local model rather than a cloud voice: Kokoro's KPipeline returns per-token
start/end times derived from the model's own predicted phoneme durations, so the
timings are exact by construction and — the part that matters — they map onto the
script's own graphemes. A demo script is full of identifiers, and cloud voices
report word boundaries against *their* server-side normalised text, so "POST
/posts" or "3.0.0" comes back as words that appear nowhere in what you wrote and
the captions drift from the script. It is also offline, so re-rendering costs
nothing and never rate-limits.

Chunking: KPipeline yields once per sentence-ish chunk with timings restarted at
zero each time. This concatenates the audio and offsets each chunk, which is why
it does not simply take the first yield.

Loudness: normalisation uses single-pass loudnorm, which preserves duration.
That is load-bearing — the timings are already fixed by this point, so any
duration-changing filter (silenceremove, atempo) would desync every caption
without any visible sign. Do not add one here without re-deriving the timings.

Usage:
    narrate.py --plan demo.json --workspace ~/.demo-videos/foo [--beat 02-x]
    narrate.py --plan demo.json --workspace ... --audition
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (  # noqa: E402
    Workspace, base_parser, beats_of, find_ffmpeg, load_plan, run,
)

SAMPLE_RATE = 24_000
TARGET_LUFS = -16.0

# Neutral mid-register voices suited to a documentary read. Bright "explainer"
# voices (af_heart and friends) undercut a technical demo.
AUDITION_VOICES = ["bm_george", "bm_lewis", "am_michael", "am_onyx"]


def audition_hint(path: Path) -> str:
    """A play-it-yourself command for whatever the platform actually has.

    afplay is macOS-only. Elsewhere, pick the first player found on PATH —
    most desktop Linux has one of these — and if none is there, just name
    the file rather than suggest a command that will not run.
    """
    if sys.platform == "darwin":
        return f"afplay {path}"
    for player in ("aplay", "paplay", "ffplay"):
        if shutil.which(player):
            return f"{player} {path}"
    return str(path)


def synthesise(pipeline, text: str, voice: str):
    import numpy as np

    chunks, tokens, offset = [], [], 0.0
    for result in pipeline(text, voice=voice):
        audio = np.asarray(result.audio, dtype=np.float32)
        chunks.append(audio)
        for tok in result.tokens or []:
            if tok.start_ts is None or tok.end_ts is None:
                continue
            word = tok.text.strip()
            if word:
                tokens.append({
                    "text": word,
                    "start": round(offset + float(tok.start_ts), 3),
                    "end": round(offset + float(tok.end_ts), 3),
                })
        offset += len(audio) / SAMPLE_RATE

    if not chunks:
        raise RuntimeError("Kokoro produced no audio")
    return np.concatenate(chunks), tokens


def normalise(src: Path, dst: Path, ffmpeg: str) -> None:
    run([
        ffmpeg, "-y", "-loglevel", "error", "-i", str(src),
        "-af", f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11,"
               "afade=t=in:d=0.05,areverse,afade=t=in:d=0.08,areverse",
        "-ar", str(SAMPLE_RATE), "-ac", "1", str(dst),
    ], "loudness normalisation")


def render_beat(pipeline, beat: dict, voice: str, ws: Workspace, ffmpeg: str) -> float:
    import soundfile as sf

    bid = beat["id"]
    raw = ws.audio / f"{bid}.raw.wav"
    final = ws.audio / f"{bid}.wav"

    audio, tokens = synthesise(pipeline, beat["narration"], voice)
    sf.write(raw, audio, SAMPLE_RATE)
    normalise(raw, final, ffmpeg)
    raw.unlink(missing_ok=True)

    duration = len(audio) / SAMPLE_RATE
    (ws.timings / f"{bid}.json").write_text(json.dumps({
        "id": bid, "voice": voice, "duration": round(duration, 3),
        "narration": beat["narration"], "tokens": tokens,
    }, indent=2))

    # A token ending past the audio means the chunk offsets are wrong. That
    # desyncs captions in a way that is easy to ship and hard to spot, so stop.
    if tokens and tokens[-1]["end"] > duration + 0.25:
        raise RuntimeError(
            f"{bid}: last token ends {tokens[-1]['end']:.2f}s but audio is "
            f"{duration:.2f}s — chunk offsets are wrong"
        )

    print(f"  {bid:16} {duration:5.2f}s  {len(tokens):3d} tokens")
    return duration


def main() -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--voice", help="override the plan's voice")
    ap.add_argument("--audition", action="store_true",
                    help="render one line in each candidate voice and stop")
    args = ap.parse_args()

    ffmpeg = find_ffmpeg()
    plan = load_plan(args.plan)
    ws = Workspace(args.workspace)
    cfg = plan.get("config", {})
    voice = args.voice or cfg.get("voice", "bm_george")

    try:
        from kokoro import KPipeline
    except ImportError:
        return int(print(
            "error: kokoro is not installed.\n"
            "       Run setup_check.py first — it creates the isolated toolchain."
        ) or 2)

    pipelines: dict[str, object] = {}

    def pipeline_for(lang: str):
        if lang not in pipelines:
            pipelines[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
        return pipelines[lang]

    if args.audition:
        import soundfile as sf
        line = plan["beats"][min(1, len(plan["beats"]) - 1)]["narration"]
        dest = ws.dir("audio", "audition")
        print(f"Auditioning {len(AUDITION_VOICES)} voices on:\n  “{line}”\n")
        for candidate in AUDITION_VOICES:
            lang = "b" if candidate.startswith("b") else "a"
            audio, _ = synthesise(pipeline_for(lang), line, candidate)
            path = dest / f"{candidate}.wav"
            sf.write(path, audio, SAMPLE_RATE)
            print(f"  {candidate:12} {len(audio)/SAMPLE_RATE:5.2f}s  {path}")
        print(f"\nListen:  {audition_hint(dest / f'{AUDITION_VOICES[0]}.wav')}")
        return 0

    lang = cfg.get("langCode") or ("b" if voice.startswith("b") else "a")
    pipeline = pipeline_for(lang)

    beats = beats_of(plan, args.beat, include_optional=True)
    print(f"Narrating {len(beats)} beat(s) with {voice}:")
    total = sum(render_beat(pipeline, b, voice, ws, ffmpeg) for b in beats)
    print(f"\nTotal narration: {total:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
