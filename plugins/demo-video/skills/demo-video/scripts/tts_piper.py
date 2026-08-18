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
