"""Turn occupancy posteriors into the mission's decisions.

- classify each site x species trend: genuine loss / genuine gain / misleading loss /
  misleading gain / stable / uncertain, with the observation driver that explains a
  misleading pattern (firmware change, dead sensors)
- region summaries: naive vs corrected trends, expected weighted losses, uncertainty
- field verification: an exact 0/1 knapsack (MILP) under the budget, >= k sites per region
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp


def entropy_bits(p) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), 1e-9, 1 - 1e-9)
    return -(p * np.log2(p) + (1 - p) * np.log2(1 - p))


def classify_trends(f: pd.DataFrame, p_col: str, loss_col: str, gain_col: str, tau: float, tau_lo: float) -> pd.DataFrame:
    """One row per site x species with a trend label and its evidence.

    tau: probability above which a loss/gain is called genuine; tau_lo: below which it is ruled out.
    """
    w = f.pivot_table(index=["site_id", "species_id"], columns="wave", values=[p_col, "naive_detected", "n_f2",
                                                                            "n_sessions", "dead_frac"])
    out = pd.DataFrame(index=w.index)
    out["p_w0"] = w[p_col]["W0"]
    out["p_w3"] = w[p_col]["W3"]
    out["naive_w0"] = w["naive_detected"]["W0"].fillna(0)
    out["naive_w3"] = w["naive_detected"]["W3"].fillna(0)
    out["f2_share_w3"] = (w["n_f2"]["W3"] / w["n_sessions"]["W3"].replace(0, np.nan)).fillna(0)
    out["dead_w0"] = w["dead_frac"]["W0"].fillna(0)
    out["dead_w3"] = w["dead_frac"]["W3"].fillna(0)
    chain = f.drop_duplicates(["site_id", "species_id"]).set_index(["site_id", "species_id"])
    out["p_loss"] = chain[loss_col]
    out["p_gain"] = chain[gain_col]
    out = out.reset_index()

    naive_loss = (out.naive_w0 == 1) & (out.naive_w3 == 0)
    naive_gain = (out.naive_w0 == 0) & (out.naive_w3 == 1)
    label = np.full(len(out), "stable", dtype=object)
    label[(out.p_loss >= tau).to_numpy()] = "genuine_loss"
    label[(out.p_gain >= tau).to_numpy()] = "genuine_gain"
    unsure = ((out.p_loss > tau_lo) & (out.p_loss < tau)) | ((out.p_gain > tau_lo) & (out.p_gain < tau))
    label[(unsure & (label == "stable")).to_numpy()] = "uncertain"
    label[(naive_loss & (out.p_loss <= tau_lo)).to_numpy()] = "misleading_loss"
    label[(naive_gain & (out.p_gain <= tau_lo)).to_numpy()] = "misleading_gain"
    out["trend"] = label

    def driver(r):
        if r.trend == "misleading_gain" and r.f2_share_w3 > 0.5:
            return "firmware F2 false positives"
        if r.trend == "misleading_loss" and r.dead_w3 > r.dead_w0 + 0.05:
            return "more dead sensors in W3"
        if r.trend == "misleading_loss":
            return "low detectability (missed, not absent)"
        if r.trend == "misleading_gain":
            return "chance false positives"
        return ""

    out["driver"] = out.apply(driver, axis=1)
    return out


def region_summary(f: pd.DataFrame, trends: pd.DataFrame, sites: pd.DataFrame, species: pd.DataFrame,
                   p_col: str) -> pd.DataFrame:
    rg = sites.set_index("site_id").region
    wt = species.set_index("species_id").conservation_weight
    f = f.assign(region=f.site_id.map(rg))
    naive = f.pivot_table(index="region", columns="wave", values="naive_detected", aggfunc="mean")
    corr = f.pivot_table(index="region", columns="wave", values=p_col, aggfunc="mean")
    t = trends.assign(region=trends.site_id.map(rg), w=trends.species_id.map(wt))
    t["unc"] = entropy_bits(t.p_loss)
    agg = t.groupby("region").agg(
        expected_losses=("p_loss", "sum"),
        weighted_expected_losses=("p_loss", lambda s: float((s * t.loc[s.index, "w"]).sum())),
        genuine_losses=("trend", lambda s: int((s == "genuine_loss").sum())),
        misleading_losses=("trend", lambda s: int((s == "misleading_loss").sum())),
        misleading_gains=("trend", lambda s: int((s == "misleading_gain").sum())),
        uncertain=("trend", lambda s: int((s == "uncertain").sum())),
        mean_loss_uncertainty_bits=("unc", "mean"),
    )
    agg["naive_trend_w0_w3"] = naive["W3"] - naive["W0"]
    agg["corrected_trend_w0_w3"] = corr["W3"] - corr["W0"]
    for w in ("W0", "W3"):
        agg[f"naive_{w}"] = naive[w]
        agg[f"corrected_{w}"] = corr[w]
    agg["priority_score"] = agg.weighted_expected_losses * (1 + agg.mean_loss_uncertainty_bits)
    return agg.sort_values("priority_score", ascending=False).round(4).reset_index()


def site_values(trends: pd.DataFrame, f: pd.DataFrame, species: pd.DataFrame, p_col: str) -> pd.Series:
    """Value of verifying a site = conservation-weighted uncertainty about what is there now and
    whether it was lost: sum_k w_k * (H(p_W3) + H(p_loss))."""
    wt = species.set_index("species_id").conservation_weight
    w3 = f[f.wave == "W3"].set_index(["site_id", "species_id"])[p_col]
    t = trends.set_index(["site_id", "species_id"])
    v = (entropy_bits(w3.reindex(t.index)) + entropy_bits(t.p_loss)) * t.index.get_level_values(1).map(wt).to_numpy()
    return pd.Series(v, index=t.index).groupby(level=0).sum()


def select_sites(values: pd.Series, sites: pd.DataFrame, budget: float = 30, min_per_region: int = 2) -> pd.DataFrame:
    """Exact 0/1 knapsack: maximise total value s.t. cost <= budget, >= min_per_region per region."""
    s = sites.set_index("site_id").loc[values.index]
    n = len(s)
    cost = s.audit_cost.to_numpy(dtype=float)
    regions = sorted(s.region.unique())
    A = [cost]
    lb = [-np.inf]
    ub = [budget]
    for r in regions:
        A.append((s.region == r).to_numpy(dtype=float))
        lb.append(min_per_region)
        ub.append(np.inf)
    res = milp(
        c=-values.to_numpy(dtype=float),
        constraints=LinearConstraint(np.vstack(A), lb, ub),
        integrality=np.ones(n),
        bounds=Bounds(0, 1),
    )
    if not res.success:
        raise RuntimeError(f"site selection infeasible: {res.message}")
    pick = res.x > 0.5
    out = s[pick].assign(value=values[pick].round(4), value_per_cost=(values[pick] / cost[pick]).round(4))
    return out.reset_index().sort_values(["region", "value"], ascending=[True, False])
