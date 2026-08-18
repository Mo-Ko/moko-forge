import narrate

CATALOG = ["de_DE-thorsten-high", "de_DE-eva_k-x_low", "en_US-lessac-medium"]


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
