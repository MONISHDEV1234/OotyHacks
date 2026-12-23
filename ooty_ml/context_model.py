"""Context model for the season / place / habitat checks (step 3), built from open records.

Per known species (key = species_key of its head):
  * points  — wild GBIF records (the "build" half; the other half is kept for evaluation) + train-split
              item coordinates. Isolated points (no other record within ISOLATION_KM) are dropped.
  * month   — month of each point, so the season check can use only records near the file's location
              (a frog calls in March in Texas but in June in Ontario), else all records.
  * biome   — RESOLVE Ecoregions 2017 biome of each point; the habitat check asks how often the species
              is recorded in the biome where the file was taken.
GBIF records are split build/eval by occurrence key parity, so evaluation never reuses a build point.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ISOLATION_KM = 300.0
NEAR_KM = 1000.0
EARTH_KM = 6371.0


def is_build(occ_key) -> bool:
    return int(occ_key) % 2 == 0


def _xyz(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=1)


def _chord(km: float) -> float:
    return 2 * math.sin(km / (2 * EARTH_KM))


def chord_to_km(c: np.ndarray) -> np.ndarray:
    return 2 * EARTH_KM * np.arcsin(np.clip(c / 2, 0, 1))


def drop_isolated(lat: np.ndarray, lon: np.ndarray, min_neighbours: int = 1) -> np.ndarray:
    """Mask of points that have at least `min_neighbours` other points within ISOLATION_KM."""
    from scipy.spatial import cKDTree

    if len(lat) < 30:
        return np.ones(len(lat), bool)
    X = _xyz(lat, lon)
    t = cKDTree(X)
    n = np.array([len(v) - 1 for v in t.query_ball_point(X, _chord(ISOLATION_KM))])
    return n >= min_neighbours


class Biomes:
    """Point -> (biome, ecoregion) lookup on RESOLVE Ecoregions 2017 polygons."""

    def __init__(self, eco_dir: Path):
        import shapefile
        from shapely.geometry import shape
        from shapely.strtree import STRtree

        shp = next(Path(eco_dir).rglob("*.shp"))
        r = shapefile.Reader(str(shp), encoding="latin-1")
        fields = [f[0] for f in r.fields[1:]]
        bi, ei = fields.index("BIOME_NAME"), fields.index("ECO_NAME")
        geoms, self.biome, self.eco = [], [], []
        for sr in r.iterShapeRecords():
            if not sr.shape.points:
                continue
            geoms.append(shape(sr.shape.__geo_interface__))
            self.biome.append(str(sr.record[bi]))
            self.eco.append(str(sr.record[ei]))
        self.tree = STRtree(geoms)
        self.geoms = geoms

    def lookup(self, lat: np.ndarray, lon: np.ndarray) -> tuple[list[str], list[str]]:
        from shapely import points

        pts = points(np.asarray(lon, float), np.asarray(lat, float))
        hit_p, hit_g = self.tree.query(pts, predicate="intersects")
        b, e = [""] * len(pts), [""] * len(pts)
        for p, g in zip(hit_p, hit_g):
            if not b[p] and self.biome[g] not in ("N/A", "Rock and Ice", ""):
                b[p], e[p] = self.biome[g], self.eco[g]
        return b, e


def build_points(occ: pd.DataFrame, keys: dict[str, str], train_pts: dict[str, np.ndarray], biomes: Biomes | None,
                 month_counts: pd.DataFrame | None = None) -> dict[str, Any]:
    """species_key -> point arrays (lat, lon, country, biome) + month counts per country (all GBIF records)."""
    o = occ.dropna(subset=["lat", "lon"]).copy()
    o = o[o["occ_key"].map(is_build)]
    out: dict[str, Any] = {}
    for sk, k in keys.items():
        g = o[o["taxon_key"].astype(str) == str(k)]
        lat, lon = g["lat"].to_numpy(float), g["lon"].to_numpy(float)
        ctry = g["country"].fillna("").astype(str).to_numpy(object) if "country" in g else np.array([""] * len(g), object)
        if sk in train_pts and len(train_pts[sk]):
            tp = np.asarray(train_pts[sk], float)
            lat, lon = np.concatenate([lat, tp[:, 0]]), np.concatenate([lon, tp[:, 1]])
            ctry = np.concatenate([ctry, np.array([""] * len(tp), object)])
        if not len(lat):
            continue
        keep = drop_isolated(lat, lon)
        lat, lon, ctry = lat[keep], lon[keep], ctry[keep]
        bio = biomes.lookup(lat, lon)[0] if biomes is not None else [""] * len(lat)
        mc: dict[str, list[int]] = {}
        if month_counts is not None and len(month_counts):
            for c, gm in month_counts[month_counts["taxon_key"].astype(str) == str(k)].groupby("country"):
                v = np.zeros(12, int)
                v[gm["month"].to_numpy(int) - 1] = gm["count"].to_numpy(int)
                mc[str(c)] = v.tolist()
        out[sk] = {"lat": lat.round(3).tolist(), "lon": lon.round(3).tolist(), "country": ctry.tolist(), "biome": bio,
                   "month_counts": mc}
    return out


class ContextIndex:
    """Fast queries over the per-species points."""

    def __init__(self, points: dict[str, Any]):
        from scipy.spatial import cKDTree

        self.sp: dict[str, dict[str, Any]] = {}
        for sk, d in points.items():
            lat, lon = np.asarray(d["lat"], float), np.asarray(d["lon"], float)
            X = _xyz(lat, lon)
            self.sp[sk] = {"tree": cKDTree(X), "country": np.asarray(d.get("country", [""] * len(lat)), object),
                           "biome": np.asarray(d["biome"], object), "n": len(lat),
                           "mc": {c: np.asarray(v, float) for c, v in d.get("month_counts", {}).items()}}

    def has(self, sk: str) -> bool:
        return sk in self.sp

    def range_km(self, sk: str, lat: float, lon: float) -> float:
        d, _ = self.sp[sk]["tree"].query(_xyz(np.array([lat]), np.array([lon]))[0])
        return float(chord_to_km(np.array([d]))[0])

    def season_p(self, sk: str, month: int, lat: float | None = None, lon: float | None = None, min_n: int = 20) -> tuple[float, int, str]:
        """Share of the species' records in this month (+-1 month at weight 0.5), from the countries that
        have records within NEAR_KM of the file when its location is known, else from all countries."""
        s = self.sp[sk]
        if not s["mc"]:
            return float("nan"), 0, "none"
        countries, scope = list(s["mc"]), "all"
        if lat is not None and lon is not None:
            idx = s["tree"].query_ball_point(_xyz(np.array([lat]), np.array([lon]))[0], _chord(NEAR_KM))
            near = {c for c in s["country"][idx] if c and c in s["mc"]}
            if near and sum(s["mc"][c].sum() for c in near) >= min_n:
                countries, scope = sorted(near), "near"
        h = np.sum([s["mc"][c] for c in countries], axis=0)
        n = int(h.sum())
        if n < min_n:
            return float("nan"), n, scope
        h = h + 0.25
        sm = h + 0.5 * np.roll(h, 1) + 0.5 * np.roll(h, -1)
        return float(sm[month - 1] / sm.sum()), n, scope

    def biome_p(self, sk: str, biome: str) -> tuple[float, int]:
        b = self.sp[sk]["biome"]
        b = b[b != ""]
        if not len(b) or not biome:
            return float("nan"), int(len(b))
        return float((np.sum(b == biome) + 0.5) / (len(b) + 1.0)), int(len(b))
