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
import os
import re
import shlex
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (  # noqa: E402
    Workspace, base_parser, beats_of, find_ffmpeg, load_plan, load_user_config,
    require_plan_workspace, resolve_config, run,
)

SAMPLE_RATE = 24_000
TARGET_LUFS = -16.0

KOKORO_VOICE = re.compile(r"^[abefhijpz][fm]_")
PIPER_VOICE = re.compile(r"^([a-z]{2})_[A-Z]{2}-")


def backend_for(voice: str, language: str) -> str:
    """Which TTS engine renders this voice, refusing loudly on mismatch.

    Kokoro is English-only in this pipeline; Piper voice names carry their
    language as a prefix (de_DE-thorsten-high). A mismatch must stop the run:
    falling back silently would ship a demo narrated in the wrong language,
    the same failure class as an uninstalled voice.
    """
    m = PIPER_VOICE.match(voice)
    if m:
        if m.group(1) != language:
            raise SystemExit(
                f"error: voice {voice} speaks '{m.group(1)}' but the plan's "
                f"language is '{language}'. Pick a {language} voice or change "
                f"config.language.")
        return "piper"
    if KOKORO_VOICE.match(voice):
        if language != "en":
            raise SystemExit(
                f"error: {voice} is a Kokoro voice and Kokoro speaks English "
                f"only, but language is '{language}'. Use a Piper voice "
                f"(e.g. de_DE-thorsten-high for German).")
        return "kokoro"
    raise SystemExit(f"error: unrecognised voice name '{voice}' — expected a "
                     f"Kokoro (bm_*, af_*, …) or Piper (de_DE-*, …) name.")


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


def voices_dir() -> Path | None:
    """Where hf_hub_download lays Kokoro voice packs, honouring HF_HOME.

    kokoro will lazily download a missing voice on its own — that is exactly
    the behaviour require_voice_installed() below refuses to rely on, so this
    looks only at what is actually on disk.
    """
    cache = Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface")
    snapshots = sorted((cache / "hub").glob("models--hexgrad--Kokoro-82M/snapshots/*/voices"))
    return snapshots[-1] if snapshots else None


def installed_voices() -> list[str]:
    d = voices_dir()
    return sorted(p.stem for p in d.glob("*.pt")) if d else []


def catalog_lines(catalog: list[str], language: str | None,
                  compat=None) -> list[str]:
    """Format installable Piper voices for display, filtered by language.

    A pure formatter: catalog is any list of voice names (fetched or
    canned in a test), compat defaults to tts_piper.compat_problems but is
    swappable so tests never need a real machine check.
    """
    import tts_piper
    compat = compat or tts_piper.compat_problems
    lines = []
    for voice in catalog:
        if language and not voice.startswith(f"{language}_"):
            continue
        problems = compat(voice)
        verdict = "ok" if not problems else "; ".join(problems)
        lines.append(f"  {voice:32} {tts_piper.quality_of(voice):7} {verdict}")
    return lines


def fetch_piper_catalog() -> list[str]:
    """The installable voice list, via piper's own downloader (network).

    A failed fetch (bad network, piper not installed, upstream change) must
    not read as "the catalog is empty" — that is a silent pass that would
    let an install decision proceed on no information. Fail loudly instead,
    with whatever piper printed to stderr.
    """
    import subprocess
    proc = subprocess.run([sys.executable, "-m", "piper.download_voices"],
                          capture_output=True, text=True)
    catalog = [l.strip() for l in proc.stdout.splitlines() if l.strip()]
    if proc.returncode != 0 or not catalog:
        raise SystemExit(
            "error: could not fetch the Piper voice catalog (network?):\n"
            f"{proc.stderr}")
    return catalog


def print_voices() -> None:
    voices = installed_voices()
    if not voices:
        print("No voices installed yet. If kokoro is not set up, run setup_check.py "
              "first. Otherwise just render — an unconfigured run uses the built-in "
              "default voice, and Kokoro fetches it on first use.")
    else:
        groups: dict[str, list[str]] = {}
        for v in voices:
            groups.setdefault(v[:2], []).append(v)
        print(f"{len(voices)} voice(s) installed:")
        for prefix in sorted(groups):
            print(f"  {prefix}  {', '.join(groups[prefix])}")

    import tts_piper
    if tts_piper.MODELS_DIR.exists():
        piper_voices = sorted(p.stem for p in tts_piper.MODELS_DIR.glob("*.onnx"))
        print("piper (installed):")
        if piper_voices:
            print(f"  {', '.join(piper_voices)}")
        else:
            print("  (none)")


def require_voice_installed(voice: str, chosen: bool) -> None:
    """Refuse a CHOSEN voice kokoro would otherwise silently fetch from the hub.

    Same failure class as the palette bug: a silent fallback to whatever is
    reachable reads as correct until someone notices the wrong voice shipped.
    A configured or per-beat voice that is not already on disk is a mistake to
    surface now, not a download to perform mid-render.

    But that only holds when someone actually chose the voice — via the
    config file, plan.config.voice, a per-beat voice, or --voice. When
    `chosen` is False, the voice in play is only the built-in default
    (nothing overrode it), and on a fresh machine with an empty cache that
    default is never installed either. Refusing it there is a first-run
    deadlock: the remedy this error itself prints ("render once to let
    Kokoro fetch it") is the exact action the refusal blocks. So let Kokoro's
    own lazy fetch handle that one case, same as any other published plugin's
    first run.
    """
    installed = installed_voices()
    if voice in installed:
        return
    if not chosen:
        print(f"  {voice}: not cached yet — this is the default voice, letting "
              f"Kokoro fetch it now (first run only).")
        return
    sys.exit(
        f"error: voice {voice!r} is not installed.\n"
        f"       List installed voices:  narrate.py --plan <plan> --workspace <ws> --voices\n"
        f"       Installed: {', '.join(installed) if installed else '(none)'}"
    )


def synthesise(pipeline, text: str, voice: str, speed: float = 1.0):
    import numpy as np

    chunks, tokens, offset = [], [], 0.0
    for result in pipeline(text, voice=voice, speed=speed):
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


def render_beat(pipeline, beat: dict, voice: str, ws: Workspace, ffmpeg: str,
                 speed: float = 1.0) -> float:
    import soundfile as sf

    bid = beat["id"]
    raw = ws.audio / f"{bid}.raw.wav"
    final = ws.audio / f"{bid}.wav"

    audio, tokens = synthesise(pipeline, beat["narration"], voice, speed)
    sf.write(raw, audio, SAMPLE_RATE)
    normalise(raw, final, ffmpeg)
    raw.unlink(missing_ok=True)

    duration = len(audio) / SAMPLE_RATE
    (ws.timings / f"{bid}.json").write_text(json.dumps({
        "id": bid, "voice": voice, "speed": speed, "duration": round(duration, 3),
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


def narration_source(beat: dict, cfg: dict) -> str:
    """tts (default) or recorded; beat wins over plan/config, as everywhere."""
    return beat.get("narrationSource") or cfg.get("narrationSource") or "tts"


def render_beat_piper(beat: dict, voice: str, language: str, ws: Workspace,
                      ffmpeg: str, speed: float = 1.0, piper_render=None,
                      aligner=None, normaliser=None) -> float:
    import tts_piper
    from align import align_beat
    piper_render = piper_render or tts_piper.render
    aligner = aligner or align_beat
    normaliser = normaliser or normalise

    bid = beat["id"]
    raw = ws.audio / f"{bid}.raw.wav"
    final = ws.audio / f"{bid}.wav"
    piper_render(beat["narration"], voice, raw, speed=speed)
    normaliser(raw, final, ffmpeg)
    raw.unlink(missing_ok=True)
    duration = aligner(final, bid, beat["narration"], voice, language, ws, ffmpeg)
    print(f"  {bid:16} {duration:5.2f}s  (piper, whisper-aligned)")
    return duration


def main() -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--voice", help="override the plan's voice")
    ap.add_argument("--speed", type=float,
                     help="override the audition speed (normal rendering uses "
                          "plan > config > 1.0, not this flag)")
    ap.add_argument("--audition", action="store_true",
                    help="render one line in each candidate voice and stop")
    ap.add_argument("--voices", action="store_true",
                    help="list every voice the installed Kokoro exposes, then stop")
    ap.add_argument("--voices-available", action="store_true",
                    help="fetch and list the full installable Piper catalog (network), then stop")
    ap.add_argument("--language", help="filter --voices-available to one language code (e.g. de)")
    ap.add_argument("--install-voice", metavar="NAME",
                    help="download one Piper voice after a compat check, then stop")
    args = ap.parse_args()

    if args.voices:
        print_voices()
        return 0

    if args.voices_available:
        print("Fetching the Piper voice catalog (network)…")
        for line in catalog_lines(fetch_piper_catalog(), args.language):
            print(line)
        return 0

    if args.install_voice:
        import tts_piper
        problems = tts_piper.compat_problems(args.install_voice)
        for w in tts_piper.compat_warnings(args.install_voice):
            print(f"warning: {w}")
        if problems:
            for p in problems:
                print(f"error: {p}")
            return 2
        import subprocess
        try:
            subprocess.run([sys.executable, "-m", "piper.download_voices",
                            args.install_voice, "--data-dir",
                            str(tts_piper.MODELS_DIR)], check=True)
        except subprocess.CalledProcessError:
            raise SystemExit(
                f"error: failed to download voice {args.install_voice!r} (network?)")
        tts_piper.ensure_espeak_data()
        print(f"installed {args.install_voice} → {tts_piper.MODELS_DIR}")
        return 0

    require_plan_workspace(args)
    ffmpeg = find_ffmpeg()
    plan = load_plan(args.plan)
    ws = Workspace(args.workspace)
    cfg = resolve_config(plan)
    voice = args.voice or cfg["voice"]
    speed = cfg["speed"]

    # Whether the *run-level* voice was actually chosen by someone (CLI flag,
    # plan.config.voice, or the user config file) as opposed to falling
    # through to the built-in default untouched. Feeds require_voice_installed
    # below — see its docstring for why the distinction matters.
    user_cfg = load_user_config()
    plan_cfg = plan.get("config") or {}
    run_voice_chosen = bool(args.voice or plan_cfg.get("voice") or user_cfg.get("voice"))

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
        audition_speed = args.speed if args.speed is not None else speed
        line = plan["beats"][min(1, len(plan["beats"]) - 1)]["narration"]
        dest = ws.dir("audio", "audition")
        print(f"Auditioning {len(AUDITION_VOICES)} voices on:\n  “{line}”\n")
        for candidate in AUDITION_VOICES:
            lang = "b" if candidate.startswith("b") else "a"
            audio, _ = synthesise(pipeline_for(lang), line, candidate, audition_speed)
            path = dest / f"{candidate}.wav"
            sf.write(path, audio, SAMPLE_RATE)
            print(f"  {candidate:12} {len(audio)/SAMPLE_RATE:5.2f}s  {path}")
        print(f"\nListen:  {audition_hint(dest / f'{AUDITION_VOICES[0]}.wav')}")
        return 0

    beats = beats_of(plan, args.beat, include_optional=True)
    print(f"Narrating {len(beats)} beat(s) with {voice}:")
    total = 0.0
    pending: list[str] = []
    for b in beats:
        if narration_source(b, cfg) == "recorded":
            wav = ws.audio / f"{b['id']}.wav"
            timing = ws.timings / f"{b['id']}.json"
            if wav.exists() and timing.exists():
                duration = json.loads(timing.read_text())["duration"]
                total += duration
                print(f"  {b['id']:16} {duration:5.2f}s  recorded — keeping the user's take")
            else:
                pending.append(b["id"])
            continue

        # A beat's own voice always wins — set on the beat, not on the run,
        # because it names one line's speaker, not the whole video's.
        beat_voice = b.get("voice") or voice
        backend = backend_for(beat_voice, cfg["language"])
        if backend == "piper":
            total += render_beat_piper(b, beat_voice, cfg["language"], ws,
                                       ffmpeg, speed)
        else:
            # require_voice_installed is Kokoro-only: it checks a voice pack
            # against the local Kokoro cache, which says nothing about a
            # Piper voice's install state (tts_piper.render already refuses
            # loudly for that). Gating on the resolved backend keeps a Piper
            # run-level voice from being pushed through a Kokoro-shaped check.
            beat_voice_chosen = bool(b.get("voice")) or run_voice_chosen
            require_voice_installed(beat_voice, beat_voice_chosen)
            beat_lang = cfg["langCode"] or ("b" if beat_voice.startswith("b") else "a")
            total += render_beat(pipeline_for(beat_lang), b, beat_voice, ws, ffmpeg, speed)
    print(f"\nTotal narration: {total:.1f}s")

    if pending:
        print("\nRecorded narration still missing for:")
        record_voice = Path(__file__).resolve().with_name("record_voice.py")
        for bid in pending:
            print("  " + " ".join(shlex.quote(str(part)) for part in (
                sys.executable, record_voice,
                "--plan", args.plan, "--workspace", args.workspace,
                "--beat", bid,
            )))
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
