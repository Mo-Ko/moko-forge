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

from lib import Workspace, base_parser, load_plan, resolve_config, find_ffmpeg


def _wav_duration(path: Path) -> float:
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
    transcribe = transcribe or _whisper_transcribe
    duration = _wav_duration(wav)
    words = transcribe(str(wav), language)
    if not words:
        raise SystemExit(f"error: whisper heard no words in {wav} — wrong "
                         f"device, silent take, or wrong language "
                         f"('{language}')?")
    tokens = [{"text": w["word"].strip(),
               "start": round(float(w["start"]), 3),
               "end": round(float(w["end"]), 3)}
              for w in words if w["word"].strip()]
    (ws.timings / f"{beat_id}.json").write_text(json.dumps({
        "id": beat_id, "voice": voice, "speed": 1.0,
        "duration": round(duration, 3), "narration": narration,
        "tokens": tokens, "source": "aligned",
    }, indent=2))
    return duration


def main() -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--beat", required=True)
    args = ap.parse_args()
    plan = load_plan(args.plan)
    ws = Workspace(args.workspace)
    cfg = resolve_config(plan)
    beat = next(b for b in plan["beats"] if b["id"] == args.beat)
    wav = ws.audio / f"{args.beat}.wav"
    if not wav.exists():
        raise SystemExit(f"error: {wav} does not exist — record or render it first")
    dur = align_beat(wav, args.beat, beat["narration"], cfg["voice"],
                     cfg["language"], ws, find_ffmpeg())
    print(f"  {args.beat:16} {dur:5.2f}s aligned")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
