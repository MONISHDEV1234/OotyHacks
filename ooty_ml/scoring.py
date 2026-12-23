"""Shared open-set scoring and single-modality bucket decision.

T9 (threshold fitting), evaluate and predict all import these functions, so a score and
its threshold are always computed the same way and in the same units.
"""

from __future__ import annotations

from typing import Any

import numpy as np

SCORE_TYPES = ("msp", "energy", "cosine_knn", "rel_maha", "knn_relmaha")
FEATURE_SCORES = ("rel_maha", "knn_relmaha")  # need a fitted feature model (see fit_feature_model)


def fit_feature_model(bank: np.ndarray, labels: np.ndarray, *, shrink: float = 1e-3, k: int = 5) -> dict[str, np.ndarray]:
    """Class means + shared precision, and a global (background) Gaussian, on L2-normalised features.

    Relative Mahalanobis (Ren et al. 2021) = min_k d_k(x) - d_background(x): it removes the part of the
    distance every image shares, which is what makes it robust to near (look-alike) unknowns.
    """
    X = np.asarray(bank, dtype=np.float64)
    X = X / np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-12)
    classes, yi = np.unique(np.asarray(labels), return_inverse=True)
    mu = np.stack([X[yi == c].mean(axis=0) for c in range(len(classes))])
    d = X.shape[1]
    prec = np.linalg.inv(np.cov((X - mu[yi]).T) + shrink * np.eye(d))
    g = X.mean(axis=0)
    gprec = np.linalg.inv(np.cov((X - g).T) + shrink * np.eye(d))
    return {"mu": mu, "prec": prec, "g_mean": g, "g_prec": gprec, "bank": X.astype(np.float32),
            "k": np.array(k), "z": np.array([0.0, 1.0, 0.0, 1.0])}


def _rel_maha(Q: np.ndarray, fm: dict[str, np.ndarray]) -> np.ndarray:
    P, mu = fm["prec"], fm["mu"]
    qPq = np.einsum("ij,jk,ik->i", Q, P, Q)
    d = qPq[:, None] - 2.0 * Q @ P @ mu.T + np.einsum("ij,jk,ik->i", mu, P, mu)[None, :]
    qg = Q - fm["g_mean"]
    dg = np.einsum("ij,jk,ik->i", qg, fm["g_prec"], qg)
    return -(d.min(axis=1) - dg)


def set_feature_z(fm: dict[str, np.ndarray], Q_known: np.ndarray) -> dict[str, np.ndarray]:
    """Standardise kNN and rel-Mahalanobis on reference KNOWN features so they can be summed per sample."""
    Q = np.asarray(Q_known, dtype=np.float64)
    Q = Q / np.maximum(np.linalg.norm(Q, axis=1, keepdims=True), 1e-12)
    a = knn_sim(Q, fm["bank"], k=int(fm["k"]))
    b = _rel_maha(Q, fm)
    fm = dict(fm)
    fm["z"] = np.array([a.mean(), max(a.std(), 1e-9), b.mean(), max(b.std(), 1e-9)])
    return fm


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def knn_sim(Q: np.ndarray, bank: np.ndarray, k: int = 10) -> np.ndarray:
    """Mean cosine similarity of each query to its k nearest rows of an L2-normalised bank."""
    Qn = Q / np.maximum(np.linalg.norm(Q, axis=1, keepdims=True), 1e-12)
    sims = Qn @ bank.T
    k = min(k, bank.shape[0])
    return np.sort(sims, axis=1)[:, -k:].mean(axis=1)


def open_set_score(
    score_type: str,
    logits: np.ndarray,
    temperature: float,
    *,
    emb: np.ndarray | None = None,
    bank: np.ndarray | None = None,
    k: int = 10,
    feat_model: dict[str, np.ndarray] | None = None,
) -> np.ndarray:
    """Open-set score per row; higher means more likely a known species.

    logits: (n, K) clip-level ensemble logits. emb/bank are needed only for cosine_knn;
    emb/feat_model for rel_maha and knn_relmaha.
    """
    if score_type in FEATURE_SCORES:
        if emb is None or feat_model is None:
            raise ValueError(f"{score_type} needs emb and feat_model")
        Q = np.atleast_2d(np.asarray(emb, dtype=np.float64))
        Q = Q / np.maximum(np.linalg.norm(Q, axis=1, keepdims=True), 1e-12)
        rm = _rel_maha(Q, feat_model)
        if score_type == "rel_maha":
            return rm
        za, sa, zb, sb = (float(v) for v in feat_model["z"])
        kn = knn_sim(Q, feat_model["bank"], k=int(feat_model["k"]))
        return (kn - za) / sa + (rm - zb) / sb
    logits = np.atleast_2d(np.asarray(logits, dtype=np.float64))
    z = logits / float(temperature)
    if score_type == "msp":
        return _softmax(z).max(axis=1)
    if score_type == "energy":
        zc = np.clip(z, -20.0, 20.0)
        return np.log(np.exp(zc).sum(axis=1))
    if score_type == "cosine_knn":
        if emb is None or bank is None:
            raise ValueError("cosine_knn needs emb and bank")
        return knn_sim(np.atleast_2d(emb), bank, k=k)
    raise ValueError(f"unknown score_type {score_type!r}; expected one of {SCORE_TYPES}")


def bucket_objective(s_known: np.ndarray, s_unk: np.ndarray, tau_known: float, tau_unknown: float) -> float:
    """Balanced accuracy over val-known and val-unknown, with 'ambiguous' worth half credit.

    known:   score >= tau_known            (correct for known)
    unknown: score <  tau_unknown          (correct for unknown)
    between: ambiguous                     (0.5 credit for either)
    """
    def credit(s: np.ndarray, want_known: bool) -> float:
        k = s >= tau_known
        u = s < tau_unknown
        a = ~(k | u)
        hit = k if want_known else u
        return float(hit.mean() + 0.5 * a.mean())

    return 0.5 * (credit(s_known, True) + credit(s_unk, False))


def pick_bucket_thresholds(s_known: np.ndarray, s_unk: np.ndarray, *, n_grid: int = 101) -> dict[str, float]:
    """Grid-search tau_unknown <= tau_known on VALIDATION scores to maximise bucket_objective."""
    s_known = np.asarray(s_known, dtype=np.float64)
    s_unk = np.asarray(s_unk, dtype=np.float64)
    allv = np.concatenate([s_known, s_unk])
    grid = np.unique(np.quantile(allv, np.linspace(0.0, 1.0, n_grid)))
    best = (-1.0, float(grid[0]), float(grid[0]))
    for i, tu in enumerate(grid):
        for tk in grid[i:]:
            obj = bucket_objective(s_known, s_unk, float(tk), float(tu))
            # prefer the narrower ambiguous band on ties
            if obj > best[0] + 1e-9 or (abs(obj - best[0]) <= 1e-9 and (tk - tu) < (best[1] - best[2])):
                best = (obj, float(tk), float(tu))
    obj, tk, tu = best
    return {"tau_known": round(tk, 6), "tau_unknown": round(tu, 6), "val_objective": round(obj, 4)}


def decide_bucket(
    *,
    p_noise: float,
    tau_noise: float,
    score: float,
    tau_known: float,
    tau_unknown: float,
) -> tuple[str, str]:
    """Single-modality bucket rule: noise gate first, then the open-set score's own thresholds."""
    if p_noise >= tau_noise:
        return "noise", "noise"
    if score >= tau_known:
        return "known", "confident"
    if score < tau_unknown:
        return "unfamiliar_biological", "novel"
    return "ambiguous", "between_thresholds"


def thresholds_for(thresh_cfg: dict[str, Any], modality: str) -> tuple[str, float, float]:
    """Read (score_type, tau_known, tau_unknown) for a modality and refuse inconsistent configs."""
    m = thresh_cfg[modality]
    st = str(m["score_type"])
    if st not in SCORE_TYPES:
        raise ValueError(f"{modality}: unknown score_type {st!r}")
    if m.get("threshold_score_type", st) != st:
        raise ValueError(f"{modality}: thresholds were fitted for {m['threshold_score_type']!r}, not {st!r}")
    tk, tu = float(m["tau_known"]), float(m["tau_unknown"])
    if tu > tk:
        raise ValueError(f"{modality}: tau_unknown {tu} > tau_known {tk}")
    return st, tk, tu


def save_feature_model(path, fm: dict[str, np.ndarray]) -> None:
    np.savez(path, **{k: (v.astype(np.float32) if k in ("prec", "g_prec", "mu", "bank") else v) for k, v in fm.items()})


def load_feature_model(path) -> dict[str, np.ndarray]:
    with np.load(path) as z:
        return {k: (z[k].astype(np.float64) if k != "bank" else z[k]) for k in z.files}
