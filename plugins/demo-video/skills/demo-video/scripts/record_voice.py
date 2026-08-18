"""Stage: the user narrates a beat in their own voice.

Two paths in, one contract out: record from a microphone (macOS
avfoundation) or ingest an existing file; either way the beat ends up as the
standard 24 kHz mono WAV plus whisper-aligned timings marked
"source": "recorded", so every later stage treats it exactly like TTS
narration — except verify.py, which skips the machine-tell scan for it.
"""
import json
import subprocess
import sys
from pathlib import Path

from lib import Workspace, base_parser, load_plan, require_plan_workspace, resolve_config, find_ffmpeg
from narrate import normalise
from align import align_beat


def list_devices(ffmpeg: str) -> None:
    if sys.platform != "darwin":
        raise SystemExit("error: microphone capture is implemented for macOS "
                         "(avfoundation) only. Use --from-file elsewhere.")
    proc = subprocess.run([ffmpeg, "-f", "avfoundation", "-list_devices",
                           "true", "-i", ""], capture_output=True, text=True)
    for line in proc.stderr.splitlines():
        if "AVFoundation audio" in line or "] [" in line:
            print(line)


def record(device: str, dest: Path, ffmpeg: str) -> None:
    if sys.platform != "darwin":
        raise SystemExit("error: microphone capture is implemented for macOS "
                         "(avfoundation) only. Use --from-file elsewhere.")
    print("Recording — press q to stop.")
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "avfoundation",
                    "-i", f":{device}", str(dest)], check=True)


def ingest(src: Path, beat: dict, language: str, ws: Workspace, ffmpeg: str,
           aligner=None) -> float:
    aligner = aligner or align_beat
    bid = beat["id"]
    final = ws.audio / f"{bid}.wav"
    normalise(src, final, ffmpeg)
    duration = aligner(final, bid, beat["narration"], "recorded", language,
                       ws, ffmpeg)
    timing = ws.timings / f"{bid}.json"
    data = json.loads(timing.read_text())
    data["source"] = "recorded"
    timing.write_text(json.dumps(data, indent=2))
    print(f"  {bid:16} {duration:5.2f}s  recorded and aligned")
    return duration


def main() -> int:
    # base_parser() already adds --beat; no need to redefine it here (doing
    # so conflicts on the duplicate option string).
    ap = base_parser(__doc__)
    ap.add_argument("--from-file", type=Path)
    ap.add_argument("--device", default="0",
                    help="avfoundation audio device index (see --list-devices)")
    ap.add_argument("--list-devices", action="store_true")
    args = ap.parse_args()
    ffmpeg = find_ffmpeg()
    if args.list_devices:
        list_devices(ffmpeg)
        return 0
    if not args.beat:
        raise SystemExit("error: --beat is required (or --list-devices)")
    require_plan_workspace(args)
    plan = load_plan(args.plan)
    ws = Workspace(args.workspace)
    cfg = resolve_config(plan)
    beat = next((b for b in plan["beats"] if b["id"] == args.beat), None)
    if beat is None:
        raise SystemExit(f"error: no beat '{args.beat}' in the plan")
    if args.from_file:
        src = args.from_file
        if not src.exists():
            raise SystemExit(f"error: {src} does not exist")
    else:
        print(f"Narration for {args.beat}:\n\n  \"{beat['narration']}\"\n")
        src = ws.audio / f"{args.beat}.take.wav"
        record(args.device, src, ffmpeg)
    ingest(src, beat, cfg["language"], ws, ffmpeg)
    # Don't delete the .take.wav if ingest() fails: a good take survives a whisper failure
    # and can be retried via --from-file on a later run.
    if not args.from_file:
        src.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
