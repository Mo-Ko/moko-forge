import json
import sys
import wave
import struct
import lib
import record_voice


def _wav(path, seconds=1.0, rate=48_000):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "w") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * int(rate * seconds) * 2)


def test_ingest_normalises_aligns_and_marks_recorded(tmp_path):
    ws = lib.Workspace(tmp_path / "ws")
    src = tmp_path / "take.wav"
    _wav(src)

    def fake_align(wav, bid, narration, voice, language, ws_, ffmpeg):
        (ws_.timings / f"{bid}.json").write_text(json.dumps(
            {"id": bid, "duration": 1.0, "narration": narration,
             "tokens": [], "source": "aligned"}))
        return 1.0

    from lib import find_ffmpeg
    dur = record_voice.ingest(src, {"id": "b3", "narration": "Hallo"},
                              "de", ws, find_ffmpeg(), aligner=fake_align)
    assert dur == 1.0
    out = ws.audio / "b3.wav"
    assert out.exists()
    with wave.open(str(out)) as w:            # normalised to pipeline contract
        assert w.getframerate() == 24_000
        assert w.getnchannels() == 1
    data = json.loads((ws.timings / "b3.json").read_text())
    assert data["source"] == "recorded"


def test_record_refuses_non_darwin_platform(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setattr(sys, "platform", "linux")
    dest = tmp_path / "test.wav"
    with pytest.raises(SystemExit):
        record_voice.record("0", dest, "ffmpeg")
