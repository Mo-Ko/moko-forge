import lib
import narrate


def test_narration_source_beat_overrides_plan_config():
    cfg = {"narrationSource": "recorded"}
    assert narrate.narration_source({"id": "b1"}, cfg) == "recorded"
    assert narrate.narration_source(
        {"id": "b1", "narrationSource": "tts"}, cfg) == "tts"


def test_narration_source_defaults_to_tts():
    assert narrate.narration_source({"id": "b1"}, {}) == "tts"


def test_render_beat_piper_renders_then_aligns(tmp_path):
    ws = lib.Workspace(tmp_path)
    calls = []

    def fake_piper(text, voice, dest, speed=1.0):
        calls.append(("piper", text, voice))
        dest.write_bytes(b"RIFFstub")
        return dest

    def fake_align(wav, bid, narration, voice, language, ws_, ffmpeg):
        calls.append(("align", bid, language))
        return 3.2

    beat = {"id": "b1", "narration": "Guten Tag"}
    dur = narrate.render_beat_piper(beat, "de_DE-thorsten-high", "de", ws,
                                    ffmpeg="ffmpeg-stub", speed=1.0,
                                    piper_render=fake_piper,
                                    aligner=fake_align,
                                    normaliser=lambda src, dst, ff: dst.write_bytes(src.read_bytes()))
    assert dur == 3.2
    assert calls == [("piper", "Guten Tag", "de_DE-thorsten-high"),
                     ("align", "b1", "de")]
    assert (ws.audio / "b1.wav").exists()
