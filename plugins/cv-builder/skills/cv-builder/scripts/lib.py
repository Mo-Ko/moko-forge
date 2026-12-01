"""Shared helpers: config location, workspace layout, filename safety.

Standard library only, so every script can import it before the toolchain
venv exists (setup_check.py and configure.py run on the system python).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS = SKILL_DIR / "assets"
BUILTIN_TEMPLATES = ASSETS / "templates"
BASE_TEMPLATE = BUILTIN_TEMPLATES / "_base"
DEFAULT_TEMPLATE = "classic"
# Section labels the base template prints, in page order. A template can
# rename them in template.json ("labels": {"summary": "Profile"}); the ATS
# check then looks for the renamed headings.
DEFAULT_LABELS = {"summary": "Summary", "skills": "Skills", "experience": "Experience",
                  "projects": "Projects", "education": "Education",
                  "certifications": "Certifications", "languages": "Languages"}

# Override with CV_BUILDER_HOME so tests and second profiles never touch the
# real config.
HOME = Path(os.environ.get("CV_BUILDER_HOME", Path.home() / ".cv-builder"))
CONFIG_PATH = HOME / "config.json"
# The toolchain is shared by every profile, so it does not follow CV_BUILDER_HOME.
DEFAULT_VENV = Path(os.environ.get("CV_BUILDER_VENV", Path.home() / ".cv-builder" / "venv"))

MARKETS = ("default", "de")


class ConfigMissing(RuntimeError):
    pass


def venv_python(venv: Path = DEFAULT_VENV) -> Path:
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def use_toolchain(*modules: str) -> None:
    """Re-run the current script under the toolchain venv if `modules` are missing.

    Lets every agent call `python3 scripts/x.py` without knowing where the venv
    is; only the venv has WeasyPrint, Jinja2 and pypdf.
    """
    import importlib.util
    import sys
    if all(importlib.util.find_spec(m) for m in modules):
        return
    py = venv_python()
    if py.exists() and Path(sys.executable).resolve() != py.resolve():
        os.execv(str(py), [str(py), *sys.argv])
    missing = [m for m in modules if not importlib.util.find_spec(m)]
    sys.exit(f"Missing {', '.join(missing)}. Run: python3 {SKILL_DIR / 'scripts' / 'setup_check.py'} --install")


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        raise ConfigMissing(
            f"No config at {CONFIG_PATH}. Run the first-time setup "
            "(references/setup.md) before anything else."
        )
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def save_config(cfg: dict) -> Path:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return CONFIG_PATH


def workspace(cfg: dict) -> Path:
    return Path(cfg["workspace"]).expanduser()


def profile_path(cfg: dict) -> Path:
    return workspace(cfg) / "profile" / "career_profile.json"


def tracker_path(cfg: dict) -> Path:
    return workspace(cfg) / "applications.csv"


_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(name: str) -> str:
    """Make a string safe as a single path component on macOS, Linux and Windows."""
    cleaned = _UNSAFE.sub("_", str(name)).strip().strip(".")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:80] or "untitled"


def unique_path(path: Path) -> Path:
    """Return path, or path_1, path_2 ... if it already exists."""
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    n = 1
    while True:
        candidate = parent / f"{stem}_{n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def application_dir(cfg: dict, company: str, position: str) -> Path:
    """Folder for one application: <workspace>/applications/<Company>_<Role>."""
    name = f"{sanitize_filename(company)}_{sanitize_filename(position)}"
    return workspace(cfg) / "applications" / name


# --- templates -------------------------------------------------------------
#
# A template is a folder with template.json and styles.css, and optionally its
# own cv.html.j2 / letter.html.j2 (anything missing comes from the template it
# extends, then from _base). User templates live in <workspace>/templates/
# and win over built-ins of the same name.

class TemplateError(RuntimeError):
    pass


def user_templates_dir(cfg: dict | None) -> Path | None:
    if not cfg or not cfg.get("workspace"):
        return None
    return workspace(cfg) / "templates"


def find_template(name: str, cfg: dict | None = None) -> Path:
    user = user_templates_dir(cfg)
    for root in ([user] if user else []) + [BUILTIN_TEMPLATES]:
        d = root / name
        if (d / "template.json").is_file():
            return d
    raise TemplateError(f"Template {name!r} not found (built-ins: {', '.join(builtin_template_names())})")


def template_meta(d: Path) -> dict:
    return json.loads((d / "template.json").read_text(encoding="utf-8"))


def template_chain(name: str, cfg: dict | None = None) -> list[Path]:
    """[template, parent, ..., _base] following "extends"; most specific first."""
    chain, seen = [], set()
    while name:
        if name in seen:
            raise TemplateError(f"Template 'extends' loop at {name!r}")
        seen.add(name)
        d = find_template(name, cfg)
        chain.append(d)
        name = template_meta(d).get("extends")
    return chain + [BASE_TEMPLATE]


def template_css(chain: list[Path]) -> str:
    """Parent styles first, so a child only needs to override what differs."""
    parts = [(d / "styles.css").read_text(encoding="utf-8") for d in reversed(chain) if (d / "styles.css").is_file()]
    return "\n\n".join(parts)


def template_labels(chain: list[Path]) -> dict:
    labels = dict(DEFAULT_LABELS)
    for d in reversed(chain[:-1]):
        labels.update(template_meta(d).get("labels") or {})
    return labels


def template_headings(chain: list[Path]) -> list[str]:
    """Headings the ATS check expects, in order. A template with its own
    cv.html.j2 and different section names declares them as "headings"."""
    for d in chain[:-1]:
        h = template_meta(d).get("headings")
        if h:
            return h
    return list(template_labels(chain).values())


def builtin_template_names() -> list[str]:
    return sorted(p.name for p in BUILTIN_TEMPLATES.iterdir()
                  if p.is_dir() and not p.name.startswith("_") and (p / "template.json").exists())


def selected_template(cfg: dict | None, app: dict | None = None) -> str:
    """Per-application override (meta.template) beats the configured default."""
    return ((app or {}).get("meta") or {}).get("template") or (cfg or {}).get("template") or DEFAULT_TEMPLATE
