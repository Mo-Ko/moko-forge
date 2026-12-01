"""Built-in and user CV templates."""
import json
from pathlib import Path

import pytest

import configure
import lib
import render
import templates
import verify


@pytest.fixture
def cfg(tmp_path):
    configure.main(["--workspace", str(tmp_path / "ws"), "--market", "default"])
    return lib.load_config()


def make_user_template(cfg, name, meta, css="", cv=None):
    d = Path(cfg["workspace"]) / "templates" / name
    d.mkdir(parents=True)
    (d / "template.json").write_text(json.dumps({"name": name, **meta}))
    (d / "styles.css").write_text(css)
    if cv is not None:
        (d / "cv.html.j2").write_text(cv)
    return d


def test_builtins_listed():
    assert lib.builtin_template_names() == ["classic", "compact", "minimal", "modern"]


def test_default_template_in_config(cfg):
    assert cfg["template"] == "classic"


def test_configure_rejects_unknown_template(cfg):
    assert configure.main(["--template", "nope"]) == 1
    assert configure.main(["--template", "modern"]) == 0
    assert lib.load_config()["template"] == "modern"


def test_chain_follows_extends_and_css_layers_parent_first(cfg):
    chain = lib.template_chain("modern", cfg)
    assert [d.name for d in chain] == ["modern", "classic", "_base"]
    css = lib.template_css(chain)
    assert css.index("Single column on purpose") < css.index("modern: overrides classic")


def test_user_template_overrides_builtin_of_same_name(cfg):
    d = make_user_template(cfg, "classic", {"extends": None}, "/* mine */")
    assert lib.find_template("classic", cfg) == d


def test_extends_loop_detected(cfg):
    make_user_template(cfg, "a", {"extends": "b"})
    make_user_template(cfg, "b", {"extends": "a"})
    with pytest.raises(lib.TemplateError):
        lib.template_chain("a", cfg)


def test_labels_rename_headings(cfg):
    chain = lib.template_chain("minimal", cfg)
    assert lib.template_labels(chain)["summary"] == "Profile"
    assert lib.template_headings(chain)[0] == "Profile"


def test_per_application_template_override(cfg):
    assert lib.selected_template(cfg, {"meta": {"template": "compact"}}) == "compact"
    assert lib.selected_template(cfg, {"meta": {}}) == "classic"


def test_minimal_never_shows_photo(app_dir, profile, tmp_path):
    photo = tmp_path / "p.svg"
    photo.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>')
    html = Path(render.render(app_dir, profile, "de", str(photo), pdf=False, template="minimal")["cv_html"]).read_text()
    assert "<img" not in html and "<h2>Profile</h2>" in html


# --- check -----------------------------------------------------------------

@pytest.mark.parametrize("name", lib.builtin_template_names())
def test_every_builtin_passes_check(name, cfg, tmp_path):
    pytest.importorskip("weasyprint")
    report = templates.check(name, cfg, "de", tmp_path / name)
    assert report["ok"], report["errors"]


def test_check_rejects_multi_column(cfg, tmp_path):
    make_user_template(cfg, "twocol", {"extends": "classic"}, "section { column-count: 2; }")
    report = templates.check("twocol", cfg, "default", tmp_path / "out")
    assert not report["ok"]
    assert any("multi-column" in e for e in report["errors"])


def test_check_rejects_tables(cfg, tmp_path):
    base = (lib.BASE_TEMPLATE / "cv.html.j2").read_text()
    make_user_template(cfg, "tabled", {"extends": "classic"}, cv=base.replace("<body", "<table><tr><td>x</td></tr></table><body", 1))
    report = templates.check("tabled", cfg, "default", tmp_path / "out")
    assert any("tables" in e for e in report["errors"])


def test_check_catches_hidden_experience(cfg, tmp_path):
    pytest.importorskip("weasyprint")
    make_user_template(cfg, "hider", {"extends": "classic"}, ".entry ul { display: none; }")
    report = templates.check("hider", cfg, "default", tmp_path / "out")
    assert any("not extractable" in e for e in report["errors"])


def test_check_custom_markup_with_declared_headings(cfg, tmp_path):
    pytest.importorskip("weasyprint")
    base = (lib.BASE_TEMPLATE / "cv.html.j2").read_text().replace("{{ labels.experience }}", "Work History")
    make_user_template(cfg, "renamed", {"extends": "classic", "headings":
                       ["Summary", "Skills", "Work History", "Projects", "Education", "Certifications", "Languages"]},
                       cv=base)
    report = templates.check("renamed", cfg, "default", tmp_path / "out")
    assert report["ok"], report["errors"]


def test_scaffold_creates_layered_template(cfg):
    d = templates.scaffold("mine", cfg, "modern", full=True)
    assert lib.template_meta(d)["extends"] == "modern"
    assert (d / "cv.html.j2").exists() and (d / "styles.css").exists()
    with pytest.raises(lib.TemplateError):
        templates.scaffold("mine", cfg, "modern", full=False)


def test_render_uses_application_template_and_verify_uses_its_headings(app_dir, profile, cfg):
    pytest.importorskip("weasyprint")
    p = app_dir / "application.json"
    app = json.loads(p.read_text())
    app["meta"]["template"] = "minimal"
    p.write_text(json.dumps(app))
    out = render.render(app_dir, profile, "default", cfg=cfg)
    assert out["template"] == "minimal"
    assert verify.verify(app_dir, profile, stage="final", cfg=cfg)["ok"]
