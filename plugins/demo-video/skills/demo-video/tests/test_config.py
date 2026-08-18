import pytest

import lib


def test_beats_of_unknown_id_exits_cleanly_listing_valid_ids():
    # align.py's --beat lookup now goes through beats_of() instead of a bare
    # next(...) that raised an unhandled StopIteration on a typo'd id.
    plan = {"beats": [{"id": "b1"}, {"id": "b2"}]}
    with pytest.raises(SystemExit) as exc:
        lib.beats_of(plan, "nope")
    message = str(exc.value)
    assert "nope" in message
    assert "b1" in message and "b2" in message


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
