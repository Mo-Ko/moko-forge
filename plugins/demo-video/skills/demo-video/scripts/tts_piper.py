"""Piper TTS backend — languages Kokoro does not speak (German first).

Piper models are ONNX files fetched once per voice. They are deliberately not
auto-downloaded here: a render should never reach the network. A missing
model refuses with the exact command that installs it.

piper-tts 1.7.0 wheel bug: it looks for espeak-ng data (phontab, ...) in
<venv>/lib/pythonX.Y/ instead of site-packages/piper/espeak-ng-data/.
ensure_espeak_data() symlinks the data where the wheel looks; render() calls
it before loading a voice. Re-check when upgrading piper-tts.
"""
import sysconfig
import wave
from pathlib import Path

MODELS_DIR = Path.home() / ".demo-video" / "piper"


def model_path(voice: str, models_dir: Path | None = None) -> Path:
    return (models_dir or MODELS_DIR) / f"{voice}.onnx"


def ensure_espeak_data(site_dir: Path | None = None) -> None:
    if site_dir is None:
        site_dir = Path(sysconfig.get_paths()["purelib"])
    data = site_dir / "piper" / "espeak-ng-data"
    target_dir = site_dir.parent  # <venv>/lib/pythonX.Y — where the wheel looks
    if not data.is_dir():
        return
    for entry in data.iterdir():
        link = target_dir / entry.name
        # Handle dangling symlinks: unlink and re-create
        if link.is_symlink() and not link.exists():
            link.unlink()
        # Only create if it doesn't exist; catch race condition
        if not link.exists():
            try:
                link.symlink_to(entry)
            except FileExistsError:
                pass  # Concurrent create, no-op


def render(text: str, voice: str, dest: Path, speed: float = 1.0,
           models_dir: Path | None = None, voice_loader=None) -> Path:
    model = model_path(voice, models_dir)
    if not (model.exists() and model.with_suffix(".onnx.json").exists()):
        raise SystemExit(
            f"error: Piper voice {voice} is not installed under {model.parent}.\n"
            f"       Install it with:\n"
            f"         python -m piper.download_voices {voice} "
            f"--data-dir {model.parent}")
    if voice_loader is None:
        ensure_espeak_data()
        from piper import PiperVoice, SynthesisConfig
        voice_loader = PiperVoice.load
        syn_config = SynthesisConfig(length_scale=1.0 / speed)
    else:
        syn_config = None
    piper_voice = voice_loader(model)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest), "wb") as w:
        piper_voice.synthesize_wav(text, w, syn_config=syn_config)
    if not dest.exists() or dest.stat().st_size == 0:
        raise SystemExit(f"error: piper produced no audio for {voice}")
    return dest


# Rough on-disk size per quality tier (model + config), padded generously.
SIZE_BYTES = {"x_low": 25 * 2**20, "low": 65 * 2**20,
              "medium": 65 * 2**20, "high": 120 * 2**20}


def quality_of(voice: str) -> str:
    return voice.rsplit("-", 1)[-1]


def compat_problems(voice: str, models_dir=None, platform=None,
                    importer=None, disk_free=None) -> list[str]:
    """Blockers that make this voice a bad promise on this machine.

    Checked BEFORE agreeing to install anything: saying yes and failing
    halfway through a download is worse than a clear no with a reason.
    """
    import importlib
    import shutil as _shutil
    import sys as _sys
    platform = platform or _sys.platform
    importer = importer or importlib.import_module
    disk_free = disk_free or (lambda p: _shutil.disk_usage(p).free)
    target = Path(models_dir) if models_dir else MODELS_DIR

    problems = []
    if platform not in ("darwin", "linux"):
        problems.append(f"platform '{platform}' is unsupported — this "
                        f"pipeline runs on macOS and Linux (Windows port "
                        f"is an explicit non-goal)")
    try:
        importer("onnxruntime")
    except ImportError:
        problems.append("onnxruntime is not importable — install piper-tts "
                        "into the toolchain venv (setup_check.py --install)")
    target.mkdir(parents=True, exist_ok=True)
    need = SIZE_BYTES.get(quality_of(voice), SIZE_BYTES["high"]) * 2
    free = disk_free(target)
    if free < need:
        problems.append(f"not enough disk for {voice}: needs ~{need // 2**20} MB "
                        f"headroom, {free // 2**20} MB free at {target}")
    return problems


def compat_warnings(voice: str) -> list[str]:
    if quality_of(voice) in ("x_low", "low"):
        return [f"{voice} is a {quality_of(voice)}-quality model — it will "
                f"sound noticeably synthetic in a narrated demo; prefer a "
                f"'high' or 'medium' voice when one exists for the language"]
    return []
