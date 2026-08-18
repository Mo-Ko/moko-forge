import subprocess

import pytest

import narrate

CATALOG = ["de_DE-thorsten-high", "de_DE-eva_k-x_low", "en_US-lessac-medium"]


class _FakeCompleted:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def test_catalog_filters_by_language():
    lines = narrate.catalog_lines(CATALOG, "de",
                                  compat=lambda v: [])
    assert len(lines) == 2
    assert all("de_DE" in l for l in lines)


def test_catalog_marks_compat_verdict():
    lines = narrate.catalog_lines(CATALOG, "de",
                                  compat=lambda v: ["no disk"])
    assert all("no disk" in l for l in lines)
    ok = narrate.catalog_lines(CATALOG, "de", compat=lambda v: [])
    assert all("ok" in l for l in ok)


def test_catalog_shows_quality_tier():
    lines = narrate.catalog_lines(CATALOG, "de", compat=lambda v: [])
    assert any("high" in l for l in lines)
    assert any("x_low" in l for l in lines)


def test_fetch_catalog_raises_on_nonzero_exit(monkeypatch):
    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: _FakeCompleted(returncode=1, stdout="", stderr="network unreachable"))
    with pytest.raises(SystemExit, match="network unreachable"):
        narrate.fetch_piper_catalog()


def test_fetch_catalog_raises_on_empty_output(monkeypatch):
    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: _FakeCompleted(returncode=0, stdout="", stderr=""))
    with pytest.raises(SystemExit):
        narrate.fetch_piper_catalog()


def test_fetch_catalog_returns_lines_on_success(monkeypatch):
    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: _FakeCompleted(returncode=0, stdout="de_DE-thorsten-high\n", stderr=""))
    assert narrate.fetch_piper_catalog() == ["de_DE-thorsten-high"]
