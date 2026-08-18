"""Stage: word timings for audio the TTS did not time.

Kokoro returns per-token timestamps natively; Piper output and user
recordings do not. This stage transcribes the WAV with a local whisper model
and writes the same timing JSON narrate.py writes, so captions.py and
build.py never know the difference.

The language is always passed explicitly from config, never auto-detected: a
mis-set language should fail visibly in the transcript, not silently caption
the wrong words.
"""
import json
import wave
from pathlib import Path

from lib import Workspace, base_parser, load_plan, require_plan_workspace, resolve_config


def _wav_duration(path: Path) -> float:
    # Every input is the pipeline's own normalised PCM WAV; using wave module
    # avoids re-introducing an ffmpeg dependency this stage doesn't need.
    with wave.open(str(path), "r") as w:
        return w.getnframes() / w.getframerate()


def _whisper_transcribe(wav_path: str, language: str) -> list[dict]:
    import whisper
    model = whisper.load_model("small")
    result = model.transcribe(wav_path, language=language,
                              word_timestamps=True)
    words = []
    for seg in result["segments"]:
        words.extend(seg.get("words") or [])
    return words


def align_beat(wav: Path, beat_id: str, narration: str, voice: str,
               language: str, ws: Workspace, ffmpeg, transcribe=None) -> float:
    """Transcribe WAV and write standard timing JSON.

    Args:
        ffmpeg: accepted for signature uniformity with other stages; unused.
    """
    transcribe = transcribe or _whisper_transcribe
    duration = _wav_duration(wav)
    words = transcribe(str(wav), language)
    tokens = [{"text": w["word"].strip(),
               "start": round(float(w["start"]), 3),
               "end": round(float(w["end"]), 3)}
              for w in words if w["word"].strip()]
    if not tokens:
        raise SystemExit(f"error: whisper heard no words in {wav} — wrong "
                         f"device, silent take, or wrong language "
                         f"('{language}')?")
    (ws.timings / f"{beat_id}.json").write_text(json.dumps({
        "id": beat_id, "voice": voice, "speed": 1.0,
        "duration": round(duration, 3), "narration": narration,
        "tokens": tokens, "source": "aligned",
    }, indent=2))
    return duration


def main() -> int:
    # base_parser() already adds --beat (optional, shared with every other
    # stage); align.py is the one stage where a beat is not optional, so
    # that is enforced explicitly below rather than re-adding the flag
    # (add_argument would conflict on the duplicate option string).
    ap = base_parser(__doc__)
    args = ap.parse_args()
    if not args.beat:
        raise SystemExit("error: --beat is required")
    require_plan_workspace(args)
    plan = load_plan(args.plan)
    ws = Workspace(args.workspace)
    cfg = resolve_config(plan)
    beat = next(b for b in plan["beats"] if b["id"] == args.beat)
    wav = ws.audio / f"{args.beat}.wav"
    if not wav.exists():
        raise SystemExit(f"error: {wav} does not exist — record or render it first")
    dur = align_beat(wav, args.beat, beat["narration"], cfg["voice"],
                     cfg["language"], ws, ffmpeg=None)
    print(f"  {args.beat:16} {dur:5.2f}s aligned")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
