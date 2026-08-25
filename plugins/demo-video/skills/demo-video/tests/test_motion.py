import hashlib

import build


def test_wants_drift_defaults_off():
    assert build.wants_drift({"id": "b1"}, {}) is False
    assert build.wants_drift({"id": "b1"}, {"motion": "off"}) is False


def test_wants_drift_config_enables():
    assert build.wants_drift({"id": "b1"}, {"motion": "drift"}) is True


def test_wants_drift_beat_overrides_config():
    cfg = {"motion": "drift"}
    assert build.wants_drift({"id": "b1", "motion": False}, cfg) is False
    assert build.wants_drift({"id": "b1", "motion": "off"}, cfg) is False
    assert build.wants_drift({"id": "b1", "motion": True}, {}) is True
    assert build.wants_drift({"id": "b1", "motion": "drift"}, {}) is True


def test_drift_filter_is_deterministic():
    a = build.drift_filter("02-problem", "MockGen", 6.4)
    b = build.drift_filter("02-problem", "MockGen", 6.4)
    assert a == b


def test_drift_filter_direction_varies_with_beat_id():
    # Find two ids whose seeded direction differs, so both branches are real.
    seen = {build.drift_filter(f"beat-{i}", "MockGen", 5.0)[1] for i in range(16)}
    assert seen == {"drift in", "drift out"}


def test_drift_filter_direction_matches_seed_hash():
    seed, bid = "MockGen", "03-payoff"
    digest = hashlib.sha256(f"{seed}:{bid}:drift".encode()).digest()
    _, note = build.drift_filter(bid, seed, 5.0)
    assert note == ("drift in" if digest[0] % 2 == 0 else "drift out")


def test_drift_filter_normalises_by_captured_frames():
    f, _ = build.drift_filter("b1", "s", 6.4)
    # 6.4s at the module's 30fps: the ramp must span the raw clip's frames,
    # counted via zoompan's input-frame variable (`in`, not `on` — the clip is
    # a video, and the expression runs before any setpts slowdown).
    assert f"(in/{int(6.4 * build.FPS)})" in f
    assert f.startswith("zoompan=")
    assert f"s={build.W}x{build.H}" in f
