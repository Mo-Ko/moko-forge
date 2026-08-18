import pytest
import narrate


def test_kokoro_voice_english():
    assert narrate.backend_for("bm_george", "en") == "kokoro"
    assert narrate.backend_for("af_heart", "en") == "kokoro"


def test_piper_voice_german():
    assert narrate.backend_for("de_DE-thorsten-high", "de") == "piper"


def test_kokoro_voice_refuses_german():
    with pytest.raises(SystemExit) as e:
        narrate.backend_for("bm_george", "de")
    assert "bm_george" in str(e.value) and "de" in str(e.value)


def test_piper_voice_language_mismatch_refuses():
    with pytest.raises(SystemExit):
        narrate.backend_for("de_DE-thorsten-high", "en")


def test_unrecognisable_voice_refuses():
    with pytest.raises(SystemExit):
        narrate.backend_for("hal9000", "en")
