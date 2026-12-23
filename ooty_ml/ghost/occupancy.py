"""Occupancy models for the Ghost Population mission.

GhostOccupancyModel separates the two processes behind every detection:

1. Observation (per session): a classifier g(session) is trained on CAL sessions to
   predict whether the species truly occupies that site-wave. Divided by the species
   base rate it gives a likelihood ratio per session, so firmware, effort, noise and
   the detector score are all weighed by how reliable that session really was.
2. Ecology (per site-species): a habitat prior for W0 and a transition model
   (persistence / colonisation, driven by habitat change) link the four waves in a
   two-state hidden Markov chain. With 4 waves there are 16 paths, so the posterior
   is computed exactly by enumerating them, which also gives exact loss probabilities.

Everything fitted downstream of a learned component (evidence scale, stacker) is fitted
on cross-fitted (inner out-of-fold) predictions, so no stage is trained on its own
over-confident outputs.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from ooty_ml.ghost.features import KEY, PRIOR_CAT, PRIOR_FEATS, SESSION_CAT, SESSION_FEATS

EPS = 1e-4
PATHS = np.array(list(itertools.product([0, 1], repeat=4)))  # (16, 4)
AGG_FEATS = [
    "n_sessions",
    "n_det",
    "max_score",
    "mean_score",
    "sum_events",
    "n_f2",
    "n_audio",
    "det_audio",
    "det_f2",
    "sum_active",
    "mean_noise",
    "mean_rain",
    "dead_frac",
]


def _logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def _gbm(cat_names, feats, seed=0, **kw):
    params = dict(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=40, l2_regularization=1.0)
    params.update(kw)
    return HistGradientBoostingClassifier(
        categorical_features=[feats.index(c) for c in cat_names], random_state=seed, **params
    )


def _cat_safe(df: pd.DataFrame, feats: list[str]) -> np.ndarray:
    return df[feats].to_numpy(dtype=float)


# ---------------------------------------------------------------- components
MONOTONE_UP = ("score", "det", "events")
MIN_LEAF_SESSION = 100


class SessionEvidence:
    """g(session) -> per-session log likelihood ratio for 'occupied'."""

    def fit(self, sessions: pd.DataFrame, seed: int = 0) -> SessionEvidence:
        y = sessions.occupied.to_numpy()
        # a higher score, a detection or more events can only ever be evidence *for* presence
        mono = [1 if c in MONOTONE_UP else 0 for c in SESSION_FEATS]
        self.clf = _gbm(SESSION_CAT, SESSION_FEATS, seed=seed, min_samples_leaf=MIN_LEAF_SESSION,
                        monotonic_cst=mono).fit(_cat_safe(sessions, SESSION_FEATS), y)
        self.base = sessions.groupby("sp_code").occupied.mean().to_dict()
        self.base_all = float(y.mean())
        return self

    def llr(self, sessions: pd.DataFrame) -> np.ndarray:
        p = self.clf.predict_proba(_cat_safe(sessions, SESSION_FEATS))[:, 1]
        base = sessions.sp_code.map(self.base).fillna(self.base_all).to_numpy()
        return _logit(p) - _logit(base)


class HabitatPrior:
    """P(occupied | habitat, site, species, wave) without any detection data."""

    def fit(self, sites: pd.DataFrame, seed: int = 0) -> HabitatPrior:
        self.clf = _gbm(PRIOR_CAT, PRIOR_FEATS, seed=seed, max_iter=200, max_leaf_nodes=8).fit(
            _cat_safe(sites, PRIOR_FEATS), sites.occupied.to_numpy()
        )
        return self

    def predict(self, sites: pd.DataFrame) -> np.ndarray:
        return self.clf.predict_proba(_cat_safe(sites, PRIOR_FEATS))[:, 1]


TRANS_FEATS = PRIOR_FEATS + ["prev_state"]


class Transition:
    """P(occupied at wave t | state at t-1, habitat at t)."""

    def fit(self, sites: pd.DataFrame, seed: int = 0) -> Transition:
        rows = self._pairs(sites, with_truth=True)
        self.clf = _gbm(PRIOR_CAT, TRANS_FEATS, seed=seed, max_iter=200, max_leaf_nodes=8).fit(
            _cat_safe(rows, TRANS_FEATS), rows.occupied.to_numpy()
        )
        return self

    @staticmethod
    def _pairs(sites: pd.DataFrame, with_truth: bool) -> pd.DataFrame:
        s = sites.sort_values(KEY)
        prev = s.groupby(["site_id", "species_id"]).occupied.shift(1) if with_truth else None
        rows = s[s.wave_idx > 0].copy()
        if with_truth:
            rows["prev_state"] = prev[s.wave_idx > 0].to_numpy()
        return rows

    def predict(self, sites: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """Returns (P(z_t=1|z_{t-1}=0), P(z_t=1|z_{t-1}=1)) for rows with wave_idx>0, in KEY order."""
        rows = sites[sites.wave_idx > 0].sort_values(KEY).copy()
        out = []
        for s in (0.0, 1.0):
            rows["prev_state"] = s
            out.append(self.clf.predict_proba(_cat_safe(rows, TRANS_FEATS))[:, 1])
        return out[0], out[1]


def hmm_posterior(pi0, t01, t11, llr, scale):
    """Exact 4-wave posterior by path enumeration.

    pi0: (N,) P(z0=1); t01/t11: (N,3) transition probs; llr: (N,4) summed evidence.
    Returns marginals (N,4) and path posteriors (N,16).
    """
    pi0 = np.clip(pi0, EPS, 1 - EPS)
    t01 = np.clip(t01, EPS, 1 - EPS)
    t11 = np.clip(t11, EPS, 1 - EPS)
    z = PATHS  # (16,4)
    lp = np.where(z[None, :, 0] == 1, np.log(pi0)[:, None], np.log(1 - pi0)[:, None])
    for t in range(1, 4):
        prev, cur = z[:, t - 1], z[:, t]
        p1 = np.where(prev[None, :] == 1, t11[:, [t - 1]], t01[:, [t - 1]])
        lp = lp + np.where(cur[None, :] == 1, np.log(p1), np.log(1 - p1))
    lp = lp + scale * (llr @ z.T)
    lp -= lp.max(axis=1, keepdims=True)
    w = np.exp(lp)
    w /= w.sum(axis=1, keepdims=True)
    return w @ z, w


# ---------------------------------------------------------------- full model
@dataclass
class FitParts:
    evidence: SessionEvidence
    prior: HabitatPrior
    trans: Transition


def _fit_parts(sessions, sites, seed):
    return FitParts(SessionEvidence().fit(sessions, seed), HabitatPrior().fit(sites, seed), Transition().fit(sites, seed))


def _layer1(parts: FitParts, sessions: pd.DataFrame, sites: pd.DataFrame) -> pd.DataFrame:
    """Per site-species-wave: summed evidence, prior, transitions (KEY-sorted, all 4 waves present)."""
    s = sessions.copy()
    s["llr"] = parts.evidence.llr(s)
    ev = s.groupby(KEY).llr.sum().rename("llr_sum")
    out = sites.sort_values(KEY).set_index(KEY)
    out = out.join(ev).reset_index()
    out["llr_sum"] = out.llr_sum.fillna(0.0)
    out["prior"] = parts.prior.predict(out)
    t01, t11 = parts.trans.predict(out)
    out["t01"] = np.nan
    out["t11"] = np.nan
    mask = out.wave_idx > 0
    out.loc[mask, "t01"] = t01
    out.loc[mask, "t11"] = t11
    return out


def _chains(l1: pd.DataFrame):
    l1 = l1.sort_values(KEY)
    n = len(l1) // 4
    pi0 = l1.prior.to_numpy().reshape(n, 4)[:, 0]
    t01 = l1.t01.to_numpy().reshape(n, 4)[:, 1:]
    t11 = l1.t11.to_numpy().reshape(n, 4)[:, 1:]
    llr = l1.llr_sum.to_numpy().reshape(n, 4)
    return pi0, t01, t11, llr


SCALES = np.round(np.arange(0.2, 1.61, 0.05), 3)


def stack_features(l1: pd.DataFrame, marg: np.ndarray, naive: pd.DataFrame) -> pd.DataFrame:
    f = l1.sort_values(KEY).reset_index(drop=True).copy()
    f["p_hmm"] = marg.reshape(-1)
    f["logit_hmm"] = _logit(f.p_hmm)
    f["logit_prior"] = _logit(f.prior)
    f = f.merge(naive, on=KEY, how="left")
    for c in AGG_FEATS:
        if c not in f:
            f[c] = np.nan
    f["n_sessions"] = f.n_sessions.fillna(0)
    f["n_det"] = f.n_det.fillna(0)
    # chain context: the same site-species in the neighbouring waves
    g = f.groupby(["site_id", "species_id"], sort=False)
    for c in CTX_BASE:
        f[f"{c}_prev"] = g[c].shift(1)
        f[f"{c}_next"] = g[c].shift(-1)
    f["llr_chain"] = g.llr_sum.transform("sum")
    f["ndet_chain"] = g.n_det.transform("sum")
    return f


CTX_BASE = ["logit_hmm", "llr_sum", "n_det", "max_score"]
STACK_LR = ["logit_hmm", "llr_sum", "logit_prior"]
STACK_GBM = ["logit_hmm", "llr_sum", "logit_prior", "sp_code", "wave_idx", "region_code"] + AGG_FEATS
STACK_CTX = STACK_GBM + [f"{c}_{d}" for c in CTX_BASE for d in ("prev", "next")] + ["llr_chain", "ndet_chain"]
N_BAG = 5


class GhostOccupancyModel:
    """Fit on CAL rows; predict occupancy, uncertainty and loss probabilities anywhere."""

    def __init__(self, seed: int = 0, inner_folds: int = 5):
        self.seed = seed
        self.inner_folds = inner_folds

    def fit(self, sessions: pd.DataFrame, sites: pd.DataFrame, naive: pd.DataFrame) -> GhostOccupancyModel:
        sites = sites.sort_values(KEY).reset_index(drop=True)
        groups = sites.site_id.to_numpy()
        # inner cross-fitting -> honest layer-1 outputs for every training row
        oof = []
        for tr, va in GroupKFold(self.inner_folds).split(sites, groups=groups):
            tr_sites = set(sites.site_id.iloc[tr])
            parts = _fit_parts(sessions[sessions.site_id.isin(tr_sites)], sites.iloc[tr], self.seed)
            va_sites = sites.iloc[va]
            oof.append(_layer1(parts, sessions[sessions.site_id.isin(set(va_sites.site_id))], va_sites))
        l1 = pd.concat(oof).sort_values(KEY).reset_index(drop=True)
        y = l1.occupied.to_numpy()
        pi0, t01, t11, llr = _chains(l1)
        # evidence scale: sessions are not fully independent, so learn how much to trust their sum
        best = None
        for sc in SCALES:
            m, _ = hmm_posterior(pi0, t01, t11, llr, sc)
            p = np.clip(m.reshape(-1), EPS, 1 - EPS)
            ll = -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))
            if best is None or ll < best[0]:
                best = (ll, sc)
        self.scale = float(best[1])
        marg, _ = hmm_posterior(pi0, t01, t11, llr, self.scale)
        f = stack_features(l1, marg, naive)
        self.stack_lr = LogisticRegression(C=1.0).fit(f[STACK_LR], y)
        self.stack_gbm = _gbm(["sp_code", "region_code"], STACK_GBM, seed=self.seed, max_iter=250).fit(
            _cat_safe(f, STACK_GBM), y
        )
        self.stack_ctx = [
            _gbm(["sp_code", "region_code"], STACK_CTX, seed=self.seed + b, max_iter=250).fit(_cat_safe(f, STACK_CTX), y)
            for b in range(N_BAG)
        ]
        self.parts = _fit_parts(sessions, sites, self.seed)
        return self

    def predict(self, sessions: pd.DataFrame, sites: pd.DataFrame, naive: pd.DataFrame) -> pd.DataFrame:
        sites = sites.sort_values(KEY).reset_index(drop=True)
        l1 = _layer1(self.parts, sessions, sites)
        pi0, t01, t11, llr = _chains(l1)
        marg, paths = hmm_posterior(pi0, t01, t11, llr, self.scale)
        f = stack_features(l1, marg, naive)
        f["p_stack_lr"] = self.stack_lr.predict_proba(f[STACK_LR])[:, 1]
        f["p_stack_gbm"] = self.stack_gbm.predict_proba(_cat_safe(f, STACK_GBM))[:, 1]
        xc = _cat_safe(f, STACK_CTX)
        f["p_stack_ctx"] = np.mean([m.predict_proba(xc)[:, 1] for m in self.stack_ctx], axis=0)
        # exact HMM path quantities per site-species chain
        z = PATHS
        n = len(paths)
        chain = f[["site_id", "species_id"]].iloc[::4].reset_index(drop=True)
        chain["p_loss_hmm"] = paths @ ((z[:, 0] == 1) & (z[:, 3] == 0)).astype(float)
        chain["p_gain_hmm"] = paths @ ((z[:, 0] == 0) & (z[:, 3] == 1)).astype(float)
        chain["p_ever_hmm"] = paths @ (z.max(axis=1) == 1).astype(float)
        assert len(chain) == n
        return f.merge(chain, on=["site_id", "species_id"], how="left")


# ---------------------------------------------------------------- baseline
class AggregateGBM:
    """Supervised baseline: detection summaries + habitat straight into a GBM."""

    FEATS = AGG_FEATS + ["sp_code", "region_code", "wave_idx", "canopy_fraction", "fragmentation",
                         "disturbance_index", "water_availability", "elevation_m"]

    def fit(self, sites, naive, seed=0):
        f = sites.merge(naive, on=KEY, how="left")
        self.clf = _gbm(["sp_code", "region_code"], self.FEATS, seed=seed).fit(_cat_safe(f, self.FEATS), f.occupied)
        return self

    def predict(self, sites, naive):
        f = sites.sort_values(KEY).merge(naive, on=KEY, how="left")
        return self.clf.predict_proba(_cat_safe(f, self.FEATS))[:, 1]
