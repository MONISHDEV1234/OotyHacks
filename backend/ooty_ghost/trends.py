"""Real change or a misleading pattern? Per region × species, first period against last.

`seen` is what a plain reading of the detections shows; `corrected` is the model's estimate with its interval.
A trend is called misleading when the plain reading falls outside that interval.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import numpy as np

from ooty_ghost import model
from ooty_ghost.features import Design


def _refit(a):
    """One bootstrap round: resample sites, refit, then draw one plausible history for the real sites."""
    d, cfg, known, start, seed = a
    rng = np.random.default_rng(seed)
    site, n = d.series_site(), len(d.sites)
    has_labels = np.array([(known[site == s] >= 0).any() for s in range(n)])
    count = np.zeros(n)
    for group in (np.flatnonzero(has_labels), np.flatnonzero(~has_labels)):
        if len(group):  # labelled and unlabelled sites are resampled separately, so labels never run out
            count += np.bincount(rng.choice(group, len(group)), minlength=n)
    p, _ = model.fit(d, cfg, known, weight=count[site], start=start)
    return model.presence(d, p, known), model.sample(d, p, rng, known)


def _first_fit(a):
    d, cfg, known = a
    return model.fit(d, cfg, known)[0]


def bootstrap(d: Design, cfg: dict, known: np.ndarray, start, workers: int = 6) -> tuple[np.ndarray, np.ndarray]:
    jobs = [(d, cfg, known, start, cfg["seed"] + 1000 + i) for i in range(cfg["bootstrap"])]
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_refit, jobs))
    return np.stack([r[0] for r in res]), np.stack([r[1] for r in res])


def seen_share(d: Design) -> np.ndarray:
    """Share of surveyed cells with at least one detection; unknown where nothing was recorded."""
    return np.where(d.surveys_used > 0, (d.detections > 0).astype(float), np.nan)


def verdict(low: float, high: float, seen: float) -> tuple[str, bool]:
    direction = "decline" if high < 0 else "increase" if low > 0 else "no_clear_change"
    return direction, bool(np.isfinite(seen) and not low <= seen <= high)


def region_trends(d: Design, draws: np.ndarray, interval: float, sites: np.ndarray | None = None) -> list[dict]:
    """`draws`: rounds × series × periods of plausible histories."""
    lo, hi = 50 * (1 - interval), 50 * (1 + interval)
    k, site, out = len(d.species), d.series_site(), []
    seen = seen_share(d)
    use = np.ones(len(d.sites), bool) if sites is None else np.isin(np.arange(len(d.sites)), sites)
    for r in np.unique(d.region):
        for j, sp in enumerate(d.species):
            at = np.flatnonzero((d.region[site] == r) & use[site] & (np.arange(d.n_series) % k == j))
            share = draws[:, at].mean(1)  # rounds × periods
            diff = share[:, -1] - share[:, 0]
            low, high = (float(v) for v in np.percentile(diff, [lo, hi]))
            by_period = np.nanmean(seen[at], axis=0)
            naive = float(by_period[-1] - by_period[0])
            direction, misleading = verdict(low, high, naive)
            out.append(
                {
                    "region": str(r),
                    "species_id": sp,
                    "sites": len(at),
                    "seen_change": naive,
                    "corrected_change": float(diff.mean()),
                    "change_low": low,
                    "change_high": high,
                    "verdict": direction,
                    "seen_trend_misleading": misleading,
                    "seen_by_period": [float(v) for v in by_period],
                    "corrected_by_period": [float(v) for v in share.mean(0)],
                }
            )
    return out


def check_against_truth(d: Design, cfg: dict, folds: list[np.ndarray], workers: int = 6) -> dict:
    """Region × species trends on labelled sites, each predicted while its answers were hidden."""
    lab = np.concatenate(folds)
    site = d.series_site()
    draws = np.empty((cfg["bootstrap"], *d.labels.shape), dtype=int)
    hidden = []
    for test in folds:
        known = d.labels.copy()
        known[np.isin(site, test)] = -1
        hidden.append(known)
    with ProcessPoolExecutor(workers) as ex:
        starts = list(ex.map(_first_fit, [(d, cfg, known) for known in hidden]))
        jobs = [
            (d, cfg, known, start, cfg["seed"] + 5000 + 100 * i + b)
            for i, (known, start) in enumerate(zip(hidden, starts, strict=True))
            for b in range(cfg["bootstrap"])
        ]
        res = list(ex.map(_refit, jobs, chunksize=2))
    for i, test in enumerate(folds):
        at = np.isin(site, test)
        for b in range(cfg["bootstrap"]):
            draws[b, at] = res[i * cfg["bootstrap"] + b][1][at]
    rows = region_trends(d, draws, cfg["interval"], lab)
    k = len(d.species)
    truth = []
    for row in rows:
        j = d.species.index(row["species_id"])
        at = (d.region[site] == row["region"]) & np.isin(site, lab) & (np.arange(d.n_series) % k == j)
        truth.append(float((d.labels[at][:, -1] - d.labels[at][:, 0]).mean()))
    t = np.array(truth)
    get = lambda key: np.array([r[key] for r in rows])  # noqa: E731
    called = np.array([r["verdict"] != "no_clear_change" for r in rows])
    sign_ok = np.sign(get("corrected_change")) == np.sign(t)
    bad_seen = get("seen_trend_misleading").astype(bool)
    return {
        "trends": len(rows),
        "interval": cfg["interval"],
        "truth_inside_interval": float(((t >= get("change_low") - 1e-9) & (t <= get("change_high") + 1e-9)).mean()),
        "mean_error_corrected": float(np.abs(get("corrected_change") - t).mean()),
        "mean_error_seen": float(np.abs(get("seen_change") - t).mean()),
        "clear_changes_called": int(called.sum()),
        "clear_changes_right_direction": int((called & sign_ok & (t != 0)).sum()),
        "flagged_misleading": int(bad_seen.sum()),
        "flagged_misleading_error_seen": float(np.abs(get("seen_change") - t)[bad_seen].mean())
        if bad_seen.any()
        else None,
        "flagged_misleading_error_corrected": float(np.abs(get("corrected_change") - t)[bad_seen].mean())
        if bad_seen.any()
        else None,
    }
