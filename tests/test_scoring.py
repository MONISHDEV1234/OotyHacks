"""Shared open-set scoring: scores and thresholds must use the same units everywhere."""

import numpy as np
import pytest

from ooty_ml.scoring import (
    decide_bucket,
    open_set_score,
    pick_bucket_thresholds,
    thresholds_for,
)


def test_energy_is_logsumexp_not_a_similarity():
    logits = np.array([[8.0, 1.0, 0.0]])
    e = open_set_score("energy", logits, 1.0)[0]
    assert e == pytest.approx(np.log(np.exp(logits).sum()), rel=1e-6)
    assert e > 1.0  # an energy threshold can exceed 1; a cosine/MSP score cannot


def test_msp_and_knn_are_bounded():
    rng = np.random.default_rng(0)
    logits = rng.normal(size=(5, 4))
    assert np.all(open_set_score("msp", logits, 1.0) <= 1.0)
    bank = rng.normal(size=(20, 8))
    bank /= np.linalg.norm(bank, axis=1, keepdims=True)
    q = rng.normal(size=(5, 8))
    s = open_set_score("cosine_knn", logits, 1.0, emb=q, bank=bank)
    assert np.all(s <= 1.0 + 1e-9)
    with pytest.raises(ValueError):
        open_set_score("cosine_knn", logits, 1.0)


def test_thresholds_for_refuses_mismatched_units():
    good = {"audio": {"score_type": "energy", "threshold_score_type": "energy", "tau_known": 7.5, "tau_unknown": 7.0}}
    assert thresholds_for(good, "audio") == ("energy", 7.5, 7.0)
    bad = {"audio": {"score_type": "energy", "threshold_score_type": "cosine_knn", "tau_known": 0.8, "tau_unknown": 0.7}}
    with pytest.raises(ValueError):
        thresholds_for(bad, "audio")
    inverted = {"audio": {"score_type": "msp", "tau_known": 0.5, "tau_unknown": 0.9}}
    with pytest.raises(ValueError):
        thresholds_for(inverted, "audio")


def test_decide_bucket_order():
    kw = {"tau_noise": 0.7, "tau_known": 0.9, "tau_unknown": 0.5}
    assert decide_bucket(p_noise=0.8, score=0.99, **kw)[0] == "noise"
    assert decide_bucket(p_noise=0.1, score=0.95, **kw)[0] == "known"
    assert decide_bucket(p_noise=0.1, score=0.6, **kw)[0] == "ambiguous"
    assert decide_bucket(p_noise=0.1, score=0.2, **kw)[0] == "unfamiliar_biological"


def test_pick_thresholds_separates_clean_scores():
    rng = np.random.default_rng(1)
    s_known = rng.normal(5.0, 0.5, 300)
    s_unk = rng.normal(1.0, 0.5, 300)
    t = pick_bucket_thresholds(s_known, s_unk)
    assert t["tau_unknown"] <= t["tau_known"]
    assert 1.0 < t["tau_known"] < 5.0
    assert t["val_objective"] > 0.99


def _clusters(seed=0, n=40, d=16, k=4, noise_seed=None):
    centers = np.random.default_rng(seed).normal(0, 1, (k + 1, d)) * 3
    rng = np.random.default_rng(seed if noise_seed is None else noise_seed)
    X = np.concatenate([centers[i] + rng.normal(0, 0.5, (n, d)) for i in range(k)])
    y = np.repeat(np.arange(k), n).astype(str)
    U = centers[k] + rng.normal(0, 0.5, (n, d))  # an unseen class
    return X, y, U


def test_feature_scores_separate_unseen_class():
    from sklearn.metrics import roc_auc_score

    from ooty_ml.scoring import fit_feature_model, set_feature_z

    X, y, U = _clusters()
    fm = set_feature_z(fit_feature_model(X, y, k=3), X)
    for st in ("rel_maha", "knn_relmaha"):
        sk = open_set_score(st, np.zeros((len(X), 2)), 1.0, emb=X, feat_model=fm)
        su = open_set_score(st, np.zeros((len(U), 2)), 1.0, emb=U, feat_model=fm)
        assert roc_auc_score(np.r_[np.ones(len(sk)), np.zeros(len(su))], np.r_[sk, su]) > 0.95, st
    with pytest.raises(ValueError):
        open_set_score("rel_maha", np.zeros((2, 2)), 1.0, emb=X[:2])


def test_feature_model_roundtrip(tmp_path):
    from ooty_ml.scoring import fit_feature_model, load_feature_model, save_feature_model, set_feature_z

    X, y, U = _clusters(1)
    fm = set_feature_z(fit_feature_model(X, y, k=3), X)
    save_feature_model(tmp_path / "fm.npz", fm)
    fm2 = load_feature_model(tmp_path / "fm.npz")
    a = open_set_score("knn_relmaha", np.zeros((len(U), 2)), 1.0, emb=U, feat_model=fm)
    b = open_set_score("knn_relmaha", np.zeros((len(U), 2)), 1.0, emb=U, feat_model=fm2)
    np.testing.assert_allclose(a, b, rtol=1e-3, atol=1e-3)
    assert thresholds_for({"image": {"score_type": "knn_relmaha", "tau_known": 0.1, "tau_unknown": 0.0}}, "image")[0] == "knn_relmaha"


def test_lso_holds_out_species():
    from ooty_ml.openset_lso import lso_scores

    X, y, U = _clusters(2, k=6)
    Xv, yv, Uv = _clusters(2, k=6, noise_seed=3)
    res = lso_scores(X, y, Xv, yv, Uv, ["msp", "knn_relmaha"], folds=3)
    assert res["knn_relmaha"]["lso_auroc"] > 0.9
    assert len(res["knn_relmaha"]["known_oof"]) == 2 * len(Xv)  # each known is scored in the folds that keep its species
    assert len(res["knn_relmaha"]["unknown_oof"]) == len(Xv) + len(Uv)


def test_resolve_device_respects_request():
    pytest.importorskip("torch")
    from ooty_ml.runtime import resolve_device

    assert resolve_device("cpu") == ("cpu", "requested")
    dev, _ = resolve_device("auto")
    assert dev in ("cpu", "cuda")
    with pytest.raises(ValueError):
        resolve_device("tpu")


def test_perch_agreement_gate():
    from ooty_ml.perch_check import perch_agrees

    mp = {"green_frog": [2], "uncovered": []}
    logits = np.array([[9.0, 8.0, 1.0, 0.0, 7.0],   # window 1: birds on top, frog 4th
                       [9.0, 0.0, 8.5, 0.0, 0.0]])  # window 2: frog 2nd
    assert perch_agrees("green_frog", logits, mp, top_k=3)
    assert not perch_agrees("green_frog", logits[:1], mp, top_k=3)  # only bird-dominated window
    assert perch_agrees("uncovered", logits[:1], mp, top_k=1)  # species Perch lacks is not gated
