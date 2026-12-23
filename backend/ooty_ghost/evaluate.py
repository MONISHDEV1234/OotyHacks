"""Honest scores: every number comes from sites whose answers the model never saw.

Whole sites are held out (never single rows), balanced by region. Held-out sites are also left out of the fit
entirely (`strict`), so nothing about them can leak in, not even their detections.
"""

from __future__ import annotations

import copy
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from ooty_ghost import model
from ooty_ghost.features import Design, Scaler, build

LAST = -1


def labelled_sites(d: Design) -> np.ndarray:
    return np.unique(d.series_site()[(d.labels >= 0).all(1)])


def folds(d: Design, k: int, seed: int) -> list[np.ndarray]:
    rng, sites = np.random.default_rng(seed), labelled_sites(d)
    where = np.empty(len(sites), dtype=int)
    for r in np.unique(d.region[sites]):
        at = np.flatnonzero(d.region[sites] == r)
        where[rng.permutation(at)] = np.arange(len(at)) % k
    return [sites[where == i] for i in range(k)]


def auc(y: np.ndarray, p: np.ndarray) -> float:
    from scipy.stats import rankdata

    n1 = int(y.sum())
    n0 = len(y) - n1
    return float((rankdata(p)[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else float("nan")


def average_precision(y: np.ndarray, p: np.ndarray) -> float:
    hit = y[np.argsort(-p, kind="stable")]
    return float((np.cumsum(hit) / np.arange(1, len(hit) + 1))[hit == 1].mean()) if hit.any() else float("nan")


def calibration_error(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    b = np.clip((p * bins).astype(int), 0, bins - 1)
    return float(sum(abs(p[b == i].mean() - y[b == i].mean()) * (b == i).mean() for i in np.unique(b)))


def scores(y: np.ndarray, p: np.ndarray) -> dict:
    q = np.clip(p, 1e-6, 1 - 1e-6)
    return {
        "accuracy": float(((p > 0.5) == y).mean()),
        "auc": auc(y, p),
        "log_loss": float(-(y * np.log(q) + (1 - y) * np.log(1 - q)).mean()),
        "calibration_error": calibration_error(y, p),
    }


def loss_scores(y: np.ndarray, p: np.ndarray) -> dict:
    said = p > 0.5
    hit = int((said & (y == 1)).sum())
    return {
        "real_losses": int(y.sum()),
        "flagged": int(said.sum()),
        "precision": hit / max(int(said.sum()), 1),
        "recall": hit / max(int(y.sum()), 1),
        "auc": auc(y, p),
        "average_precision": average_precision(y, p),
    }


def held_out(d: Design, cfg: dict, test_sites: np.ndarray, strict: bool = True) -> dict[str, np.ndarray]:
    """Fit without `test_sites`, then predict them from their detections alone."""
    test = np.isin(d.series_site(), test_sites)
    known = d.labels.copy()
    known[test] = -1
    p, info = model.fit(d, cfg, known, weight=(~test).astype(float) if strict else None)
    return {
        "at": np.flatnonzero(test),
        "present": model.presence(d, p)[test],
        "lost": model.change(d, p, 0, d.labels.shape[1] - 1, 1, 0)[test],
        "converged": info["converged"],
        "params": p,
    }


def _job(a):
    d, cfg, test, strict = a
    return held_out(d, cfg, test, strict)


def _collect(d: Design, res: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    pres, lost = np.full(d.labels.shape, np.nan), np.full(d.n_series, np.nan)
    for r in res:
        pres[r["at"]], lost[r["at"]] = r["present"], r["lost"]
    return pres, lost


def simple_rules(d: Design, parts: list[np.ndarray]) -> dict[str, np.ndarray]:
    """What the model has to beat: "ever detected", and the best detection count picked on the training sites."""
    out = np.full(d.labels.shape, np.nan)
    site = d.series_site()
    for test in parts:
        te = np.isin(site, test)
        tr = (d.labels >= 0).all(1) & ~te
        best = max(range(1, 8), key=lambda c: ((d.detections[tr] >= c) == d.labels[tr]).mean())
        out[te] = d.detections[te] >= best
    return {"ever_detected": (d.detections > 0).astype(float), "best_detection_count": out}


def summarise(d: Design, pres: np.ndarray, lost: np.ndarray) -> dict:
    ok = (d.labels >= 0).all(1)
    y, p = d.labels[ok], pres[ok]
    gone = ((y[:, 0] == 1) & (y[:, LAST] == 0)).astype(int)
    site = d.series_site()[ok]
    per_site = np.array([((p[site == s] > 0.5) == y[site == s]).mean() for s in np.unique(site)])
    pick = np.random.default_rng(0).integers(0, len(per_site), (4000, len(per_site)))
    return {
        "presence": scores(y.ravel(), p.ravel()),
        "accuracy_95ci": [float(v) for v in np.percentile(per_site[pick].mean(1), [2.5, 97.5])],
        "loss_first_to_last": loss_scores(gone, lost[ok]),
        "accuracy_by_period": {w: float(((p[:, t] > 0.5) == y[:, t]).mean()) for t, w in enumerate(d.waves)},
        "accuracy_by_region": {
            str(r): float(((p > 0.5) == y)[d.region[site] == r].mean()) for r in np.unique(d.region[site])
        },
    }


def _mean(items: list):
    if isinstance(items[0], dict):
        return {k: _mean([i[k] for i in items]) for k in items[0]}
    if isinstance(items[0], list):
        return [float(np.mean(v)) for v in zip(*items, strict=True)]
    return float(np.mean(items))


def cross_validate(d: Design, cfg: dict, workers: int = 6, seed: int | None = None, regions: bool = True) -> dict:
    e, seed = cfg["evaluation"], cfg["seed"] if seed is None else seed
    plans = [folds(d, e["folds"], seed + r) for r in range(e["repeats"])]
    lab = labelled_sites(d)
    by_region = [lab[d.region[lab] == r] for r in np.unique(d.region[lab])] if regions else []
    todo = [(d, cfg, test, True) for test in [*(f for p in plans for f in p), *by_region]]
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_job, todo))
    k = e["folds"]
    runs, rules = [], []
    for i, plan in enumerate(plans):
        runs.append(summarise(d, *_collect(d, res[i * k : (i + 1) * k])))
        base = {}
        for n, p in simple_rules(d, plan).items():
            base[n] = summarise(d, p, p[:, 0] * (1 - p[:, LAST]))
            for g in ("presence",):  # yes/no rules have no probabilities to score
                base[n][g] = {"accuracy": base[n][g]["accuracy"]}
        rules.append(base)
    out = {
        "protocol": f"{k}-fold by site, {len(plans)} repeats; held-out sites are never used in the fit",
        "labelled_sites": len(lab),
        "all_fits_converged": all(r["converged"] for r in res),
        "model": _mean(runs),
        "simple_rules": _mean(rules),
    }
    if regions:
        out["whole_region_held_out"] = summarise(d, *_collect(d, res[len(plans) * k :]))
    return out


def ablate(tables_for, cfg: dict, workers: int = 6) -> dict:
    """Turn each model feature the other way, on the same folds. `tables_for(cfg)` reloads with those settings."""
    out = {}
    for name in ["as_configured", *cfg["model"]]:
        c = copy.deepcopy(cfg)
        if name != "as_configured":
            c["model"][name] = not c["model"][name]
        r = cross_validate(build(tables_for(c), c, Scaler()), c, workers, regions=False)["model"]
        label = name if name == "as_configured" else f"{name}={str(c['model'][name]).lower()}"
        out[label] = {**r["presence"], "loss_average_precision": r["loss_first_to_last"]["average_precision"]}
    return out
