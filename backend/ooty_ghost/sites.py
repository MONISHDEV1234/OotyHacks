"""Which sites to visit: the most useful set within the budget, with a minimum per region.

A site's value is how much a visit could settle, weighted by conservation importance: the uncertainty about
presence now, plus the uncertainty about whether a species was lost. Solved exactly, not greedily.
"""

from __future__ import annotations

import numpy as np


def uncertainty(p: np.ndarray) -> np.ndarray:
    """Entropy in bits: 0 when certain, 1 at 50/50."""
    q = np.clip(p, 1e-12, 1 - 1e-12)
    return -(q * np.log2(q) + (1 - q) * np.log2(1 - q))


def site_values(present_now: np.ndarray, lost: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """All inputs are site × species (weight: per species)."""
    return ((uncertainty(present_now) + uncertainty(lost)) * weight).sum(1)


def choose(value, cost, region, budget: int, min_per_region: int) -> list[int]:
    """Exact choice. Per region: best value for each (spend, sites taken up to the minimum); then join regions."""
    value, cost = np.asarray(value, float), np.asarray(cost)
    if np.any(cost != np.round(cost)) or np.any(cost < 0):
        raise ValueError("audit costs must be whole, non-negative numbers")
    cost = cost.astype(int)
    total: dict[int, tuple[float, tuple[int, ...]]] = {0: (0.0, ())}
    for r in sorted(set(region)):
        table = {(0, 0): (0.0, ())}
        for i in np.flatnonzero(np.asarray(region) == r):
            new = dict(table)
            for (c, n), (v, picked) in table.items():
                key = (c + cost[i], min(n + 1, min_per_region))
                if key[0] <= budget and v + value[i] > new.get(key, (-1.0,))[0]:
                    new[key] = (v + value[i], (*picked, int(i)))
            table = new
        full = {c: x for (c, n), x in table.items() if n == min_per_region}
        joined: dict[int, tuple[float, tuple[int, ...]]] = {}
        for c1, (v1, p1) in total.items():
            for c2, (v2, p2) in full.items():
                if c1 + c2 <= budget and v1 + v2 > joined.get(c1 + c2, (-1.0,))[0]:
                    joined[c1 + c2] = (v1 + v2, p1 + p2)
        total = joined
    if not total:
        raise ValueError(f"no plan fits: budget {budget}, at least {min_per_region} sites in every region")
    return sorted(max(total.values(), key=lambda x: x[0])[1])
