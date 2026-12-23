"""Where and when a class is recorded: distance to the nearest wild record, and the share of records in a month."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

EARTH_KM = 6371.0


def _xyz(lat, lon) -> np.ndarray:
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=-1)


def _chord(km: float) -> float:
    return 2 * np.sin(km / EARTH_KM / 2)


def _km(chord) -> np.ndarray:
    return 2 * EARTH_KM * np.arcsin(np.clip(np.asarray(chord) / 2, 0, 1))


class Place:
    """One record set per (modality, class). `leave_out` removes records that are themselves test files."""

    def __init__(self, cfg: dict, root: Path, leave_out: set[str] | None = None):
        self.cfg, parts = cfg, root / cfg["work"] / "parts"
        self.c: dict[tuple[str, str], dict] = {}
        for f in sorted(parts.glob("*.pts.parquet")):
            mod, name = f.name.removesuffix(".pts.parquet").split("__", 1)
            p = pd.read_parquet(f).dropna(subset=["lat", "lon"])
            if leave_out:
                p = p[~p.occ_key.astype(str).isin(leave_out)]
            if len(p) < 2:
                continue
            x = _xyz(p.lat, p.lon)
            n = np.array([len(v) for v in cKDTree(x).query_ball_point(x, _chord(cfg["isolated_km"]))])
            p, x = p[n > 1], x[n > 1]  # a record with nobody near it is more likely a mistake than a range
            if len(p) == 0:
                continue
            m = pd.read_parquet(parts / f"{mod}__{name}.mon.parquet")
            self.c[(mod, name)] = {
                "tree": cKDTree(x),
                "country": p.country.to_numpy(),
                "months": m.pivot_table(index="country", columns="month", values="count", aggfunc="sum", fill_value=0),
            }

    def far_km(self, mod: str, name: str, lat: float, lon: float) -> float:
        s = self.c.get((mod, name))
        if s is None or not np.isfinite([lat, lon]).all():
            return float("nan")
        return float(_km(s["tree"].query(_xyz(lat, lon))[0]))

    def season(self, mod: str, name: str, lat: float, lon: float, month: int) -> float:
        """Share of the records near the file (countries with a record within near_km) that fall in this month,
        averaged with its two neighbouring months; nan when there are too few records to say."""
        s = self.c.get((mod, name))
        if s is None or not month or not np.isfinite([lat, lon]).all():
            return float("nan")
        near = s["tree"].query_ball_point(_xyz(lat, lon), _chord(self.cfg["near_km"]))
        countries = set(s["country"][near]) & set(s["months"].index)
        if not countries:
            return float("nan")
        m = s["months"].loc[sorted(countries)].sum().reindex(range(1, 13), fill_value=0).to_numpy(float)
        if m.sum() < self.cfg["season_min_records"]:
            return float("nan")
        i = int(month) - 1
        return float((m[(i - 1) % 12] + m[i] + m[(i + 1) % 12]) / 3 / m.sum())

    def check(self, mod: str, name: str, lat, lon, month, rule: dict) -> tuple[str | None, float, float]:
        """A reason to withdraw the name (or None), the distance and the season share."""
        km = self.far_km(mod, name, lat, lon) if lat is not None and lon is not None else float("nan")
        sp = self.season(mod, name, lat, lon, month) if lat is not None and lon is not None else float("nan")
        if rule.get("far_km") and np.isfinite(km) and km > rule["far_km"]:
            return "far_from_known_records", km, sp
        if rule.get("season_below") and np.isfinite(sp) and sp < rule["season_below"]:
            return "out_of_season", km, sp
        return None, km, sp
