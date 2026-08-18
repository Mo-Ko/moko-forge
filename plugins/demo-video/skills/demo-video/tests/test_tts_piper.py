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
