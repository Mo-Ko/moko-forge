import verify


def test_english_tells_still_fire():
    hits = verify.scan_language({"b1": "We seamlessly leverage this."}, "en")
    assert hits


def test_german_tells_fire_for_de():
    hits = verify.scan_language(
        {"b1": "Nahtlos und revolutionär — tauchen Sie ein."}, "de")
    assert hits


def test_english_only_tells_do_not_fire_for_de():
    # "delve" is an English tell; in a German scan it must not fire.
    assert verify.scan_language({"b1": "Wir delven hinein."}, "de") == []


def test_unknown_language_scans_nothing():
    # fr has no tell list: scan returns no hits; the CALLER is responsible
    # for stamping a visible warning via tells_known (checked below).
    assert verify.scan_language({"b1": "Bonjour."}, "fr") == []


def test_tells_known():
    assert verify.tells_known("en")
    assert verify.tells_known("de")
    assert not verify.tells_known("fr")


def test_unknown_language_warning_is_not_silent():
    # main()'s call site routes the not-tells_known(...) case through
    # Report.check(..., fatal=False) rather than a bare stamp_warn, so it
    # lands in report.warnings and the run's final summary says "Passed
    # with N warning(s)" instead of the silent "All checks passed." that
    # the requirement forbids. This exercises the same Report.check
    # contract the call site relies on, since the call site itself lives
    # inline in main() and isn't separately callable.
    report = verify.Report()
    report.check(False, "language", "no tell list for 'fr' — scan skipped", fatal=False)
    assert "language" in report.warnings
    assert not report.failures
