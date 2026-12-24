"""GBIF wild records of every known class: points (spread over countries) and month counts per country."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests
import yaml


def classes(root: Path) -> pd.DataFrame:
    """modality, class, GBIF taxon key (or empty), scientific name: from the photo and sound configs."""
    pc = yaml.safe_load((root / "backend/config/photo.yaml").read_text())
    ac = yaml.safe_load((root / "backend/config/audio.yaml").read_text())
    rows = []
    for k, v in ac["known"].items():
        rows.append(("audio", k, str(v[0]), str(v[1])))
    inat = {**pc["inat"]["known"], **pc["inat"]["also_on_traps"]}
    for k, names in pc["known"].items():
        if k in inat:
            continue
        sci = next((n for n in names if " " in n and "_" not in n), names[0].replace("_", " "))
        rows.append(("image", k, "", sci))
    for k, v in inat.items():
        rows.append(("image", k, str(v[0]), str(v[1])))
    return pd.DataFrame(rows, columns=["modality", "class", "taxon_key", "scientific"])


class Gbif:
    def __init__(self, cfg: dict):
        self.g, self.ua = cfg["gbif"], {"User-Agent": cfg["user_agent"]}

    def get(self, url: str, params: dict) -> dict:
        for attempt in range(5):
            try:
                r = requests.get(url, params=params, headers=self.ua, timeout=60)
                if r.status_code == 200:
                    return r.json()
            except requests.RequestException:
                pass
            time.sleep(2 * (attempt + 1))
        return {}  # one failing slice is skipped, not the whole class

    def key(self, scientific: str) -> str:
        j = self.get(self.g["match"], {"name": scientific})
        return str(j.get("acceptedUsageKey") or j.get("usageKey") or "")

    def records(self, key: str) -> tuple[list[dict], list[dict]]:
        g = self.g
        base = {
            "taxonKey": key,
            "hasCoordinate": "true",
            "hasGeospatialIssue": "false",
            "occurrenceStatus": "PRESENT",
            "basisOfRecord": g["basis"],
        }
        fac = self.get(g["search"], {**base, "limit": 0, "facet": "country", "facetLimit": 80})
        counts = {c["name"]: int(c["count"]) for c in (fac.get("facets") or [{}])[0].get("counts", [])}
        total = sum(counts.values()) or 1
        pts, months = [], []
        for country, n in sorted(counts.items(), key=lambda t: -t[1])[: g["countries"]]:
            want = int(min(n, g["page"], max(15, round(g["per_class"] * n / total))))
            if n >= 30:
                mf = self.get(g["search"], {**base, "country": country, "limit": 0, "facet": "month", "facetLimit": 12})
                for c in (mf.get("facets") or [{}])[0].get("counts", []):
                    months.append({"country": country, "month": int(c["name"]), "count": int(c["count"])})
            for o in self.get(g["search"], {**base, "country": country, "limit": want}).get("results", []):
                pts.append(
                    {
                        "occ_key": str(o.get("key")),
                        "lat": o.get("decimalLatitude"),
                        "lon": o.get("decimalLongitude"),
                        "month": o.get("month"),
                        "country": country,
                    }
                )
        return pts, months


def download(cfg: dict, root: Path) -> dict:
    """Resumable: one file pair per class under data/place/parts."""
    gb, parts = Gbif(cfg), root / cfg["work"] / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    c = classes(root)
    c["taxon_key"] = [k or gb.key(s) for k, s in zip(c.taxon_key, c.scientific, strict=True)]

    def one(r) -> str:
        name = f"{r.modality}__{r[2]}"  # r[2] is the class: a Python keyword, so itertuples renames the field
        if (parts / f"{name}.pts.parquet").exists():
            return name
        pts, months = gb.records(r.taxon_key)
        pd.DataFrame(months, columns=["country", "month", "count"]).to_parquet(parts / f"{name}.mon.parquet")
        pd.DataFrame(pts, columns=["occ_key", "lat", "lon", "month", "country"]).to_parquet(
            parts / f"{name}.pts.parquet"
        )
        return name

    with ThreadPoolExecutor(cfg["workers"]) as ex:
        done = list(ex.map(one, c.itertuples()))
    c.to_parquet(root / cfg["work"] / "classes.parquet")
    pts = sum(len(pd.read_parquet(parts / f"{n}.pts.parquet")) for n in done)
    return {"classes": len(c), "points": pts, "no_taxon_key": c[c.taxon_key == ""]["class"].tolist()}
