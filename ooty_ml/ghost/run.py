"""`python -m ooty_ml ghost`: clean -> site-grouped CV on CAL -> ablation -> final fit -> BLIND outputs.

Rules kept: BLIND labels are never read (the reference file only has CAL rows, and BLIND rows
never enter a fit). Every CAL number reported is out-of-fold over held-out *sites*.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, f1_score, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

from ooty_ml.ghost.data import load_ghost
from ooty_ml.ghost.decisions import classify_trends, region_summary, select_sites, site_values
from ooty_ml.ghost.features import KEY, naive_table, session_table, site_table
from ooty_ml.ghost.occupancy import AggregateGBM, GhostOccupancyModel

VARIANTS = ["p_prior", "p_agg_gbm", "p_hmm", "p_stack_lr", "p_stack_gbm", "p_stack_ctx"]
# simplest first: a later variant is kept only if it beats every simpler kept one by > MARGIN log-loss
KEEP_ORDER = ["p_hmm", "p_stack_lr", "p_stack_gbm", "p_stack_ctx"]
MARGIN = 0.005


def _ece(y, p, bins=10):
    idx = np.minimum((p * bins).astype(int), bins - 1)
    return float(sum(abs(y[idx == b].mean() - p[idx == b].mean()) * (idx == b).mean() for b in range(bins) if (idx == b).any()))


def _metrics(y, p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return {
        "acc@0.5": round(float(((p > 0.5) == y).mean()), 4),
        "auc": round(float(roc_auc_score(y, p)), 4),
        "log_loss": round(float(log_loss(y, p)), 4),
        "brier": round(float(brier_score_loss(y, p)), 4),
        "ece": round(_ece(y, p), 4),
    }


def _loss_scores(f: pd.DataFrame, col: str) -> pd.DataFrame:
    w = f.pivot_table(index=["site_id", "species_id"], columns="wave", values=col)
    return (w["W0"] * (1 - w["W3"])).rename("p_loss").reset_index()


def _truth_changes(ref: pd.DataFrame) -> pd.DataFrame:
    w = ref.pivot_table(index=["site_id", "species_id"], columns="wave", values="occupied")
    return pd.DataFrame({"true_loss": ((w.W0 == 1) & (w.W3 == 0)).astype(int),
                         "true_gain": ((w.W0 == 0) & (w.W3 == 1)).astype(int)}).reset_index()


def _best_f1_threshold(y, s):
    grid = np.round(np.arange(0.1, 0.91, 0.02), 2)
    f1s = [f1_score(y, s >= t, zero_division=0) for t in grid]
    i = int(np.argmax(f1s))
    return float(grid[i]), float(f1s[i])


def _fit_predict(sess_tr, sites_tr, naive, sess_te, sites_te, seed):
    m = GhostOccupancyModel(seed=seed).fit(sess_tr, sites_tr, naive)
    f = m.predict(sess_te, sites_te, naive)
    f["p_prior"] = f.prior
    agg = AggregateGBM().fit(sites_tr, naive, seed=seed)
    f["p_agg_gbm"] = agg.predict(sites_te, naive)
    return m, f


def run_ghost(data_dir: str | Path, out_dir: str | Path, *, folds: int = 5, seed: int = 0, budget: float = 30,
              min_per_region: int = 2, log=print) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    g = load_ghost(data_dir)
    log(f"[ghost] cleaned: {len(g.issues)} issue types; CAL {len(g.cal_sites)} sites, BLIND {len(g.blind_sites)}")
    (out / "cleaning_issues.json").write_text(json.dumps(g.issues, indent=2))

    sessions = session_table(g)
    sites = site_table(g)
    naive = naive_table(sessions, g.surveys)
    ref = g.reference[KEY + ["occupied"]]
    cal_sites = sites.merge(ref, on=KEY, how="inner").sort_values(KEY).reset_index(drop=True)
    cal_sess = sessions.merge(ref, on=KEY, how="inner")
    blind_ids = set(g.blind_sites)
    blind_sites = sites[sites.site_id.isin(blind_ids)].sort_values(KEY).reset_index(drop=True)
    blind_sess = sessions[sessions.site_id.isin(blind_ids)]
    assert not set(cal_sites.site_id) & blind_ids

    # ---- outer CV over CAL sites (stratified by region through the site order)
    oof, blind_fold_preds, scales = [], [], []
    site_order = g.sites[g.sites.site_id.isin(g.cal_sites)].sort_values(["region", "site_id"]).site_id.tolist()
    fold_of = {s: i % folds for i, s in enumerate(site_order)}
    groups = cal_sites.site_id.map(fold_of).to_numpy()
    for k, (tr, te) in enumerate(GroupKFold(folds).split(cal_sites, groups=groups)):
        tr_ids = set(cal_sites.site_id.iloc[tr])
        te_ids = set(cal_sites.site_id.iloc[te])
        m, f = _fit_predict(cal_sess[cal_sess.site_id.isin(tr_ids)], cal_sites.iloc[tr], naive,
                            cal_sess[cal_sess.site_id.isin(te_ids)], cal_sites.iloc[te].drop(columns="occupied"),
                            seed + k)
        oof.append(f.merge(ref, on=KEY))
        scales.append(m.scale)
        fb = m.predict(blind_sess, blind_sites, naive)
        blind_fold_preds.append(fb[KEY + ["p_hmm", "p_stack_lr", "p_stack_gbm", "p_stack_ctx"]].assign(fold=k))
        log(f"[ghost] fold {k + 1}/{folds}: evidence scale {m.scale}")
    oof = pd.concat(oof).sort_values(KEY).reset_index(drop=True)
    y = oof.occupied.to_numpy()

    metrics = {"occupancy": {}, "loss": {}}
    naive_p = oof.naive_detected.fillna(0).to_numpy()
    metrics["occupancy"]["naive_any_detection"] = {"acc@0.5": round(float((naive_p == y).mean()), 4)}
    two = (oof.n_det.fillna(0) >= 2).astype(int).to_numpy()
    metrics["occupancy"]["naive_two_detections"] = {"acc@0.5": round(float((two == y).mean()), 4)}
    for v in VARIANTS:
        metrics["occupancy"][v] = _metrics(y, oof[v].to_numpy())

    # ---- keep-if-better choice of the occupancy variant
    chosen = KEEP_ORDER[0]
    for v in KEEP_ORDER[1:]:
        if metrics["occupancy"][v]["log_loss"] < metrics["occupancy"][chosen]["log_loss"] - MARGIN:
            chosen = v
    metrics["chosen_variant"] = chosen

    # ---- loss detection: HMM exact path probability vs product of marginals of the chosen variant
    truth = _truth_changes(g.reference)
    loss_cands = {"hmm_path": oof.drop_duplicates(["site_id", "species_id"])[["site_id", "species_id", "p_loss_hmm"]]
                  .rename(columns={"p_loss_hmm": "p_loss"})}
    for v in ("p_hmm", chosen, "p_agg_gbm"):
        loss_cands[f"marginals_{v}"] = _loss_scores(oof, v)
    for name, s in loss_cands.items():
        j = truth.merge(s, on=["site_id", "species_id"])
        tau, f1 = _best_f1_threshold(j.true_loss.to_numpy(), j.p_loss.to_numpy())
        metrics["loss"][name] = {"auc": round(float(roc_auc_score(j.true_loss, j.p_loss)), 4),
                                 "f1@0.5": round(float(f1_score(j.true_loss, j.p_loss >= 0.5)), 4),
                                 "best_f1": round(f1, 4), "best_tau": tau}
    loss_choice = max(metrics["loss"], key=lambda k: metrics["loss"][k]["auc"])
    tau = metrics["loss"][loss_choice]["best_tau"]
    tau_lo = round(min(0.2, tau / 2), 3)
    metrics["loss_choice"] = loss_choice
    metrics["loss_thresholds"] = {"tau": tau, "tau_lo": tau_lo}
    metrics["evidence_scale_by_fold"] = scales

    # occupancy decision threshold for hard calls (tuned on OOF, reported separately from acc@0.5)
    grid = np.round(np.arange(0.3, 0.71, 0.01), 2)
    accs = [((oof[chosen].to_numpy() > t) == y).mean() for t in grid]
    occ_tau = float(grid[int(np.argmax(accs))])
    metrics["occupancy_threshold"] = {"tau": occ_tau, "oof_acc_at_tau": round(float(max(accs)), 4)}
    log(f"[ghost] chosen {chosen}: {metrics['occupancy'][chosen]}; loss via {loss_choice}: {metrics['loss'][loss_choice]}")

    # ---- final model on all CAL -> BLIND
    final, fb = _fit_predict(cal_sess, cal_sites, naive, blind_sess, blind_sites, seed)
    spread = pd.concat(blind_fold_preds).groupby(KEY)[chosen].agg(["min", "max", "std"]).reset_index()
    fb = fb.merge(spread, on=KEY, how="left").rename(columns={"min": "p_lo", "max": "p_hi", "std": "p_sd"})
    fb["split"] = "BLIND"
    oof["split"] = "CAL"
    oof["p_lo"] = oof["p_hi"] = oof[chosen]
    oof["p_sd"] = np.nan
    allp = pd.concat([oof.drop(columns="occupied"), fb], ignore_index=True)
    allp["p_occupied"] = allp[chosen]

    def loss_col(frame):
        if loss_choice == "hmm_path":
            return frame
        v = loss_choice.removeprefix("marginals_")
        ls = _loss_scores(frame, v).rename(columns={"p_loss": "p_loss_sel"})
        gw = frame.pivot_table(index=["site_id", "species_id"], columns="wave", values=v)
        ls["p_gain_sel"] = ((1 - gw["W0"]) * gw["W3"]).to_numpy()
        return frame.drop(columns=["p_loss_hmm", "p_gain_hmm"]).merge(ls, on=["site_id", "species_id"]).rename(
            columns={"p_loss_sel": "p_loss_hmm", "p_gain_sel": "p_gain_hmm"})

    allp = loss_col(allp)
    trends = classify_trends(allp, "p_occupied", "p_loss_hmm", "p_gain_hmm", tau, tau_lo)
    trends["split"] = trends.site_id.map(lambda s: "BLIND" if s in blind_ids else "CAL")

    # CAL check of the trend labels against truth
    tc = trends[trends.split == "CAL"].merge(truth, on=["site_id", "species_id"])
    lab = {}
    for t in ("genuine_loss", "misleading_loss", "genuine_gain", "misleading_gain", "uncertain", "stable"):
        sub = tc[tc.trend == t]
        lab[t] = {"n": int(len(sub)), "true_loss_rate": round(float(sub.true_loss.mean()), 3) if len(sub) else None,
                  "true_gain_rate": round(float(sub.true_gain.mean()), 3) if len(sub) else None}
    metrics["cal_trend_labels_vs_truth"] = lab

    regions = region_summary(allp, trends, g.sites, g.species, "p_occupied")
    truth_reg = g.reference.merge(g.sites[["site_id", "region"]]).pivot_table(index="region", columns="wave",
                                                                             values="occupied")
    metrics["cal_true_occupancy_by_region"] = truth_reg.round(3).to_dict(orient="index")

    # ---- field verification: BLIND sites, exact knapsack
    bt = trends[trends.split == "BLIND"]
    vals = site_values(bt, allp[allp.split == "BLIND"], g.species, "p_occupied")
    picks = select_sites(vals, g.sites, budget=budget, min_per_region=min_per_region)
    # validate the selection rule on CAL: errors at selected sites vs random feasible selections
    cv = site_values(trends[trends.split == "CAL"], allp[allp.split == "CAL"], g.species, "p_occupied")
    cal_pick = select_sites(cv, g.sites, budget=budget, min_per_region=min_per_region)
    err = oof.assign(err=((oof[chosen] > occ_tau).astype(int) != y).astype(int)).groupby("site_id").err.sum()
    rng = np.random.default_rng(seed)
    cs = g.sites.set_index("site_id").loc[cv.index]
    rand = []
    for _ in range(500):
        order = rng.permutation(cs.index)
        chosen_s, cost, per = [], 0, {r: 0 for r in cs.region.unique()}
        for r in per:  # satisfy region minimum first
            for s in [s for s in order if cs.region[s] == r][:min_per_region]:
                chosen_s.append(s)
                cost += cs.audit_cost[s]
        for s in order:
            if s not in chosen_s and cost + cs.audit_cost[s] <= budget:
                chosen_s.append(s)
                cost += cs.audit_cost[s]
        if cost <= budget:
            rand.append(err[chosen_s].sum())
    metrics["field_selection_cal_check"] = {
        "errors_caught_by_selection": int(err[cal_pick.site_id].sum()),
        "errors_caught_random_mean": round(float(np.mean(rand)), 2),
        "errors_caught_random_p95": float(np.percentile(rand, 95)),
        "sites": int(len(cal_pick)), "cost": float(cal_pick.audit_cost.sum()),
    }
    metrics["field_selection_blind"] = {"sites": int(len(picks)), "cost": float(picks.audit_cost.sum()),
                                        "by_region": picks.region.value_counts().to_dict()}

    # ---- write
    cols = ["split", "site_id", "species_id", "wave", "p_occupied", "p_lo", "p_hi", "p_sd", "p_hmm", "prior",
            "llr_sum", "n_sessions", "n_det", "naive_detected", "dead_frac"]
    allp[cols].sort_values(["split", *KEY]).to_csv(out / "occupancy_probabilities.csv", index=False)
    trends.to_csv(out / "trends.csv", index=False)
    regions.to_csv(out / "regions.csv", index=False)
    picks.to_csv(out / "field_verification.csv", index=False)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, default=float))
    _write_report(out, metrics, regions, picks, trends, g.issues)
    return metrics


def _md(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    rows = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    rows += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(rows)


def _write_report(out: Path, m: dict, regions: pd.DataFrame, picks: pd.DataFrame, trends: pd.DataFrame,
                  issues: dict) -> None:
    occ = m["occupancy"]
    lines = ["# Ghost Population: results", "",
             "Research model (`ooty_ml/ghost`). The dashboard serves another model, `backend/ooty_ghost`; its numbers are in",
             "`data/gold/ghost/metrics.json` and on the Ghost Population page.", "",
             "All CAL numbers are out-of-fold over held-out sites: no fit sees the sites it is scored on. The chosen method,",
             "the tuned occupancy threshold and tau were picked on these same out-of-fold predictions, so the accuracy at the",
             "tuned threshold and Best F1 are slightly optimistic. Acc@0.5 and F1@0.5 use a fixed cut: quote those.", "",
             "## Occupancy (CAL, site-grouped CV)", "", "| Method | Acc@0.5 | AUC | Log-loss | Brier | ECE |",
             "|---|---|---|---|---|---|"]
    for k, v in occ.items():
        lines.append(f"| {k} | {v.get('acc@0.5', '')} | {v.get('auc', '')} | {v.get('log_loss', '')} | "
                     f"{v.get('brier', '')} | {v.get('ece', '')} |")
    lines += ["", f"Chosen: **{m['chosen_variant']}** (keep-if-better, margin {MARGIN} log-loss). "
              f"Accuracy at tuned threshold {m['occupancy_threshold']['tau']}: {m['occupancy_threshold']['oof_acc_at_tau']}.",
              "", "## Local losses W0 -> W3 (CAL)", "", "| Scorer | AUC | F1@0.5 | Best F1 | tau |", "|---|---|---|---|---|"]
    for k, v in m["loss"].items():
        lines.append(f"| {k} | {v['auc']} | {v['f1@0.5']} | {v['best_f1']} | {v['best_tau']} |")
    lines += ["", "## Trend labels on CAL vs truth", "", "| Label | n | true loss rate | true gain rate |", "|---|---|---|---|"]
    for k, v in m["cal_trend_labels_vs_truth"].items():
        lines.append(f"| {k} | {v['n']} | {v['true_loss_rate']} | {v['true_gain_rate']} |")
    lines += ["", "## Regions (all sites)", "", _md(regions), "",
              "## Field verification (BLIND, budget used "
              f"{m['field_selection_blind']['cost']})", "",
              _md(picks[["region", "site_id", "audit_cost", "value", "value_per_cost"]]), "",
              f"CAL check of the selection rule: {m['field_selection_cal_check']}", "",
              "## BLIND trend labels", "", _md(trends[trends.split == "BLIND"].trend.value_counts().reset_index()), "",
              "## Data issues repaired", "", "```json", json.dumps(issues, indent=2), "```"]
    (out / "report.md").write_text("\n".join(lines) + "\n")
