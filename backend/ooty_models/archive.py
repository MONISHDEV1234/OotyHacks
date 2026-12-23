"""The items the dashboard shows: held-out photos and recordings with a real place and time.

Writes what the cleaning pipeline (`python -m ooty_data silver`) reads: one manifest per collection, species facts,
sites, Red List codes and elevations. Everything is public GBIF / iNaturalist and Copernicus data. Answers are cached,
so a second run asks only for what is missing.
"""

from __future__ import annotations

import json
import math
import re
import urllib.error
import urllib.parse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

import numpy as np
import pandas as pd
import yaml

from ooty_audio.data import ask
from ooty_data.io import read_json, write_json, write_parquet


def read(root: Path, name: str) -> dict:
    return yaml.safe_load((root / "backend" / "config" / f"{name}.yaml").read_text())


def cached(path: Path, url: str, agent: str, **params) -> dict:
    """The answer to one public question, kept as a file. No record (404) is an answer too: {}."""
    if path.exists():
        return read_json(path)
    try:
        with ask(url + ("?" + urllib.parse.urlencode(params, doseq=True) if params else ""), agent) as r:
            body = r.read()
            got = json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        got = {}
    write_json(path, got)
    return got


def held_out(cfg: dict, root: Path) -> pd.DataFrame:
    """Photos and recordings that took no part in training or in any choice, inside the region."""
    from ooty_audio import embed as sound
    from ooty_photo import run as photo

    a_cfg, p_cfg = read(root, "audio"), read(root, "photo")
    p, _, _ = photo.load(p_cfg, root)
    p = p[(p.split == "final") & (p.source == "inat") & ~p.extra]
    a = sound.recordings(a_cfg, root)
    a = a[a.split == "test"]
    p = p.assign(kind="image", source="inat", file=f"{p_cfg['data']}/images/" + p.local, type="image/jpeg")
    p = p.assign(group=p.role.map({"known": "known", "unknown": "test_unknown"}), person=p.camera)
    a = a.assign(kind="audio", source="inat_sounds", file=f"{a_cfg['data']}/" + a.local, type="audio/*")
    a = a.assign(person=a.recordist)
    keep = ["id", "kind", "source", "file", "type", "group", "species", "sha256", "licence", "credit", "person"]
    m = pd.concat([p[[*keep, "lat", "lon"]], a[[*keep, "lat", "lon"]]], ignore_index=True)
    s, n, w, e = cfg["region"]
    return m[m.lat.between(s, n) & m.lon.between(w, e)].reset_index(drop=True)


def district(d: dict) -> tuple[str, str, str] | None:
    g = d.get("gadm") or {}
    if not g.get("level2"):
        return None
    return g["level2"]["gid"], g["level2"]["name"], g["level1"]["name"]


def site_id(name: str) -> str:
    return "site_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def tile(cfg: dict, root: Path, south: int, west: int) -> np.ndarray | None:
    """One square degree of heights, first row in the north. None over the sea, where there is no tile."""
    import cv2

    name = f"Copernicus_DSM_COG_30_N{south:02d}_00_E{west:03d}_00_DEM"
    path = root / "data" / "bronze" / "dem" / "tiles" / f"{name}.tif"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with ask(f"{cfg['elevation']['tiles']}/{name}/{name}.tif", cfg["user_agent"]) as r:
                body = r.read()
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            body = b""
        path.with_suffix(".part").write_bytes(body)
        path.with_suffix(".part").replace(path)
    if not path.stat().st_size:
        return None
    level = cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    grid = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    cv2.utils.logging.setLogLevel(level)
    return grid


def elevations(cfg: dict, root: Path, points: set[tuple[float, float]]) -> dict[tuple[float, float], float]:
    """Height above sea of every point, from the Copernicus 90 m tiles (docs/dataExtraction/sources/D7, fallback)."""
    by_tile = defaultdict(list)
    for a, b in points:
        by_tile[math.floor(a), math.floor(b)].append((a, b))
    with ThreadPoolExecutor(cfg["workers"]) as ex:
        grids = list(ex.map(lambda k: tile(cfg, root, *k), by_tile))
    out = {}
    for ((south, west), mine), grid in zip(by_tile.items(), grids, strict=True):
        if grid is None:
            continue
        h, w = grid.shape
        for a, b in mine:
            row, col = round((south + 1 - a) * h), round((b - west) * w)
            out[a, b] = round(float(grid[min(row, h - 1), min(col, w - 1)]), 1)
    write_parquet(
        root / "data" / "bronze" / "dem" / "elevation.parquet",
        [
            {"lat_r": a, "lon_r": b, "elevation_m": e, "source": "copernicus-dem-glo90"}
            for (a, b), e in sorted(out.items())
        ],
    )
    return out


def cell(lat: float, lon: float) -> tuple[float, float]:
    return round(lat, 3), round(lon, 3)


def species_facts(cfg: dict, root: Path) -> tuple[list[dict], dict[str, dict]]:
    """Name, taxonomy, Red List code and GBIF records of the region (by month, by district) for every known class."""
    api, agent, base = cfg["gbif"], cfg["user_agent"], root / "data" / "bronze"
    s, n, w, e = cfg["region"]
    p_cfg, a_cfg = read(root, "photo"), read(root, "audio")
    trained = {*p_cfg["known"], *p_cfg["inat"]["known"], *a_cfg["known"]}
    keys = {
        k: v[0]
        for part in (p_cfg["inat"]["also_on_traps"], p_cfg["inat"]["known"], a_cfg["known"])
        for k, v in part.items()
    }
    missing = sorted(trained - set(cfg["species"]))
    if missing:
        raise ValueError(f"no name in dashboard.yaml for {missing}")
    box = {"decimalLatitude": f"{s},{n}", "decimalLongitude": f"{w},{e}"}

    def one(key: str):
        common, sci = cfg["species"][key]
        folder = base / "gbif_species" / key
        k = keys.get(key)
        if not k:
            t = cached(
                folder / "match.json", api["species"] + "/match", agent, name=sci, kingdom="Animalia", strict="true"
            )
            k = t.get("acceptedUsageKey") or t.get("usageKey")
            if not k or t.get("matchType") != "EXACT":
                raise ValueError(f"{key}: GBIF does not know {sci!r} exactly")
        t = cached(folder / "taxon.json", f"{api['species']}/{k}", agent)
        facets = {"facet": ["month", "gadmGid"], "month.facetLimit": 12, "gadmGid.facetLimit": 5000}
        search = api["occurrence"] + "/search"
        seen = cached(folder / "region.json", search, agent, taxonKey=k, **box, **facets, limit=0)
        exact = cached(
            folder / "points.json", search, agent, taxonKey=k, **box,
            coordinateUncertaintyInMeters=f"0,{cfg['blurred_above_m']}", limit=200,
        )  # fmt: skip
        red = cached(base / "iucn" / f"{k}.json", f"{api['species']}/{k}/iucnRedListCategory", agent)
        count = {f["field"]: {c["name"]: c["count"] for c in f["counts"]} for f in seen.get("facets", [])}
        months = [count.get("MONTH", {}).get(str(i), 0) for i in range(1, 13)]
        fact = {
            "accepted_key": key,
            "display_name": common,
            "scientific": sci,
            "gbif_key": int(k),
            "class": t.get("class"),
            "family": t.get("family"),
            "genus": t.get("genus"),
            # GBIF also answers "NE" when it fails to match an assessed species (gaur, Malayan tapir): that is no fact
            "iucn_code": red.get("code") if t.get("rank") == "SPECIES" and red.get("code") != "NE" else None,
            "gbif_records_box": seen.get("count", 0),
            "month_records": months if sum(months) else None,
            "in_training": True,
        }
        found = exact.get("results", [])[:: max(1, len(exact.get("results", [])) // cfg["elevation"]["per_species"])]
        points = {cell(r["decimalLatitude"], r["decimalLongitude"]) for r in found}
        return fact, {"district": count.get("GADM_GID", {}), "points": points}

    with ThreadPoolExecutor(cfg["workers"]) as ex:
        got = list(ex.map(one, sorted(trained)))
    return [f for f, _ in got], {f["accepted_key"]: x for f, x in got}


def build(cfg: dict, root: Path) -> dict:
    data, api = root / "data", cfg["gbif"]["occurrence"]
    m = held_out(cfg, root)
    with ThreadPoolExecutor(cfg["workers"]) as ex:
        d = list(
            ex.map(lambda k: cached(data / "bronze/gbif_items" / f"{k}.json", f"{api}/{k}", cfg["user_agent"]), m.id)
        )
    facts, region = species_facts(cfg, root)
    m["at"] = [x.get("eventDate") for x in d]
    m["blur"] = [x.get("coordinateUncertaintyInMeters") for x in d]
    m["taxa"] = [{x.get("speciesKey"), x.get("genusKey")} for x in d]
    m["name"] = [x.get("species") or x.get("scientificName") for x in d]
    m["gbif"] = [x.get("speciesKey") for x in d]
    m["where"] = [district(x) for x in d]
    left_out = {
        "no_time_of_day": int((~m["at"].fillna("").str.contains("T")).sum()),
        "no_district": int(m["where"].isna().sum()),
    }
    m = m[m["at"].fillna("").str.contains("T") & m["where"].notna()].reset_index(drop=True)

    points = {cell(a, b) for a, b in zip(m.lat, m.lon, strict=True)}
    height = elevations(cfg, root, points | {p for x in region.values() for p in x["points"]})
    for f in facts:
        e = sorted(height[p] for p in region[f["accepted_key"]]["points"] if p in height)
        cut = int(0.05 * (len(e) - 1)) if len(e) >= 20 else 0
        f |= {"elev_min_m": e[cut] if e else None, "elev_max_m": e[-1 - cut] if e else None, "elev_n": len(e)}

    m["site"] = [site_id(x[1]) for x in m["where"]]
    m["height"] = [height.get(cell(a, b)) for a, b in zip(m.lat, m.lon, strict=True)]
    m["exact"] = m.blur.notna() & (m.blur <= cfg["blurred_above_m"])
    sites, nearby = [], []
    for sid, g in m.groupby("site"):
        gid, name, state = g["where"].iloc[0]
        best = g[g.exact] if g.exact.any() else g
        sites.append(
            {
                "id": sid,
                "name": name,
                "state": state,
                "lat": round(median(best.lat), 5),
                "lon": round(median(best.lon), 5),
                "elevation_m": round(median(best.height.dropna()), 1),
            }
        )
        for f in facts:  # GBIF records of the district, without the ones shown here
            mine = sum(f["gbif_key"] in t for t in g.taxa)
            nearby.append(
                {
                    "species_key": f["accepted_key"],
                    "site_id": sid,
                    "records": max(0, region[f["accepted_key"]]["district"].get(gid, 0) - mine),
                }
            )
    for source, g in m.groupby("source"):
        write_parquet(
            data / "manifests" / f"{source}.parquet",
            [
                {
                    "source": source,
                    "item_id": r.id,
                    "status": "ok",
                    "local_path": r.file,
                    "content_type": r.type,
                    "sha256": r.sha256,
                    "licence": r.licence,
                    "attribution": r.credit,
                    "recorded_at": r.at,
                    "lat": float(r.lat),
                    "lon": float(r.lon),
                    "coord_uncertainty_m": float(r.blur) if pd.notna(r.blur) else None,
                    "location_id": r.site,
                    "species_raw": r.name,
                    "species_key": r.species
                    if r.group == "known"
                    else f"gbif_{int(r.gbif)}"
                    if pd.notna(r.gbif)
                    else None,
                    "scientific_name": r.name,
                    "gbif_key": int(r.gbif) if pd.notna(r.gbif) else None,
                    "role": r.group if r.group in ("known", "test_unknown") else "aux",
                    "split": "test",
                    "group_id": r.person,
                }
                for r in g.rename(columns={"name": "sci"}).assign(name=g["name"]).itertuples(index=False)
            ],
        )
    write_parquet(data / "bronze" / "species_facts" / "species.parquet", facts)
    write_parquet(data / "bronze" / "species_facts" / "nearby.parquet", nearby)
    write_json(data / "bronze" / "species_facts" / "sites.json", sites)
    return {
        "items": m.groupby(["source", "group"]).size().rename(lambda k: k).reset_index(name="n").to_dict("records"),
        "left_out": left_out,
        "sites": len(sites),
        "position_blurred": int((~m.exact).sum()),
        "species_with_facts": len(facts),
    }
