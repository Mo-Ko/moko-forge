"""new_application.py, the job.json gate, and finalize.py."""
import json
import shutil
from pathlib import Path

import pytest

import configure
import finalize
import lib
import new_application
import tracker
import verify
from conftest import FIXTURES, SKILL

URL = "https://www.linkedin.com/jobs/view/1234567890/?trk=public_jobs"


@pytest.fixture
def workspace(tmp_path, profile):
    ws = tmp_path / "ws"
    configure.main(["--workspace", str(ws), "--market", "default"])
    (ws / "profile" / "career_profile.json").write_text(json.dumps(profile))
    return ws


def run_new(capsys, *args):
    rc = new_application.main(list(args))
    out = capsys.readouterr().out
    return rc, (json.loads(out) if rc == 0 else out)


# --- new_application -------------------------------------------------------

def test_new_application_creates_folder_skeleton_and_posting(workspace, tmp_path, capsys):
    posting = tmp_path / "p.txt"
    posting.write_text("We need Kafka.")
    rc, out = run_new(capsys, "--company", "Shipwise AG", "--position", "Senior Backend Engineer",
                      "--url", URL, "--posting-file", str(posting))
    assert rc == 0 and out["created"]
    d = Path(out["app_dir"])
    assert d == workspace / "applications" / "Shipwise AG_Senior Backend Engineer"
    assert (d / "posting.txt").read_text() == "We need Kafka."
    job = json.loads((d / "job.json").read_text())
    assert job["company"] == "Shipwise AG" and job["job_url"] == URL
    assert set(new_application.JOB_SKELETON) <= set(job)


def test_same_posting_reuses_folder_different_posting_gets_suffix(workspace, capsys):
    args = ["--company", "Acme", "--position", "Dev"]
    _, first = run_new(capsys, *args, "--url", "https://acme.com/jobs/1")
    _, again = run_new(capsys, *args, "--url", "https://acme.com/jobs/1?utm_source=x")
    _, other = run_new(capsys, *args, "--url", "https://acme.com/jobs/2")
    assert again["app_dir"] == first["app_dir"] and not again["created"]
    assert other["app_dir"].endswith("Acme_Dev_2")


def test_tracked_url_is_refused_unless_forced(workspace, capsys):
    tracker.add(workspace / "applications.csv", "Shipwise AG", "SBE", URL)
    rc, out = run_new(capsys, "--company", "Shipwise AG", "--position", "SBE",
                      "--url", "https://de.linkedin.com/jobs/view/x-1234567890")
    assert rc == tracker.DUPLICATE and "DUPLICATE" in out
    rc, _ = run_new(capsys, "--company", "Shipwise AG", "--position", "SBE", "--url", URL, "--force")
    assert rc == 0


# --- job gate --------------------------------------------------------------

def load_job():
    return json.loads((FIXTURES / "app_ok" / "job.json").read_text())


def test_complete_job_passes():
    assert verify.check_job(load_job()) == ([], [])


def test_skeleton_job_fails():
    errors, _ = verify.check_job(dict(new_application.JOB_SKELETON, company="A", position="B"))
    assert any("must_have_keywords" in e for e in errors)
    assert any("verdict" in e for e in errors)


@pytest.mark.parametrize("mutate, expect", [
    (lambda j: j["team_profile"]["key_anxieties"][0].update(evidence=""), "no quoted evidence"),
    (lambda j: j.update(narrative_vectors=j["narrative_vectors"][:1]), "at least two"),
    (lambda j: j.update(recommended_vector="Something else"), "recommended_vector"),
    (lambda j: j["fit"].update(verdict="maybe"), "verdict"),
])
def test_job_gate_errors(mutate, expect):
    job = load_job()
    mutate(job)
    errors, _ = verify.check_job(job)
    assert any(expect in e for e in errors), errors


def test_skip_verdict_needs_no_vectors():
    job = load_job()
    job.update(narrative_vectors=[], recommended_vector="none viable")
    job["fit"]["verdict"] = "Skip. Mandarin is required."
    assert verify.check_job(job)[0] == []
    assert verify.job_verdict(job) == "skip"


def test_verdict_prefix_longest_match():
    job = load_job()
    job["fit"]["verdict"] = "Apply with caveats: title gap"
    assert verify.job_verdict(job) == "apply with caveats"


# --- finalize --------------------------------------------------------------

@pytest.fixture
def ready_app(workspace):
    d = workspace / "applications" / "Shipwise AG_Senior Backend Engineer"
    shutil.copytree(FIXTURES / "app_ok", d)
    return d


def test_finalize_renders_records_and_tracks(ready_app, workspace, capsys):
    pytest.importorskip("weasyprint")
    assert finalize.main([str(ready_app)]) == 0
    prep = (ready_app / "prep.md").read_text()
    assert finalize.START in prep and "coverage: 100%" in prep
    assert json.loads((ready_app / "verify.json").read_text())["ok"]
    rows = tracker.read_rows(workspace / "applications.csv")
    assert len(rows) == 1 and rows[0]["score"] == "1.0"
    # Idempotent: a second run replaces the block and does not add a row.
    assert finalize.main([str(ready_app)]) == 0
    assert (ready_app / "prep.md").read_text().count(finalize.START) == 1
    assert len(tracker.read_rows(workspace / "applications.csv")) == 1


def test_finalize_refuses_on_errors_and_does_not_track(ready_app, workspace):
    pytest.importorskip("weasyprint")
    p = ready_app / "application.json"
    app = json.loads(p.read_text())
    app["cv"]["summary"] += " I cut costs by 90%."
    p.write_text(json.dumps(app))
    assert finalize.main([str(ready_app)]) == 1
    assert tracker.read_rows(workspace / "applications.csv") == []
    assert finalize.START not in (ready_app / "prep.md").read_text()


def test_finalize_requires_prep(ready_app):
    (ready_app / "prep.md").unlink()
    assert finalize.main([str(ready_app)]) == 1


def test_update_prep_replaces_handwritten_section(tmp_path):
    prep = tmp_path / "prep.md"
    prep.write_text("# X\n\n## Verify results\n- old numbers\n\n## Other\nkeep\n")
    finalize.update_prep(prep, f"{finalize.START}\nnew\n{finalize.END}")
    text = prep.read_text()
    assert "old numbers" not in text and "keep" in text and "new" in text


def test_rerun_updates_score_but_keeps_status(ready_app, workspace):
    pytest.importorskip("weasyprint")
    csv_path = workspace / "applications.csv"
    assert finalize.main([str(ready_app)]) == 0
    tracker.set_status(csv_path, URL, "interview")
    tracker.update(csv_path, url=URL, score="0.5")
    assert finalize.main([str(ready_app)]) == 0
    row = tracker.read_rows(csv_path)[0]
    assert row["score"] == "1.0" and row["status"] == "interview"
