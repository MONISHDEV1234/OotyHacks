from ooty_data.gold.priority import ecology, iucn_weight, priority, rank_normalise
from ooty_models_stub.fusion import Opinion, Thresholds, fuse

TH = Thresholds()


def test_fusion_rows_of_the_bucket_table():
    a = Opinion(True, 0.9, 0.1, {"x": 40, "y": 2}, 0.1, 0.05)
    assert fuse({"audio": a}, 0.5, TH).bucket == "known"
    assert fuse({"audio": Opinion(False)}, 0.5, TH).reason == "low_quality"
    assert fuse({"audio": Opinion(True, 0.1, 0.5, {"x": 5})}, 0.5, TH).reason == "low_quality"
    assert fuse({"audio": Opinion(True, 0.9, 0.1, {"x": 40}, 0.1, 0.9)}, 0.5, TH).bucket == "noise"
    assert fuse({"audio": Opinion(True, 0.9, 0.1, {"x": 3}, 0.9, 0.1)}, 0.5, TH).bucket == "unfamiliar"
    r = fuse({"audio": a, "image": Opinion(True, 0.9, 0.1, {"y": 40}, 0.1, 0.05)}, 0.5, TH)
    assert (r.bucket, r.reason, r.co_occurrence_hint) == ("ambiguous", "conflict", True)
    m = fuse({"audio": Opinion(True, 0.9, 0.1, {"x": 10, "y": 10}, 0.1, 0.05)}, 0.5, TH)
    assert m.reason in ("low_margin", "high_uncertainty")


def test_missing_modality_is_vacuous():
    a = Opinion(True, 0.9, 0.1, {"x": 40, "y": 2}, 0.1, 0.05)
    alone = fuse({"audio": a}, 0.5, TH)
    with_missing = fuse({"audio": a, "image": Opinion(False, 0, 1, {"y": 50})}, 0.5, TH)
    assert with_missing.weights["image"] == 0
    assert abs(alone.uncertainty - with_missing.uncertainty) < 1e-9 and with_missing.bucket == "known"


def test_priority_and_weights():
    p = priority(1, 1, 1, 0, 1, 1, 1)
    assert p["score"] == 100
    assert priority(0, 1, 1, 0, 1, 1, 1)["score"] == 0  # P_bio scales everything
    assert iucn_weight("EN") == 0.8 and iucn_weight(None) == 0.7
    assert rank_normalise([5, 1, 5]) == [0.75, 0.0, 0.75]


def test_ecology_flags_only():
    e = ecology(2400, 6, (500, 1800), [10] * 12, 0)
    assert set(e["flags"]) == {"range_anomaly", "never_recorded_here"} and 0 <= e["plausibility"] < 0.2
    ok = ecology(1200, 6, (500, 1800), [10] * 12, 30)
    assert ok["flags"] == [] and ok["plausibility"] > 0.8
