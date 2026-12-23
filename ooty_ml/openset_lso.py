"""Leave-species-out (LSO) evaluation of open-set scores on validation data.

Validation has only a handful of real unknown species, so a score (and its thresholds) picked
on them alone can overfit those few species: image AUROC fell 0.87 (val) -> 0.76 (test).
LSO hides groups of *known* species from the head and the feature model, so their val images act
as realistic near-unknowns: many unknown species, same domain, never the test set.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from ooty_ml.scoring import FEATURE_SCORES, fit_feature_model, open_set_score, set_feature_z


def _l2(x: np.ndarray) -> np.ndarray:
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def lso_scores(X_tr, y_tr, X_vk, y_vk, X_vu, score_types, *, folds: int = 5, seed: int = 0) -> dict[str, Any]:
    """Out-of-fold scores per candidate.

    Returns per score: AUROC mean/std over folds (held-out known species vs remaining val knowns),
    real val-unknown AUROC (fold models, averaged), and pooled OOF arrays for threshold fitting.
    Logit scores use a per-fold logistic head (temperature 1) as a stand-in for the real head.
    """
    X_tr, X_vk, X_vu = _l2(X_tr), _l2(X_vk), _l2(X_vu)
    species = np.array(sorted(set(y_tr)))
    perm = np.random.default_rng(seed).permutation(species)
    out = {s: {"auroc": [], "real_auroc": [], "known_oof": [], "pseudo_unknown_oof": [], "real_unknown": []}
           for s in score_types}
    for f in range(folds):
        held = set(perm[f::folds])
        trm = ~np.isin(y_tr, list(held))
        km = ~np.isin(y_vk, list(held))
        need_logits = any(s not in FEATURE_SCORES and s != "cosine_knn" for s in score_types)
        clf = LogisticRegression(C=1.0, max_iter=2000).fit(X_tr[trm], y_tr[trm]) if need_logits else None
        fm = set_feature_z(fit_feature_model(X_tr[trm], y_tr[trm]), X_vk[km])
        Q = np.concatenate([X_vk[km], X_vk[~km], X_vu])
        L = clf.decision_function(Q) if clf is not None else np.zeros((len(Q), 2))
        nk, nu = int(km.sum()), int((~km).sum())
        for s in score_types:
            v = open_set_score(s, L, 1.0, emb=Q, bank=X_tr[trm], feat_model=fm)
            o = out[s]
            o["auroc"].append(roc_auc_score(np.r_[np.ones(nk), np.zeros(nu)], v[: nk + nu]))
            o["real_auroc"].append(roc_auc_score(np.r_[np.ones(nk), np.zeros(len(X_vu))], np.r_[v[:nk], v[nk + nu:]]))
            o["known_oof"].append(v[:nk])
            o["pseudo_unknown_oof"].append(v[nk: nk + nu])
            o["real_unknown"].append(v[nk + nu:])
    res = {}
    for s, o in out.items():
        res[s] = {
            "lso_auroc": round(float(np.mean(o["auroc"])), 4),
            "lso_auroc_std": round(float(np.std(o["auroc"])), 4),
            "real_unknown_auroc_lso_models": round(float(np.mean(o["real_auroc"])), 4),
            "known_oof": np.concatenate(o["known_oof"]),
            "unknown_oof": np.concatenate(o["pseudo_unknown_oof"] + [np.mean(o["real_unknown"], axis=0)]),
        }
    return res
