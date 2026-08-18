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
