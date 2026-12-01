import json
from pathlib import Path

import pytest

import configure
import lib
import render
import tracker
import verify
from conftest import edit_app


# --- lib -------------------------------------------------------------------

def test_sanitize_filename_strips_path_characters():
    assert lib.sanitize_filename('A/B: "C"?') == "A_B_ _C__"
    assert lib.sanitize_filename("   ") == "untitled"


def test_unique_path_counts_up(tmp_path):
    p = tmp_path / "cv.pdf"
    assert lib.unique_path(p) == p
    p.write_text("x")
    assert lib.unique_path(p).name == "cv_1.pdf"


# --- configure -------------------------------------------------------------

def test_configure_creates_workspace_and_copies_photo(tmp_path):
    photo = tmp_path / "me.JPG"
    photo.write_bytes(b"\xff\xd8")
    ws = tmp_path / "hunt"
    assert configure.main(["--workspace", str(ws), "--market", "de", "--photo", str(photo), "--city", "Berlin"]) == 0
    cfg = lib.load_config()
    assert cfg["market"] == "de" and cfg["city"] == "Berlin"
    assert Path(cfg["photo"]) == ws / "profile" / "photo.jpg"
    assert (ws / "applications").is_dir()
    assert (ws / "applications.csv").read_text().startswith("date,company")


def test_configure_requires_workspace_first_time():
    with pytest.raises(SystemExit):
        configure.main(["--market", "de"])


# --- tracker ---------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "https://www.linkedin.com/jobs/view/1234567890/?trk=public_jobs",
    "https://de.linkedin.com/jobs/view/senior-backend-engineer-at-shipwise-1234567890",
    "https://www.linkedin.com/jobs/search/?currentJobId=1234567890&keywords=backend",
])
def test_linkedin_variants_collapse_to_job_id(url):
    assert tracker.normalize_url(url) == "linkedin.com/jobs/view/1234567890"


def test_tracking_params_ignored_real_params_kept():
    a = tracker.normalize_url("https://jobs.example.com/p/42?utm_source=x&gh_jid=7")
    b = tracker.normalize_url("jobs.example.com/p/42/?gh_jid=7")
    assert a == b
    assert tracker.normalize_url("https://x.com/p?gh_jid=8") != tracker.normalize_url("https://x.com/p?gh_jid=7")


def test_tracker_duplicate_and_status(tmp_path):
    csv = tmp_path / "a.csv"
    url = "https://jobs.example.com/p/42"
    assert tracker.main(["--csv", str(csv), "check", url]) == 0
    assert tracker.main(["--csv", str(csv), "add", "--company", "X", "--position", "Y", "--url", url]) == 0
    assert tracker.main(["--csv", str(csv), "check", url + "?utm_medium=mail"]) == tracker.DUPLICATE
    assert tracker.main(["--csv", str(csv), "add", "--company", "X", "--position", "Y", "--url", url]) == tracker.DUPLICATE
    assert tracker.main(["--csv", str(csv), "status", url, "applied"]) == 0
    assert tracker.read_rows(csv)[0]["status"] == "applied"


# --- render formatting -----------------------------------------------------

def test_dates_per_market():
    assert render.fmt_range("2021-03", None, "default") == "Mar 2021 - Present"
    assert render.fmt_range("2021-03", "2022-11", "de") == "03.2021 - 11.2022"
    assert render.fmt_month(None, "de") == "heute"
    assert render.letter_date("2026-12-01", "de", "München") == "München, 01.12.2026"
    assert render.letter_date("2026-12-01", "default", None) == "1 December 2026"


def test_render_html_has_profile_contacts_and_no_photo_by_default(app_dir, profile):
    out = render.render(app_dir, profile, "default", photo=None, pdf=False)
    html = Path(out["cv_html"]).read_text()
    assert "alex.morgan@example.com" in html
    assert "<img" not in html
    assert "Mar 2021 - Present" in html
    letter = Path(out["letter_html"]).read_text()
    assert "1 December 2026" in letter and "Kind regards" in letter


def test_photo_only_in_de_market(app_dir, profile, tmp_path):
    photo = tmp_path / "p.png"
    # 1x1 PNG
    photo.write_bytes(bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                                    "1f15c4890000000d49444154789c6300010000050001"
                                    "0d0a2db40000000049454e44ae426082"))
    de = Path(render.render(app_dir, profile, "de", photo=str(photo), pdf=False)["cv_html"]).read_text()
    en = Path(render.render(app_dir, profile, "default", photo=str(photo), pdf=False)["cv_html"]).read_text()
    assert "<img" in de and "<img" not in en


# --- verify: style + facts -------------------------------------------------

def test_fixture_passes_style_and_facts(app_dir, profile):
    report = verify.verify(app_dir, profile, skip_ats=True)
    assert report["errors"] == [], report["errors"]


@pytest.mark.parametrize("mutate, expect", [
    (lambda d: d["cv"].__setitem__("summary", d["cv"]["summary"] + " Fast — and safe."), "em dash"),
    (lambda d: d["letter"]["paragraphs"].insert(0, "I am writing to express my interest."), "stock phrase"),
    (lambda d: d["cv"]["experience"][0]["bullets"].append("Saved 75% of cloud spend."), "number '75'"),
    (lambda d: d["cv"]["experience"][0].__setitem__("company", "Zalando"), "not in profile"),
    (lambda d: d["cv"]["experience"][0].__setitem__("title", "Staff Engineer"), "title"),
    (lambda d: d["cv"]["experience"][1].__setitem__("end", "2021-06"), "dates"),
    (lambda d: d["cv"]["skills"][0]["items"].append("Rust"), "'Rust' appears nowhere"),
    (lambda d: d["cv"]["languages"][1].__setitem__("proficiency", "C1"), "level"),
    (lambda d: d["cv"].__setitem__("headline", "Engineer [insert specialty]"), "placeholder"),
])
def test_violations_are_errors(app_dir, profile, mutate, expect):
    edit_app(app_dir, mutate)
    report = verify.verify(app_dir, profile, skip_ats=True)
    assert not report["ok"]
    assert any(expect in e for e in report["errors"]), report["errors"]


def test_allowed_numbers_escape_hatch(app_dir, profile):
    def add(d):
        d["cv"]["summary"] += " Shipped 12 releases."
        d["meta"]["allowed_numbers"] = ["12"]
    edit_app(app_dir, add)
    assert verify.verify(app_dir, profile, skip_ats=True)["ok"]


def test_repeated_openers_warn(app_dir, profile):
    def same(d):
        d["cv"]["experience"][0]["bullets"] = [f"Built thing {n}." for n in (6, 4, 2)]
    edit_app(app_dir, same)
    report = verify.verify(app_dir, profile, skip_ats=True)
    assert any("start with 'built'" in w for w in report["warnings"])


def test_legacy_dates_field_supported(app_dir, profile):
    for e in profile["experience"]:
        end = e.pop("end")
        e["dates"] = f"{e.pop('start')} - {end or 'Present'}"
    assert verify.verify(app_dir, profile, skip_ats=True)["ok"]


# --- full pipeline: real PDF, read back ------------------------------------

def test_pdf_roundtrip_passes_ats(app_dir, profile):
    pytest.importorskip("weasyprint")
    render.render(app_dir, profile, "default", pdf=True)
    report = verify.verify(app_dir, profile)
    assert report["ok"], report["errors"]
    assert report["metrics"]["cv_pages"] <= 2
    assert report["metrics"]["letter_pages"] == 1
    assert report["metrics"]["must_have_coverage"] == 1.0


# --- tracker: CSV formula injection -----------------------------------------

@pytest.mark.parametrize("evil", ["=HYPERLINK(\"http://x\",\"y\")", "+1+1", "-2+3", "@SUM(A1)",
                                  "\tTab", "＝cmd|' /C calc'!A0"])
def test_untrusted_cells_cannot_become_formulas(tmp_path, evil):
    csv_path = tmp_path / "a.csv"
    tracker.add(csv_path, evil, evil, "https://jobs.example.com/p/1")
    row = tracker.read_rows(csv_path)[0]
    assert row["company"] == "'" + evil and row["position"] == "'" + evil
    # Rewriting via status keeps them neutralized and does not double-prefix.
    tracker.set_status(csv_path, "https://jobs.example.com/p/1", "applied")
    row = tracker.read_rows(csv_path)[0]
    assert row["company"] == "'" + evil and row["status"] == "applied"


def test_normal_cells_unchanged(tmp_path):
    csv_path = tmp_path / "a.csv"
    tracker.add(csv_path, "Acme GmbH", "Backend Engineer", "https://jobs.example.com/p/1", "0.89")
    row = tracker.read_rows(csv_path)[0]
    assert (row["company"], row["score"]) == ("Acme GmbH", "0.89")
