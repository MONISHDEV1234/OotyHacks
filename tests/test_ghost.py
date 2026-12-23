from __future__ import annotations

import itertools
import json

import numpy as np
import pandas as pd
import pytest

from ooty_ml.ghost.adapter import preds_to_detector_outputs
from ooty_ml.ghost.data import load_ghost
from ooty_ml.ghost.decisions import select_sites
from ooty_ml.ghost.occupancy import hmm_posterior

WAVES = ["W0", "W1", "W2", "W3"]


def _simulate(root, n_sites=30, n_species=3, reps=8, seed=0, messy=True):
    """Small Ghost-Population-like dataset: true occupancy chains, imperfect detection,
    F2 firmware with more false positives, dead sensors, and the organisers' kinds of mess."""
    rng = np.random.default_rng(seed)
    regions = ["NORTH", "CENTRAL", "SOUTH"]
    sites = pd.DataFrame({
        "site_id": [f"SITE-{i + 1:03d}" for i in range(n_sites)],
        "region": [regions[i % 3] for i in range(n_sites)],
        "elevation_m": rng.integers(600, 2000, n_sites),
        "initial_canopy": rng.uniform(0.3, 0.95, n_sites).round(3),
        "initial_isolation": rng.uniform(0, 1, n_sites).round(3),
        "audit_cost": rng.integers(1, 6, n_sites),
    })
    species = pd.DataFrame({
        "species_id": [f"SP{k + 1:02d}" for k in range(n_species)],
        "guild": ["canopy_bird", "amphibian", "ground_mammal"][:n_species],
        "audio_suitability": rng.uniform(0.3, 0.9, n_species).round(3),
        "camera_suitability": rng.uniform(0.3, 0.9, n_species).round(3),
        "conservation_weight": rng.integers(1, 5, n_species),
    })
    hab, ref, surv, det = [], [], [], []
    for _, s in sites.iterrows():
        canopy = s.initial_canopy
        for w in WAVES:
            canopy = float(np.clip(canopy - (0.05 if s.region == "CENTRAL" else 0) + rng.normal(0, 0.02), 0, 1))
            hab.append([s.site_id, w, round(canopy, 3), round(rng.uniform(0, 1), 3), round(rng.uniform(0, 1), 3),
                        round(rng.uniform(0, 1), 3)])
        for _, sp in species.iterrows():
            z = rng.random() < 0.3 + 0.4 * s.initial_canopy
            for wi, w in enumerate(WAVES):
                if wi:
                    z = (rng.random() < 0.85) if z else (rng.random() < 0.15)
                ref.append([s.site_id, sp.species_id, w, int(z)])
    ref = pd.DataFrame(ref, columns=["site_id", "species_id", "wave", "occupied"])
    occ = ref.set_index(["site_id", "species_id", "wave"]).occupied
    for _, s in sites.iterrows():
        for wi, w in enumerate(WAVES):
            for r in range(1, reps + 1):
                sid = f"{s.site_id}-{w}-V{r:02d}"
                mod = "audio" if r % 2 else "camera"
                fw = "F2" if (wi >= 2 and s.region == "SOUTH") else "F1"
                active = 0 if rng.random() < 0.05 else int(rng.integers(20, 60))
                surv.append([sid, s.site_id, w, r, mod, 60, active, round(rng.uniform(0, 1), 3),
                             round(rng.uniform(0, 1), 3), round(rng.uniform(0, 1), 3), fw,
                             ["dawn", "day", "night"][r % 3]])
                for _, sp in species.iterrows():
                    if active == 0:
                        det.append([sid, sp.species_id, "", "", ""])
                        continue
                    z = occ[(s.site_id, sp.species_id, w)]
                    p = 0.25 if z else (0.09 if fw == "F2" else 0.04)
                    hit = rng.random() < p
                    score = float(np.clip(rng.normal(0.75 if hit else 0.2, 0.12), 0, 1))
                    if hit:
                        score = max(score, 0.51)
                    else:
                        score = min(score, 0.5)
                    det.append([sid, sp.species_id, int(score > 0.5), round(score, 4), int(rng.poisson(2)) if hit else 0])
    hab = pd.DataFrame(hab, columns=["site_id", "wave", "canopy_fraction", "fragmentation", "disturbance_index",
                                     "water_availability"])
    surv = pd.DataFrame(surv, columns=["survey_id", "site_id", "wave", "replicate", "modality", "scheduled_minutes",
                                       "active_minutes", "noise_index", "obstruction_index", "rain_index",
                                       "firmware", "time_of_day"])
    det = pd.DataFrame(det, columns=["survey_id", "species_id", "reported_detection", "model_score", "event_count"])
    if messy:
        surv.loc[0, "site_id"] = " " + surv.loc[0, "site_id"].lower() + " "
        surv.loc[1, "noise_index"] = 1.27
        surv.loc[2, "active_minutes"] = -5
        surv = pd.concat([surv, surv.iloc[[3]]])
        det = det.astype(object)
        det.loc[5, "species_id"] = " sp01 "
        live = det.index[det.reported_detection.astype(str) == "0"][:3]
        det.loc[live[0], "reported_detection"] = "false"
        det.loc[live[1], "model_score"] = "NULL"
        det.loc[live[2], "model_score"] = "19.93%"
        det = pd.concat([det, det.iloc[[7]]])
        hab.loc[0, "canopy_fraction"] = -0.25
    cal = set(sites.site_id[: n_sites // 2])
    ref = ref[ref.site_id.isin(cal)]
    root.mkdir(parents=True, exist_ok=True)
    for name, df in [("sites", sites), ("species", species), ("habitat_by_wave", hab), ("reference_occupancy", ref),
                     ("surveys", surv), ("detector_outputs", det)]:
        df.to_csv(root / f"{name}.csv", index=False)
    return root


def test_cleaning_repairs_known_mess(tmp_path):
    g = load_ghost(_simulate(tmp_path / "d"))
    assert g.surveys.site_id.str.match(r"^SITE-\d{3}$").all()
    assert g.surveys.survey_id.is_unique
    assert not g.detections.duplicated(["survey_id", "species_id"]).any()
    assert g.surveys.noise_index.dropna().between(0, 1).all()
    assert (g.surveys.active_minutes.dropna() >= 0).all()
    assert g.detections.model_score.dropna().between(0, 1).all()
    assert set(g.detections.reported_detection.dropna().unique()) <= {0.0, 1.0}
    assert g.habitat[["canopy_fraction", "fragmentation"]].notna().all().all()
    for k in ("surveys.exact_duplicates_dropped", "detections.model_score.percent_strings",
              "detections.reported_detection.word_booleans", "surveys.dead_sessions_zero_active_minutes"):
        assert g.issues.get(k, 0) > 0, k
    assert set(g.cal_sites).isdisjoint(g.blind_sites)


def test_hmm_matches_brute_force():
    rng = np.random.default_rng(1)
    n = 5
    pi0, t01, t11 = rng.uniform(0.1, 0.9, n), rng.uniform(0.05, 0.5, (n, 3)), rng.uniform(0.5, 0.95, (n, 3))
    llr = rng.normal(0, 2, (n, 4))
    marg, paths = hmm_posterior(pi0, t01, t11, llr, 0.7)
    for i in range(n):
        tot, m = 0.0, np.zeros(4)
        for z in itertools.product([0, 1], repeat=4):
            p = pi0[i] if z[0] else 1 - pi0[i]
            for t in range(1, 4):
                q = t11[i, t - 1] if z[t - 1] else t01[i, t - 1]
                p *= q if z[t] else 1 - q
            p *= np.exp(0.7 * llr[i] @ np.array(z))
            tot += p
            m += p * np.array(z)
        np.testing.assert_allclose(marg[i], m / tot, rtol=1e-6)
    np.testing.assert_allclose(paths.sum(axis=1), 1.0)


def test_select_sites_is_optimal_and_feasible():
    rng = np.random.default_rng(2)
    ids = [f"SITE-{i:03d}" for i in range(12)]
    sites = pd.DataFrame({"site_id": ids, "region": ["N", "C", "S"] * 4, "audit_cost": rng.integers(1, 6, 12)})
    vals = pd.Series(rng.uniform(1, 10, 12), index=ids)
    pick = select_sites(vals, sites, budget=12, min_per_region=2)
    assert pick.audit_cost.sum() <= 12
    assert (pick.region.value_counts() >= 2).all() and pick.region.nunique() == 3
    best = 0.0
    c = sites.set_index("site_id").audit_cost
    r = sites.set_index("site_id").region
    for mask in itertools.product([0, 1], repeat=12):
        chosen = [i for i, m in zip(ids, mask, strict=True) if m]
        if c[chosen].sum() <= 12 and all((r[chosen] == x).sum() >= 2 for x in "NCS"):
            best = max(best, vals[chosen].sum())
    assert vals[pick.site_id].sum() == pytest.approx(best)


def test_adapter_builds_full_detector_grid():
    preds = pd.DataFrame({"observation_id": ["a", "b", "c", "d"], "bucket": ["known", "known", "noise", "known"],
                          "closest_known": ["x", "x", "y", "y"], "calibrated_prob": [0.9, 0.6, 0.99, 0.3]})
    sessions = pd.DataFrame({"observation_id": ["a", "b", "c", "d"], "survey_id": ["S1", "S1", "S1", "S2"]})
    smap = pd.DataFrame({"closest_known": ["x", "y"], "species_id": ["SP01", "SP02"]})
    out = preds_to_detector_outputs(preds, sessions, smap).set_index(["survey_id", "species_id"])
    assert len(out) == 4
    assert out.loc[("S1", "SP01")].tolist() == [1, 0.9, 2]
    assert out.loc[("S1", "SP02")].tolist() == [0, 0.0, 0]  # noise file carries no evidence
    assert out.loc[("S2", "SP02")].tolist() == [0, 0.3, 0]
    assert out.loc[("S2", "SP01")].tolist() == [0, 0.0, 0]


def test_run_ghost_end_to_end_and_blind_isolation(tmp_path, monkeypatch):
    from ooty_ml.ghost import occupancy, run

    data = _simulate(tmp_path / "d", n_sites=30)
    seen = []
    orig = occupancy.SessionEvidence.fit

    def spy(self, sessions, seed=0):
        seen.append(set(sessions.site_id))
        return orig(self, sessions, seed)

    monkeypatch.setattr(occupancy.SessionEvidence, "fit", spy)
    m = run.run_ghost(data, tmp_path / "out", folds=3, budget=30, log=lambda *a: None)
    blind = set(load_ghost(data).blind_sites)
    assert seen and all(s.isdisjoint(blind) for s in seen)
    for f in ("occupancy_probabilities.csv", "trends.csv", "regions.csv", "field_verification.csv", "metrics.json",
              "report.md", "cleaning_issues.json"):
        assert (tmp_path / "out" / f).exists(), f
    occ = pd.read_csv(tmp_path / "out" / "occupancy_probabilities.csv")
    assert occ.p_occupied.between(0, 1).all()
    assert set(occ[occ.split == "BLIND"].site_id) == blind
    chosen = m["chosen_variant"]
    assert m["occupancy"][chosen]["acc@0.5"] > m["occupancy"]["naive_any_detection"]["acc@0.5"]
    picks = pd.read_csv(tmp_path / "out" / "field_verification.csv")
    assert picks.audit_cost.sum() <= 30 and set(picks.site_id) <= blind
    json.loads((tmp_path / "out" / "metrics.json").read_text())
