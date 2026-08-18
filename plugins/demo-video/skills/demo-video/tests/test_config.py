import lib


def test_language_defaults_to_english():
    assert lib.resolve_config({})["language"] == "en"


def test_plan_config_language_overrides_default(monkeypatch):
    monkeypatch.setattr(lib, "load_user_config", lambda: {})
    cfg = lib.resolve_config({"config": {"language": "de"}})
    assert cfg["language"] == "de"


def test_user_config_language_beaten_by_plan(monkeypatch):
    monkeypatch.setattr(lib, "load_user_config", lambda: {"language": "de"})
    assert lib.resolve_config({})["language"] == "de"
    assert lib.resolve_config({"config": {"language": "en"}})["language"] == "en"
