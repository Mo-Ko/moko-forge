import json
import os
import shutil
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(SKILL / "scripts"))


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Never read or write the real ~/.cv-builder from a test."""
    home = tmp_path / "home"
    monkeypatch.setenv("CV_BUILDER_HOME", str(home))
    import lib
    monkeypatch.setattr(lib, "HOME", home)
    monkeypatch.setattr(lib, "CONFIG_PATH", home / "config.json")
    for mod in ("configure", "tracker", "render", "verify", "setup_check"):
        if mod in sys.modules:
            if hasattr(sys.modules[mod], "CONFIG_PATH"):
                monkeypatch.setattr(sys.modules[mod], "CONFIG_PATH", home / "config.json")
    return home


@pytest.fixture
def profile():
    return json.loads((SKILL / "assets" / "example_profile.json").read_text())


@pytest.fixture
def app_dir(tmp_path):
    dest = tmp_path / "app"
    shutil.copytree(FIXTURES / "app_ok", dest)
    return dest


def edit_app(app_dir: Path, fn):
    p = app_dir / "application.json"
    data = json.loads(p.read_text())
    fn(data)
    p.write_text(json.dumps(data))
