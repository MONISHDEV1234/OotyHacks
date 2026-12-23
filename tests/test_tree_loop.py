"""Tests for the tree + loop pieces: feature cache, group step, cross-checks, explanations, taxonomy."""

import json

import numpy as np
import pandas as pd

from ooty_ml.context_model import ContextIndex, drop_isolated
from ooty_ml.crosscheck import DEFAULT_PARAMS, Context, apply_crosscheck, read_meta
from ooty_ml.explain import add_explanations, check_explanations, explain_row
from ooty_ml.extract import FeatureCache
from ooty_ml.groups import GroupStep, apply_group_step, perch_group_vote
from ooty_ml.taxonomy_table import clean, curated_row


def test_feature_cache_roundtrip_and_tag_isolation(tmp_path):
    fc = FeatureCache(tmp_path)
    fc.put("audio", "tagA", "ab" * 20, {"emb": np.ones((2, 3), np.float32), "q_keys": np.array(["x"])})
    hit = fc.get("audio", "tagA", "ab" * 20)
    assert hit is not None and hit["emb"].shape == (2, 3) and str(hit["q_keys"][0]) == "x"
    assert fc.get("audio", "tagB", "ab" * 20) is None  # other encoder settings never read stale features
    assert FeatureCache(None).get("audio", "tagA", "ab" * 20) is None


class _Clf:
    def __init__(self, p):
        self.p = np.asarray(p)

    def predict_proba(self, x):
        return self.p[None, :]


def _gs(p, **params):
    head = {"clf": _Clf(p), "groups": ["Amphibia", "Aves", "Mammalia"],
            "species_group": {"frog_a": "Amphibia", "frog_b": "Amphibia", "boar": "Mammalia"}}
    return GroupStep(head, {"enabled": True, **params}, ["frog_a", "frog_b", "boar"])


def test_group_step_stop_rules():
    logits, probs = np.array([2.0, 1.0, 0.0]), np.array([0.6, 0.3, 0.1])
    # bird group has no known species -> unfamiliar bird
    _, b, r, g, _, _ = apply_group_step(_gs([0.1, 0.8, 0.1], tau_no_species=0.5), np.zeros(4), logits, 1.0, probs, "known", "confident")
    assert (b, r, g) == ("unfamiliar_biological", "group_without_known_species", "Aves")
    # unsure group -> stop
    _, b, r, _, _, _ = apply_group_step(_gs([0.45, 0.1, 0.45], tau_group=0.6), np.zeros(4), logits, 1.0, probs, "known", "confident")
    assert (b, r) == ("unfamiliar_biological", "group_unsure")
    # specialist keeps species inside the group and the result stays a joint probability
    p2, b, _, g, pg, _ = apply_group_step(_gs([0.9, 0.05, 0.05]), np.zeros(4), logits, 1.0, probs, "known", "confident")
    assert b == "known" and g == "Amphibia" and p2[2] == 0 and abs(p2.sum() - pg) < 1e-9
    # noise is never overridden
    _, b, _, _, _, _ = apply_group_step(_gs([0.1, 0.8, 0.1]), np.zeros(4), logits, 1.0, probs, "noise", "noise")
    assert b == "noise"


def test_perch_group_vote():
    lab = np.array([0, 1, 1, -1], dtype=np.int16)  # perch label -> group
    v = perch_group_vote(lab, np.array([[1, 2, 0, 3]]), np.array([[3.0, 2.0, 0.0, 5.0]]), 2, k=4)
    assert v.argmax() == 1 and abs(v.sum() - 1) < 1e-9


SP_TAX = {"sus_scrofa": {"species": "Sus scrofa"}, "wild_boar": {"species": "Sus scrofa"},
          "gaur": {"species": "Bos gaurus"}, "muntiacus": {"scientific_name": "Muntiacus"}}


def _row(fp, mod, bucket, sp, p):
    return {"file_path": fp, "modality": mod, "bucket": bucket, "reason": "confident" if bucket == "known" else "novel",
            "closest_known": sp, "calibrated_prob": p, "species": sp if bucket == "known" else "", "genus": "", "predicted_species": ""}


def test_event_rules_use_scientific_names_and_resolve_conflicts():
    df = pd.DataFrame([
        _row("/a/e1.wav", "audio", "known", "sus_scrofa", 0.9), _row("/a/e1.jpg", "image", "known", "wild_boar", 0.8),   # agree
        _row("/a/e2.wav", "audio", "known", "sus_scrofa", 0.6), _row("/a/e2.jpg", "image", "known", "gaur", 0.95),       # conflict
        _row("/a/e3.wav", "audio", "unfamiliar_biological", "sus_scrofa", 0.4), _row("/a/e3.jpg", "image", "known", "wild_boar", 0.9),
    ])
    meta = pd.DataFrame({"file": ["e1.wav", "e1.jpg", "e2.wav", "e2.jpg", "e3.wav", "e3.jpg"], "event_id": ["1", "1", "2", "2", "3", "3"]})
    p = json.loads(json.dumps(DEFAULT_PARAMS))
    p.update(event_conflict_enabled=True, event_promote_enabled=True)
    x = apply_crosscheck(df, meta, Context({"audio": {}, "image": {}}, None), p, SP_TAX)
    assert list(x["cross_check"][:2]) == ["sound_and_camera_agree"] * 2
    assert x.at[2, "bucket"] == "ambiguous" and x.at[3, "bucket"] == "known"  # more confident call stands
    assert x.at[4, "bucket"] == "known" and x.at[4, "reason"] == "confirmed_by_other_modality"


def test_meta_matching_prefers_paths_over_duplicate_names(tmp_path):
    csv = tmp_path / "m.csv"
    pd.DataFrame({"file": ["/x/a/img.jpg", "/x/b/img.jpg"], "lat": ["10", "50"], "lon": ["77", "-80"]}).to_csv(csv, index=False)
    meta = read_meta(csv)
    df = pd.DataFrame([_row("/x/b/img.jpg", "image", "known", "gaur", 0.9)])
    ctx = Context({"image": {"gaur": {"lat": [10.0], "lon": [77.0], "country": ["IN"], "biome": [""], "month_counts": {}}}}, None)
    x = apply_crosscheck(df, meta, ctx, json.loads(json.dumps(DEFAULT_PARAMS)), SP_TAX)
    assert x.at[0, "ecology_flag"] == "far_from_known_records" and x.at[0, "range_km"] > 10000


def test_explanations_match_bucket():
    th = {"audio": {"tau_noise": 0.7, "tau_known": 1.0, "tau_unknown": 0.0, "min_prob": 0.4, "perch_uncovered": ("cicada_x",)}}
    rows = [
        {"modality": "audio", "bucket": "known", "reason": "confident", "closest_known": "cicada_x", "calibrated_prob": 0.9,
         "p_noise": 0.1, "openset_score": 2.0, "perch_top": "Cicada x"},
        {"modality": "audio", "bucket": "unfamiliar_biological", "reason": "group_without_known_species", "closest_known": "frog_a",
         "calibrated_prob": 0.3, "p_noise": 0.1, "openset_score": 0.5, "group": "Aves", "group_prob": 0.9},
        {"modality": "audio", "bucket": "noise", "reason": "noise", "closest_known": "frog_a", "calibrated_prob": 0.3, "p_noise": 0.95},
    ]
    path, why = explain_row(rows[0], th)
    assert path.endswith("known") and "not double-checked" in why  # never claims a Perch check it could not do
    assert "bird" in explain_row(rows[1], th)[1]

    class M:
        tau_noise_a, tau_k_a, tau_u_a, tau_noise_i, tau_k_i, tau_u_i, min_prob_i = 0.7, 1.0, 0.0, 0.9, 1.0, 0.0, 0.6
        groups, perch_map = {}, {"cicada_x": []}

    out = add_explanations(pd.DataFrame(rows), M())
    assert check_explanations(out) == {"rows": 3, "path_mismatch": 0, "why_mismatch": 0, "known_species_missing": 0, "empty_why": 0}


def test_taxonomy_clean_and_curated():
    assert clean(float("nan")) == "" and clean("nan") == "" and clean(" Mammalia ") == "Mammalia"
    r = curated_row("russells_viper")
    assert r["class"] == "Squamata" and r["family"] == "Viperidae"


def _pts():
    rng = np.random.default_rng(0)
    lat = np.r_[rng.normal(45, 1, 60), rng.normal(-35, 1, 60)]
    lon = np.r_[rng.normal(-80, 1, 60), rng.normal(145, 1, 60)]
    north = [0, 0, 5, 40, 80, 90, 60, 20, 5, 0, 0, 0]   # spring/summer in the north
    south = north[6:] + north[:6]                        # same season, six months later
    return {"frog": {"lat": lat.tolist(), "lon": lon.tolist(), "country": ["US"] * 60 + ["AU"] * 60,
                     "biome": ["Temperate Broadleaf & Mixed Forests"] * 110 + ["Deserts & Xeric Shrublands"] * 10,
                     "month_counts": {"US": north, "AU": south}}}


def test_season_uses_records_near_the_file():
    ix = ContextIndex(_pts())
    p_jul_north, _, scope = ix.season_p("frog", 7, 45.0, -80.0)
    p_jul_south, _, scope_s = ix.season_p("frog", 7, -35.0, 145.0)
    assert scope == scope_s == "near" and p_jul_north > 0.1 and p_jul_south < 0.02
    assert ix.season_p("frog", 7)[2] == "all"  # no location: all countries


def test_range_and_habitat():
    ix = ContextIndex(_pts())
    assert ix.range_km("frog", 45.0, -80.0) < 300 and ix.range_km("frog", 20.0, 78.0) > 5000
    assert ix.biome_p("frog", "Temperate Broadleaf & Mixed Forests")[0] > 0.9
    assert ix.biome_p("frog", "Tropical & Subtropical Moist Broadleaf Forests")[0] < 0.01


def test_isolated_points_are_dropped():
    rng = np.random.default_rng(1)
    lat, lon = np.r_[rng.normal(45, 0.5, 50), 10.0], np.r_[rng.normal(-80, 0.5, 50), 77.0]
    keep = drop_isolated(lat, lon)
    assert keep[:50].all() and not keep[50]


def test_lookalike_vote():
    import numpy as np

    from ooty_ml.lookalikes import lookalike_vote

    known = np.eye(4, dtype=np.float32)[:2]
    la = np.eye(4, dtype=np.float32)[2:]
    share, name = lookalike_vote(np.array([0, 0, 1, 0.9], np.float32), known, la, ["Dama dama", "Bos taurus"], 2)
    assert share == 1.0 and name in {"Dama dama", "Bos taurus"}
    share, _ = lookalike_vote(np.array([1, 0.9, 0, 0], np.float32), known, la, ["a", "b"], 2)
    assert share == 0.0


def test_scene_change_static_vs_moving(tmp_path):
    import numpy as np
    from PIL import Image

    from ooty_ml.scene_change import change_scores

    rng = np.random.default_rng(0)
    bg = rng.integers(60, 200, (108, 192), dtype=np.uint8)
    for i in range(13):
        f = bg.copy()
        if i == 6:
            f[40:70, 80:120] = 255  # something appears only in the middle frame
        Image.fromarray(f).save(tmp_path / f"f{i:02d}.png")
    box = [80.0, 40.0, 120.0, 70.0]
    moving, static = change_scores([(tmp_path / "f06.png", box, 192, 108), (tmp_path / "f07.png", box, 192, 108)])
    assert moving["chg"] > 5 and static["chg"] < 1
