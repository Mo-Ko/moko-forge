import tts_piper


def test_quality_parsed_from_voice_name():
    assert tts_piper.quality_of("de_DE-thorsten-high") == "high"
    assert tts_piper.quality_of("de_DE-eva_k-x_low") == "x_low"


def test_compatible_machine_has_no_problems(tmp_path):
    problems = tts_piper.compat_problems(
        "de_DE-thorsten-high", models_dir=tmp_path, platform="darwin",
        importer=lambda name: object(), disk_free=lambda p: 10 * 2**30)
    assert problems == []


def test_missing_onnxruntime_is_a_problem(tmp_path):
    def no_onnx(name):
        raise ImportError(name)
    problems = tts_piper.compat_problems(
        "de_DE-thorsten-high", models_dir=tmp_path, platform="darwin",
        importer=no_onnx, disk_free=lambda p: 10 * 2**30)
    assert any("onnxruntime" in p for p in problems)


def test_low_disk_is_a_problem(tmp_path):
    problems = tts_piper.compat_problems(
        "de_DE-thorsten-high", models_dir=tmp_path, platform="darwin",
        importer=lambda name: object(), disk_free=lambda p: 50 * 2**20)
    assert any("disk" in p for p in problems)


def test_windows_is_a_problem(tmp_path):
    problems = tts_piper.compat_problems(
        "de_DE-thorsten-high", models_dir=tmp_path, platform="win32",
        importer=lambda name: object(), disk_free=lambda p: 10 * 2**30)
    assert any("platform" in p.lower() or "Windows" in p for p in problems)


def test_low_quality_warns_but_does_not_block():
    assert tts_piper.compat_warnings("de_DE-eva_k-x_low")
    assert tts_piper.compat_warnings("de_DE-thorsten-high") == []
