"""Full run: clean → fit → presence, losses, trends, site plan. Everything is written under the output folder."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ooty_data.io import sha256_file, write_json, write_parquet
from ooty_ghost import clean, evaluate, export, model, sites, trends
from ooty_ghost.features import Design, Scaler, build


def load_tables(cfg: dict, root: Path) -> clean.Tables:
    return clean.load(root / cfg["input"], cfg["detection_threshold"], cfg["model"]["recover_reports"])


def run_record(cfg: dict, root: Path) -> dict:
    """What produced these numbers: code version, settings and exact input files."""

    def git(*a):
        r = subprocess.run(["git", *a], cwd=root, capture_output=True, text=True, check=False)
        return r.stdout.strip() if r.returncode == 0 else None

    return {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git("rev-parse", "HEAD"),
        "uncommitted_changes": bool(git("status", "--porcelain")),
        "config_sha256": hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest(),
        "input_sha256": {p.name: sha256_file(p) for p in sorted((root / cfg["input"]).glob("*.csv"))},
        "seed": cfg["seed"],
    }


def _status(p: float, cfg: dict) -> str:
    return "present" if p >= cfg["status"]["present"] else "absent" if p <= cfg["status"]["absent"] else "uncertain"


def presence_rows(d: Design, p: np.ndarray, low: np.ndarray, high: np.ndarray, cfg: dict) -> list[dict]:
    k = len(d.species)
    rows = []
    for i in range(d.n_series):
        for t, w in enumerate(d.waves):
            rows.append(
                {
                    "site_id": d.sites[i // k],
                    "region": str(d.region[i // k]),
                    "species_id": d.species[i % k],
                    "wave": w,
                    "presence_probability": float(p[i, t]),
                    "low": float(low[i, t]),
                    "high": float(high[i, t]),
                    "status": _status(p[i, t], cfg),
                    "source": "reference" if d.labels[i, t] >= 0 else "model",
                    "surveys_used": int(d.surveys_used[i, t]),
                    "detections": int(d.detections[i, t]),
                }
            )
    return rows


def loss_rows(d: Design, p: np.ndarray, lost: np.ndarray, cfg: dict) -> list[dict]:
    """Every site × species that either was probably lost or merely stopped being detected."""
    k, rows = len(d.species), []
    for i in range(d.n_series):
        vanished = bool(d.detections[i, 0] > 0 and d.detections[i, -1] == 0)
        if lost[i] <= 0.5 and not vanished:
            continue
        if lost[i] > 0.5:
            kind = "probable_real_loss"
        elif p[i, -1] > 0.5:
            kind = "misleading_probably_still_present"
        elif p[i, 0] < 0.5:
            kind = "misleading_probably_never_present"
        else:
            kind = "unclear"
        rows.append(
            {
                "site_id": d.sites[i // k],
                "region": str(d.region[i // k]),
                "species_id": d.species[i % k],
                "kind": kind,
                "loss_probability": float(lost[i]),
                "still_present_probability": float(p[i, -1]),
                "stopped_being_detected": vanished,
                "surveys_used_last_period": int(d.surveys_used[i, -1]),
                "source": "reference" if (d.labels[i, [0, -1]] >= 0).all() else "model",
            }
        )
    return sorted(rows, key=lambda r: -r["loss_probability"])


def site_plan(t: clean.Tables, d: Design, p: np.ndarray, lost: np.ndarray, cfg: dict) -> dict:
    """Only sites without reference answers are candidates: a visit to a known site would settle nothing."""
    k, c = len(d.species), cfg["site_selection"]
    info, sp = t.sites.set_index("site_id"), t.species.set_index("species_id")
    open_sites = [i for i, s in enumerate(d.sites) if (d.labels[i * k : (i + 1) * k] < 0).any()]
    weight = sp.conservation_weight.loc[d.species].to_numpy(float)
    now, gone = p[:, -1].reshape(-1, k), lost.reshape(-1, k)
    value = sites.site_values(now, gone, weight)[open_sites]
    cost = info.audit_cost.loc[[d.sites[i] for i in open_sites]].to_numpy()
    region = d.region[open_sites]
    if not len(open_sites) or np.isnan(cost).any():
        raise ValueError("site plan needs unlabelled sites with a known audit cost")
    pick = sites.choose(value, cost, region, c["budget"], c["min_per_region"])
    unsure = (sites.uncertainty(now) + sites.uncertainty(gone)) * weight
    chosen = []
    for j in sorted(pick, key=lambda j: -value[j]):
        i = open_sites[j]
        top = np.argsort(-unsure[i])[:3]
        chosen.append(
            {
                "site_id": d.sites[i],
                "region": str(region[j]),
                "cost": int(cost[j]),
                "value": float(value[j]),
                "check_first": [
                    {
                        "species_id": d.species[s],
                        "present_now_probability": float(now[i, s]),
                        "loss_probability": float(gone[i, s]),
                    }
                    for s in top
                ],
            }
        )
    regions = [
        {
            "region": str(r),
            "mean_site_value": float(value[region == r].mean()),
            "expected_losses_unlabelled_sites": float(gone[open_sites][region == r].sum()),
        }
        for r in np.unique(region)
    ]
    return {
        "budget": c["budget"],
        "spent": int(cost[pick].sum()),
        "min_per_region": c["min_per_region"],
        "candidates": len(open_sites),
        "sites": chosen,
        "regions_by_priority": sorted(regions, key=lambda r: -r["mean_site_value"]),
    }


def run(cfg: dict, root: Path, workers: int = 6) -> dict:
    t = load_tables(cfg, root)
    scale = Scaler()
    d = build(t, cfg, scale)
    out = root / cfg["output"]
    params, info = model.fit(d, cfg, d.labels)
    p = model.presence(d, params, d.labels)
    lost = model.change(d, params, 0, len(d.waves) - 1, 1, 0, d.labels)
    boot, draws = trends.bootstrap(d, cfg, d.labels, params, workers)
    low, high = np.percentile(boot, [50 * (1 - cfg["interval"]), 50 * (1 + cfg["interval"])], axis=0)
    low, high = np.minimum(low, p), np.maximum(high, p)

    presence, losses = presence_rows(d, p, low, high, cfg), loss_rows(d, p, lost, cfg)
    trend = trends.region_trends(d, draws, cfg["interval"])
    plan = site_plan(t, d, p, lost, cfg)
    write_parquet(out / "presence.parquet", presence)
    write_parquet(out / "losses.parquet", losses)
    write_json(out / "trends.json", trend)
    write_json(out / "site_plan.json", plan)
    write_json(out / "cleaning_report.json", t.report)
    for name, rows in t.quarantine.items():
        rows.to_csv(out / f"quarantine_{name}.csv", index=False)
    write_json(
        out / "model.json",
        {
            "columns": d.names,
            "values": {k: v.tolist() for k, v in params.v.items()},
            "scaling": scale.stats,
            "species": d.species,
            "waves": d.waves,
            "fit": info,
        },
    )
    fixes = export.corrected_tables(root / cfg["input"], t, out / "tables")
    export.results(out / "tables", presence, losses, trend, plan)
    kinds = [r["kind"] for r in losses if r["source"] == "model"]
    summary = {
        "record": run_record(cfg, root),
        "data_fixes": fixes,
        "fit": info,
        "predictions": len(presence),
        "unlabelled_predictions": sum(r["source"] == "model" for r in presence),
        "unlabelled_site_changes": {k: kinds.count(k) for k in sorted(set(kinds))},
        "trends": {v: sum(r["verdict"] == v for r in trend) for v in ("decline", "increase", "no_clear_change")},
        "misleading_trends": sum(r["seen_trend_misleading"] for r in trend),
        "site_plan": {"sites": len(plan["sites"]), "spent": plan["spent"], "budget": plan["budget"]},
    }
    write_json(out / "summary.json", summary)
    return summary


def score(cfg: dict, root: Path, workers: int = 6, with_trends: bool = True) -> dict:
    d = build(load_tables(cfg, root), cfg, Scaler())
    res = evaluate.cross_validate(d, cfg, workers)
    if with_trends:
        plan = evaluate.folds(d, cfg["evaluation"]["folds"], cfg["seed"])
        res["trends_on_labelled_sites"] = trends.check_against_truth(d, cfg, plan, workers)
    res["record"] = run_record(cfg, root)
    write_json(root / cfg["output"] / "metrics.json", res)
    return res


def ablation(cfg: dict, root: Path, workers: int = 6) -> dict:
    res = {"variants": evaluate.ablate(lambda c: load_tables(c, root), cfg, workers), "record": run_record(cfg, root)}
    write_json(root / cfg["output"] / "ablation.json", res)
    return res
