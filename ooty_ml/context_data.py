"""Download the open data the context checks need (run once, online; everything after is offline).

* GBIF occurrences (api.gbif.org, no key): for every known species and every val-unknown species, ~1,500
  wild records with coordinates spread over countries (and states/provinces of dominant countries), plus
  exact month counts per country over all records. Zoo animals (LIVING_SPECIMEN), museum and fossil
  records are excluded.
  Only scientific names / GBIF taxon keys are sent.
* RESOLVE Ecoregions 2017 (Dinerstein et al. 2017, CC-BY 4.0): ecoregion + biome polygons, used to give
  every coordinate a habitat (biome).
Files go to <cache>/bronze/context/ (data, never committed).
"""

from __future__ import annotations

import json
import time
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from ooty_ml.config import MLConfig
from ooty_ml.taxonomy_table import clean

GBIF = "https://api.gbif.org/v1"
UA = {"User-Agent": "ooty-ml-context/1.0 (research; occurrence ranges)"}
BASIS = ("HUMAN_OBSERVATION", "MACHINE_OBSERVATION", "OBSERVATION", "MATERIAL_SAMPLE", "OCCURRENCE")
ECO_URL = "https://storage.googleapis.com/teow2016/Ecoregions2017.zip"
PAGE = 300
MAX_COUNTRIES = 40  # by record count; the rest hold well under 1 % of records for every species here
STATE_SLICES = False  # on: also slice dominant countries by state (much slower on GBIF)


def context_dir(cfg: MLConfig) -> Path:
    d = cfg.data_cfg.bronze_dir / "context"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _get(url: str, params: dict[str, Any]) -> dict[str, Any]:
    for attempt in range(5):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=60)
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GBIF request failed: {url} {params}")


def target_species(cfg: MLConfig) -> pd.DataFrame:
    """species_key, scientific name, GBIF key for known + val-unknown species of both modalities."""
    rows = []
    for mod, f in (("audio", "media_audio.parquet"), ("image", "media_images.parquet")):
        s = pd.read_parquet(cfg.silver_dir / f, columns=["role", "species_key", "scientific_name", "gbif_accepted_key", "gbif_key"])
        s = s[s["role"].isin(["known", "val_unknown"])]
        for sk, g in s.groupby("species_key"):
            key = next((clean(k) for k in list(g["gbif_accepted_key"]) + list(g["gbif_key"]) if clean(k)), "")
            sci = next((clean(n) for n in g["scientific_name"] if clean(n)), "")
            rows.append({"modality": mod, "species_key": str(sk), "role": g["role"].iat[0], "scientific_name": sci, "gbif_key": key})
    return pd.DataFrame(rows)


def _resolve_key(sci: str) -> str:
    j = _get(f"{GBIF}/species/match", {"name": " ".join(sci.split()[:2])})
    return str(j.get("acceptedUsageKey") or j.get("usageKey") or "")


def _species_records(sk: str, k: str, target: int) -> tuple[list[dict], list[dict], int]:
    """Points (spread over countries, and over states/provinces inside dominant countries) and exact
    month counts per country (facets over all records, so seasons are not biased to recent years)."""
    base = {"taxonKey": k, "hasCoordinate": "true", "hasGeospatialIssue": "false", "occurrenceStatus": "PRESENT",
            "basisOfRecord": list(BASIS)}
    fac = _get(f"{GBIF}/occurrence/search", {**base, "limit": 0, "facet": "country", "facetLimit": 80})
    counts = {c["name"]: int(c["count"]) for c in (fac.get("facets") or [{}])[0].get("counts", [])}
    total = sum(counts.values()) or 1
    counts = dict(sorted(counts.items(), key=lambda t: -t[1])[:MAX_COUNTRIES])
    recs: list[dict] = []
    months: list[dict] = []

    def _safe(params: dict) -> dict:
        try:
            return _get(f"{GBIF}/occurrence/search", params)
        except RuntimeError:
            return {}  # one failing slice is skipped, not the whole species

    def _take(params: dict, n: int, country: str) -> None:
        for o in _safe({**base, **params, "limit": n}).get("results", []):
            recs.append({"taxon_key": k, "occ_key": o.get("key"), "lat": o.get("decimalLatitude"), "lon": o.get("decimalLongitude"),
                         "month": o.get("month"), "year": o.get("year"), "basis": o.get("basisOfRecord"), "country": country,
                         "uncertainty_m": o.get("coordinateUncertaintyInMeters")})

    for country, n in counts.items():
        want = int(min(n, max(15, round(target * n / total))))
        mf = _safe({**base, "country": country, "limit": 0, "facet": "month", "facetLimit": 12}) if n >= 30 else {}
        for c in (mf.get("facets") or [{}])[0].get("counts", []):
            months.append({"taxon_key": k, "country": country, "month": int(c["name"]), "count": int(c["count"])})
        if STATE_SLICES and want > PAGE and n > 2000:  # dominant country: spread over its states / provinces
            sf = _safe({**base, "country": country, "limit": 0, "facet": "stateProvince", "facetLimit": 25})
            states = {c["name"]: int(c["count"]) for c in (sf.get("facets") or [{}])[0].get("counts", [])}
            st_total = sum(states.values()) or 1
            for st, sn in states.items():
                _take({"country": country, "stateProvince": st}, int(min(sn, PAGE, max(8, round(want * sn / st_total)))), country)
        else:
            _take({"country": country}, min(want, PAGE), country)
    return recs, months, int(fac.get("count", 0))


def fetch_occurrences(cfg: MLConfig, *, target: int = 1500, workers: int = 6, log=print) -> Path:
    from concurrent.futures import ThreadPoolExecutor

    d = context_dir(cfg)
    out, out_m = d / "gbif_occurrences.parquet", d / "gbif_month_counts.parquet"
    sp = target_species(cfg)
    keys = {}
    for r in sp.itertuples():
        keys[r.species_key] = str(r.gbif_key).split(".")[0] if r.gbif_key else _resolve_key(r.scientific_name)
    todo = sorted({k for k in keys.values() if k})
    name = {k: sk for sk, k in keys.items()}
    parts = d / "gbif_parts"
    parts.mkdir(exist_ok=True)
    left = [k for k in todo if not (parts / f"{k}.pts.parquet").exists()]

    def _one(kk: str) -> str:
        recs, months, n = _species_records(name[kk], kk, target)
        pd.DataFrame(months, columns=["taxon_key", "country", "month", "count"]).to_parquet(parts / f"{kk}.mon.parquet", index=False)
        pd.DataFrame(recs).to_parquet(parts / f"{kk}.pts.parquet", index=False)  # written last = species done
        return f"gbif {name[kk]} (taxon {kk}): {n} records, kept {len(recs)} points, {len(months)} country-month counts"

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for msg in ex.map(_one, left):
            log(msg)
    pd.concat([pd.read_parquet(parts / f"{k}.pts.parquet") for k in todo], ignore_index=True).to_parquet(out, index=False)
    pd.concat([pd.read_parquet(parts / f"{k}.mon.parquet") for k in todo], ignore_index=True).to_parquet(out_m, index=False)
    (d / "species_keys.json").write_text(json.dumps(keys, indent=1))
    return out


def fetch_ecoregions(cfg: MLConfig, log=print) -> Path:
    d = context_dir(cfg)
    z = d / "Ecoregions2017.zip"
    if not z.exists():
        log("downloading RESOLVE Ecoregions 2017 (~150 MB)")
        with requests.get(ECO_URL, headers=UA, stream=True, timeout=600) as r:
            r.raise_for_status()
            tmp = z.with_suffix(".part")
            with tmp.open("wb") as f:
                for b in r.iter_content(1 << 20):
                    f.write(b)
            tmp.replace(z)
    ex = d / "ecoregions"
    if not ex.exists():
        with zipfile.ZipFile(z) as zf:
            zf.extractall(ex)
    return ex


def run_context_data(cfg: MLConfig) -> dict[str, Any]:
    occ = fetch_occurrences(cfg)
    eco = fetch_ecoregions(cfg)
    o = pd.read_parquet(occ)
    return {"occurrences": str(occ), "n_records": int(len(o)), "n_taxa": int(o["taxon_key"].nunique()), "ecoregions": str(eco)}
