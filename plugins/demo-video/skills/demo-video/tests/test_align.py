import json
import wave
import struct
import lib
import align


def _silent_wav(path, seconds=2.0, rate=24_000):
    with wave.open(str(path), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * int(rate * seconds))


def fake_transcribe(wav_path, language):
    assert language == "de"
    return [
        {"word": " Guten", "start": 0.10, "end": 0.45},
        {"word": " Tag", "start": 0.50, "end": 0.90},
    ]


def test_align_writes_standard_timing_schema(tmp_path):
    ws = lib.Workspace(tmp_path)
    wav = ws.audio / "b1.wav"
    _silent_wav(wav)
    dur = align.align_beat(wav, "b1", "Guten Tag", "de_DE-thorsten-high",
                           "de", ws, ffmpeg=None, transcribe=fake_transcribe)
    data = json.loads((ws.timings / "b1.json").read_text())
    assert abs(dur - 2.0) < 0.05
    assert data["id"] == "b1"
    assert data["narration"] == "Guten Tag"
    assert data["source"] == "aligned"
    assert data["tokens"] == [
        {"text": "Guten", "start": 0.1, "end": 0.45},
        {"text": "Tag", "start": 0.5, "end": 0.9},
    ]


def test_align_refuses_empty_transcript(tmp_path):
    import pytest
    ws = lib.Workspace(tmp_path)
    wav = ws.audio / "b2.wav"
    _silent_wav(wav)
    with pytest.raises(SystemExit):
        align.align_beat(wav, "b2", "Guten Tag", "v", "de", ws,
                         ffmpeg=None, transcribe=lambda p, l: [])


def test_align_refuses_whitespace_only_transcript(tmp_path):
    import pytest
    ws = lib.Workspace(tmp_path)
    wav = ws.audio / "b3.wav"
    _silent_wav(wav)
    with pytest.raises(SystemExit):
        align.align_beat(wav, "b3", "Guten Tag", "v", "de", ws,
                         ffmpeg=None, transcribe=lambda p, l: [{"word": "  ", "start": 0.1, "end": 0.2}])
