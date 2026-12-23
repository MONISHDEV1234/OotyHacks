"""Silver step `context`: the reference tables the gold build joins (backend/backendDocs/02 § 1, § 4).

  registry.parquet    species: names, taxonomy, GBIF records in the box, DEM elevation range (records with
                      coordinate uncertainty ≤ 1 km), 12 monthly record counts, IUCN code, endemic flag,
                      in_training
  sites.parquet       id, name, lat, lon, elevation_m (DEM); media without a site but with coordinates get a
                      grid site (0.01°, ≈ 1 km); media with neither are counted as unplaceable
  nearby.parquet      (species_key, site_id, records): GBIF records of the species within 5 km of the site
  soundscapes.parquet long recordings shown in the soundscape view (role soundscape_demo, or organiser audio
                      ≥ 120 s), only with a site and a start time

Inputs (A's bronze, docs/dataExtraction/sources D3, D6, D7): data/bronze/gbif/<key>/<key>.csv (tab-separated, all
text), data/bronze/iucn/categories.parquet (or iucn/*.json), data/bronze/dem/elevation.parquet, the
`endemics` list in backend/config/splits.yaml, and data/bronze/species_facts/ (species, nearby, sites) as prepared by
`python -m ooty_models archive`. Every input is optional: what is missing is reported, never invented.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
import yaml

from ooty_data.io import read_parquet

NEARBY_KM = 5.0
ELEV_UNCERTAINTY_M = 1000
GRID_DEG = 0.01
DEM_MATCH_KM = 1.0
SOUNDSCAPE_MIN_S = 120.0
REGISTRY_CLASSES = ("Mammalia", "Amphibia", "Reptilia", "Insecta", "Aves")
REGISTRY_MIN_RECORDS = 5
ELEV_PERCENTILES_MIN_N = 20


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


# ------------------------------------------------------------------ inputs
def gbif_csv(data: Path) -> Path | None:
    files = sorted((data / "bronze" / "gbif").glob("*/*.csv"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def open_gbif(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    """Typed view `gbif` over the raw CSV (read as text: the file is messy on purpose, D3)."""
    p = str(path).replace("'", "''")
    con.execute(
        f"""CREATE OR REPLACE VIEW gbif_raw AS SELECT * FROM read_csv('{p}', delim='\t', quote='', header=true,
            all_varchar=true, ignore_errors=true)"""
    )
    con.execute(
        """CREATE OR REPLACE VIEW gbif AS SELECT
             TRY_CAST(speciesKey AS BIGINT) AS species_key,
             NULLIF(species, '') AS species, NULLIF(kingdom, '') AS kingdom, NULLIF(class, '') AS class,
             NULLIF(family, '') AS family, NULLIF(genus, '') AS genus,
             TRY_CAST(decimalLatitude AS DOUBLE) AS lat, TRY_CAST(decimalLongitude AS DOUBLE) AS lon,
             TRY_CAST(coordinateUncertaintyInMeters AS DOUBLE) AS unc,
             TRY_CAST(month AS INTEGER) AS month, NULLIF(eventDate, '') AS event_date,
             NULLIF(recordedBy, '') AS recorded_by
           FROM gbif_raw"""
    )


def load_dem(data: Path) -> dict[tuple[float, float], float]:
    p = data / "bronze" / "dem" / "elevation.parquet"
    if not p.exists():
        return {}
    con = duckdb.connect()
    rows = con.execute(
        f"SELECT lat_r, lon_r, elevation_m FROM read_parquet('{p}') WHERE elevation_m IS NOT NULL"
    ).fetchall()
    con.close()
    return {(round(float(a), 3), round(float(b), 3)): float(e) for a, b, e in rows}


def dem_lookup(dem: dict, lat: float, lon: float) -> float | None:
    """Exact 0.001° cell, else the nearest DEM point within 1 km (a 0.01° neighbourhood)."""
    k = (round(lat, 3), round(lon, 3))
    if k in dem:
        return dem[k]
    best, best_d = None, DEM_MATCH_KM
    for di in range(-10, 11):
        for dj in range(-10, 11):
            kk = (round(k[0] + di / 1000, 3), round(k[1] + dj / 1000, 3))
            if kk in dem:
                d = haversine_km(lat, lon, *kk)
                if d <= best_d:
                    best, best_d = dem[kk], d
    return best


def load_iucn(data: Path) -> dict[int, str]:
    base = data / "bronze" / "iucn"
    out: dict[int, str] = {}
    pq = base / "categories.parquet"
    if pq.exists():
        con = duckdb.connect()
        for k, code in con.execute(f"SELECT gbif_key, code FROM read_parquet('{pq}')").fetchall():
            if k is not None and code:
                out[int(k)] = str(code)
        con.close()
    elif base.exists():
        for f in base.glob("*.json"):
            try:
                j = json.loads(f.read_text())
            except ValueError:
                continue
            k = j.get("usageKey") or (int(f.stem) if f.stem.isdigit() else None)
            if k and j.get("code"):
                out[int(k)] = j["code"]
    return out


def load_endemics(root: Path) -> set[str]:
    for p in (
        root / "backend" / "config" / "splits.yaml",
        root / "docs" / "dataExtraction" / "config-examples" / "splits.example.yaml",
    ):
        if p.exists():
            cfg = yaml.safe_load(p.read_text()) or {}
            lst = cfg.get("endemics") or (cfg.get("splits") or {}).get("endemics") or _find_key(cfg, "endemics")
            return {_norm(x) for x in lst or []}
    return set()


def _find_key(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = _find_key(v, key)
            if r:
                return r
    return None


def load_facts(data: Path) -> tuple[list[dict], list[dict], dict[str, dict]]:
    """Prepared species facts, record counts per site and sites (name, position, elevation), if there are any."""
    base = data / "bronze" / "species_facts"
    if not (base / "species.parquet").exists():
        return [], [], {}
    sites = {s["id"]: s for s in json.loads((base / "sites.json").read_text())}
    return read_parquet(base / "species.parquet"), read_parquet(base / "nearby.parquet"), sites


def apply_facts(registry: list[dict], facts: list[dict]) -> list[dict]:
    """Prepared facts win over what was guessed from labels; a species without media gets its row too."""
    rows = {r["accepted_key"]: r for r in registry}
    empty = dict.fromkeys(next(iter(rows.values()), {}))
    for f in facts:
        k = f["accepted_key"]
        rows[k] = {**empty, "endemic_wg": False, "source": "facts", **rows.get(k, {}), **f}
    return list(rows.values())


# ------------------------------------------------------------------ sites
def build_sites(
    media: list[dict], dem: dict, names: dict[str, str] | None = None, given: dict[str, dict] | None = None
) -> tuple[list[dict], dict]:
    """Fills media["site_id"] in place for grid sites. Returns (sites, report). `given` sites are taken as they are."""
    coords: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for m in media:
        if m.get("dup_of") or m.get("quarantined"):
            continue
        if not m.get("site_id") and m.get("lat") is not None and m.get("lon") is not None:
            cell_lat, cell_lon = math.floor(m["lat"] / GRID_DEG) * GRID_DEG, math.floor(m["lon"] / GRID_DEG) * GRID_DEG
            m["site_id"] = f"grid_{cell_lat:.2f}_{cell_lon:.2f}"
            m["site_source"] = "grid"
        if m.get("site_id") and m.get("lat") is not None and m.get("lon") is not None:
            coords[m["site_id"]].append((m["lat"], m["lon"]))
    all_sites = {m["site_id"] for m in media if m.get("site_id") and not m.get("dup_of") and not m.get("quarantined")}
    sites, no_coords, no_dem = [], [], []
    for sid in sorted(all_sites):
        if g := (given or {}).get(sid):
            sites.append({k: g[k] for k in ("id", "name", "lat", "lon", "elevation_m")})
            continue
        pts = coords.get(sid)
        if not pts:
            no_coords.append(sid)
            continue
        lat = sorted(p[0] for p in pts)[len(pts) // 2]
        lon = sorted(p[1] for p in pts)[len(pts) // 2]
        elev = dem_lookup(dem, lat, lon)
        if elev is None:
            no_dem.append({"site_id": sid, "lat": round(lat, 4), "lon": round(lon, 4)})
            continue
        sites.append(
            {
                "id": sid,
                "name": (names or {}).get(sid, sid),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "elevation_m": round(elev, 1),
            }
        )
    placed = {s["id"] for s in sites}
    unplaceable = sum(
        1 for m in media if not m.get("dup_of") and not m.get("quarantined") and m.get("site_id") not in placed
    )
    return sites, {
        "sites": len(sites),
        "sites_without_coordinates": no_coords,
        "sites_without_elevation": no_dem,
        "unplaceable_media": unplaceable,
    }


# ------------------------------------------------------------------ registry
def build_registry(
    media: list[dict],
    con: duckdb.DuckDBPyConnection | None,
    dem: dict,
    iucn: dict[int, str],
    endemics: set[str],
    reference: list[dict] | None = None,
    existing: list[dict] | None = None,
    min_records: int = REGISTRY_MIN_RECORDS,
) -> tuple[list[dict], dict]:
    common = {_norm(r.get("scientific")): r.get("common") for r in reference or [] if r.get("common")}
    prev = {r["accepted_key"]: r for r in existing or []}
    sp: dict[str, dict] = {}
    for m in media:
        k = m.get("species_key")
        if not k or m.get("quarantined"):
            continue
        e = sp.setdefault(
            k, {"accepted_key": k, "scientific": None, "gbif_key": None, "roles": Counter(), "labels": Counter()}
        )
        e["scientific"] = e["scientific"] or m.get("scientific_name")
        e["gbif_key"] = e["gbif_key"] or m.get("gbif_key")
        e["roles"][(m.get("role"), m.get("split"))] += 1
        if m.get("label_raw"):
            e["labels"][m["label_raw"]] += 1

    stats: dict[int, dict] = {}
    gbif_only: list[dict] = []
    if con is not None:
        rows = con.execute(
            """SELECT species_key, COUNT(*) AS n, mode(class), mode(family), mode(genus), mode(species), mode(kingdom),
                      list(month) FILTER (WHERE month BETWEEN 1 AND 12)
               FROM gbif WHERE species_key IS NOT NULL GROUP BY species_key"""
        ).fetchall()
        for k, n, cls, fam, gen, spn, kingdom, months in rows:
            mc = [0] * 12
            for mo in months or []:
                mc[mo - 1] += 1
            stats[int(k)] = {
                "n": int(n),
                "class": cls,
                "family": fam,
                "genus": gen,
                "species": spn,
                "kingdom": kingdom,
                "months": mc,
            }
        elev_pts = defaultdict(list)
        for k, lat, lon in con.execute(
            f"""SELECT species_key, lat, lon FROM gbif WHERE species_key IS NOT NULL AND lat IS NOT NULL
                AND lon IS NOT NULL AND unc IS NOT NULL AND unc <= {ELEV_UNCERTAINTY_M}"""
        ).fetchall():
            e = dem.get((round(lat, 3), round(lon, 3)))
            if e is not None:
                elev_pts[int(k)].append(e)
        for k, pts in elev_pts.items():
            pts.sort()
            if len(pts) >= ELEV_PERCENTILES_MIN_N:
                lo, hi = pts[int(0.05 * (len(pts) - 1))], pts[int(0.95 * (len(pts) - 1))]
            else:
                lo, hi = pts[0], pts[-1]
            stats.setdefault(k, {})["elev"] = (round(lo, 1), round(hi, 1), len(pts))
        known_keys = {e["gbif_key"] for e in sp.values() if e["gbif_key"]}
        for k, s in stats.items():
            if (
                k not in known_keys
                and s.get("kingdom") == "Animalia"
                and s.get("class") in REGISTRY_CLASSES
                and s.get("n", 0) >= min_records
                and s.get("species")
            ):
                gbif_only.append(
                    {
                        "accepted_key": f"gbif_{k}",
                        "scientific": s["species"],
                        "gbif_key": k,
                        "roles": Counter(),
                        "labels": Counter(),
                    }
                )

    out = []
    for e in [*sp.values(), *gbif_only]:
        k = e["gbif_key"]
        s = stats.get(int(k), {}) if k else {}
        old = prev.get(e["accepted_key"], {})
        sci = e["scientific"] or s.get("species") or old.get("scientific") or e["accepted_key"]
        display = (
            common.get(_norm(sci))
            or old.get("display_name")
            or (
                e["labels"].most_common(1)[0][0]
                if e["labels"] and _norm(e["labels"].most_common(1)[0][0]) != _norm(sci)
                else sci
            )
        )
        elev = s.get("elev")
        trained = any(role == "known" and split == "train" for (role, split) in e["roles"])
        out.append(
            {
                "accepted_key": e["accepted_key"],
                "display_name": display,
                "scientific": sci,
                "class": s.get("class") or old.get("class"),
                "family": s.get("family") or old.get("family"),
                "genus": s.get("genus") or old.get("genus") or (sci.split()[0] if " " in sci else None),
                "gbif_key": int(k) if k else None,
                "gbif_records_box": s.get("n", 0) if k else None,
                "elev_min_m": elev[0] if elev else None,
                "elev_max_m": elev[1] if elev else None,
                "elev_n": elev[2] if elev else 0,
                "month_records": s.get("months") if s.get("months") else None,
                "iucn_code": iucn.get(int(k)) if k else None,
                "endemic_wg": _norm(sci) in endemics or _norm(display) in endemics,
                "in_training": trained,
                "source": "media" if e["roles"] else "gbif",
            }
        )
    return out, {"from_media": len(sp), "from_gbif_only": len(gbif_only), **count_known(out)}


def count_known(registry: list[dict]) -> dict:
    """How much is known about the species of the finished registry."""
    return {
        "species": len(registry),
        "with_gbif_key": sum(1 for r in registry if r["gbif_key"]),
        "with_elevation_range": sum(1 for r in registry if r["elev_min_m"] is not None),
        "with_iucn": sum(1 for r in registry if r["iucn_code"] not in (None, "NE")),
        "endemic": sum(1 for r in registry if r["endemic_wg"]),
        "in_training": sum(1 for r in registry if r["in_training"]),
    }


# ------------------------------------------------------------------ nearby + soundscapes
def build_nearby(registry: list[dict], sites: list[dict], con: duckdb.DuckDBPyConnection | None) -> list[dict]:
    if con is None or not sites:
        return []
    by_gbif = {r["gbif_key"]: r["accepted_key"] for r in registry if r.get("gbif_key")}
    out = []
    dlat = NEARBY_KM / 111.0
    for s in sites:
        dlon = NEARBY_KM / (111.0 * max(0.1, math.cos(math.radians(s["lat"]))))
        rows = con.execute(
            """SELECT species_key, COUNT(*) FROM gbif
               WHERE species_key IS NOT NULL AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?
                 AND 2 * 6371 * asin(sqrt(pow(sin(radians(lat - ?) / 2), 2) + cos(radians(?)) * cos(radians(lat))
                     * pow(sin(radians(lon - ?) / 2), 2))) <= ?
               GROUP BY species_key""",
            [
                s["lat"] - dlat,
                s["lat"] + dlat,
                s["lon"] - dlon,
                s["lon"] + dlon,
                s["lat"],
                s["lat"],
                s["lon"],
                NEARBY_KM,
            ],
        ).fetchall()
        for k, n in rows:
            if int(k) in by_gbif:
                out.append({"species_key": by_gbif[int(k)], "site_id": s["id"], "records": int(n)})
    return out


def build_soundscapes(media: list[dict], sites: list[dict]) -> tuple[list[dict], dict]:
    placed = {s["id"] for s in sites}
    out, skipped = [], Counter()
    for m in media:
        if m["modality"] != "audio" or m.get("dup_of") or m.get("quarantined"):
            continue
        long_org = m["source"] == "organiser" and (m.get("duration_s") or 0) >= SOUNDSCAPE_MIN_S
        if m.get("role") != "soundscape_demo" and not long_org:
            continue
        if not m.get("recorded_at"):
            skipped["no_time"] += 1
            continue
        if m.get("site_id") not in placed:
            skipped["no_site"] += 1
            continue
        out.append(
            {
                "soundscape_media_id": m["media_id"],
                "site_id": m["site_id"],
                "start": m["recorded_at"],
                "duration_s": m["duration_s"],
                "path": m["path"],
            }
        )
    return out, {"soundscapes": len(out), "skipped": dict(skipped)}


def gbif_health(con: duckdb.DuckDBPyConnection | None, path: Path | None) -> dict | None:
    """Row-level facts about the raw GBIF table for the Data Health card (the 4A messy-data demo)."""
    if con is None:
        return None
    n = con.execute("SELECT COUNT(*) FROM gbif_raw").fetchone()[0]
    r = con.execute(
        """SELECT
             COUNT(*) FILTER (WHERE species_key IS NULL),
             COUNT(*) FILTER (WHERE event_date IS NULL),
             COUNT(*) FILTER (WHERE unc IS NULL),
             COUNT(*) FILTER (WHERE month IS NULL),
             COUNT(*) FILTER (WHERE lat IS NULL OR lon IS NULL OR lat NOT BETWEEN -90 AND 90
                              OR lon NOT BETWEEN -180 AND 180)
           FROM gbif"""
    ).fetchone()
    distinct = con.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT species_key, lat, lon, event_date, recorded_by FROM gbif)"
    ).fetchone()[0]
    return {
        "file": str(path),
        "rows": int(n),
        "missing_species_key": r[0],
        "missing_event_date": r[1],
        "missing_uncertainty": r[2],
        "missing_month": r[3],
        "bad_coordinates": r[4],
        "exact_duplicates": int(n - distinct),
    }
