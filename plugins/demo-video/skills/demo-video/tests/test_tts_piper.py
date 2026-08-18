import pytest
import tts_piper


class FakeVoice:
    def synthesize_wav(self, text, wav_file, syn_config=None):
        assert text == "Guten Tag"
        # wave.Wave_write: write a valid minimal file
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(22050)
        wav_file.writeframes(b"\x00\x00" * 100)


def test_render_writes_wav_via_python_api(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    (models / "de_DE-thorsten-high.onnx").write_bytes(b"model")
    (models / "de_DE-thorsten-high.onnx.json").write_text("{}")
    out = tts_piper.render("Guten Tag", "de_DE-thorsten-high",
                           tmp_path / "b1.wav", models_dir=models,
                           voice_loader=lambda model: FakeVoice())
    assert out.read_bytes().startswith(b"RIFF")


def test_render_refuses_missing_model(tmp_path):
    with pytest.raises(SystemExit) as e:
        tts_piper.render("Guten Tag", "de_DE-thorsten-high",
                         tmp_path / "b1.wav", models_dir=tmp_path,
                         voice_loader=lambda model: FakeVoice())
    assert "de_DE-thorsten-high" in str(e.value)


def test_ensure_espeak_data_is_idempotent(tmp_path):
    # Setup: create site_dir with espeak-ng data
    site = tmp_path / "site"
    site.mkdir()
    data = site / "piper" / "espeak-ng-data"
    data.mkdir(parents=True)
    (data / "phontab").write_text("data1")
    (data / "phonemes").write_text("data2")

    # Call twice — second should be a no-op
    tts_piper.ensure_espeak_data(site_dir=site)
    first_result = (site.parent / "phontab").read_text()

    tts_piper.ensure_espeak_data(site_dir=site)
    second_result = (site.parent / "phontab").read_text()

    assert first_result == second_result == "data1"


def test_ensure_espeak_data_repairs_dangling_symlink(tmp_path):
    # Setup: create site_dir with espeak-ng data
    site = tmp_path / "site"
    site.mkdir()
    data = site / "piper" / "espeak-ng-data"
    data.mkdir(parents=True)
    (data / "phontab").write_text("real_data")

    # Create initial symlink
    tts_piper.ensure_espeak_data(site_dir=site)
    link = site.parent / "phontab"
    assert link.is_symlink()
    assert link.read_text() == "real_data"

    # Simulate upgrade: remove data dir, leaving dangling symlink
    import shutil
    shutil.rmtree(data)
    assert link.is_symlink() and not link.exists()  # Dangling

    # Recreate data dir and call ensure_espeak_data — should repair
    data.mkdir(parents=True)
    (data / "phontab").write_text("new_data")
    tts_piper.ensure_espeak_data(site_dir=site)

    # Link should now point to new data
    assert link.is_symlink()
    assert link.read_text() == "new_data"


def test_ensure_espeak_data_no_data_dir(tmp_path):
    # Setup: site_dir with no espeak-ng-data
    site = tmp_path / "site"
    site.mkdir()

    # Should return without error
    tts_piper.ensure_espeak_data(site_dir=site)

    # No symlinks created
    target_dir = site.parent
    assert not (target_dir / "phontab").exists()
    assert not (target_dir / "phonemes").exists()
