"""`python -m ooty_data silver`: bronze manifests → silver tables (backend/backendDocs/02 § 2).

Writes data/silver/{media,quarantine,name_xwalk,quality,events}.parquet, data/review/names_flagged.csv and
data/silver/silver_report.json (counts for Data Health). Re-runnable and deterministic."""

from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from ooty_data.io import read_json, read_parquet, write_json, write_parquet
from ooty_data.silver.dedup import dedup
from ooty_data.silver.events import build_events
from ooty_data.silver.names import GbifCache, match_names, write_review_sheet
from ooty_data.silver.quality import audio_quality, image_quality
from ooty_data.silver.validate import load_manifests, validate

log = logging.getLogger("ooty.silver")
STEPS = ("validate", "names", "dedup", "quality", "context", "events")


def _log(data: Path, step: str, **kw) -> None:
    p = data / "logs" / f"silver_{step}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        f.write(
            json.dumps({"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "step": step, **kw}) + "\n"
        )


def compute_quality(media: list[dict], base: Path, workers: int = 4) -> list[dict]:
    from PIL import Image

    from ooty_data.gold.media import load_audio

    def one(m):
        p = Path(m["path"])
        p = p if p.is_absolute() else base / p
        if m["modality"] == "audio":
            return {"media_id": m["media_id"], **audio_quality(load_audio(p))}
        with Image.open(p) as im:
            return {"media_id": m["media_id"], **image_quality(im)}

    todo = [m for m in media if not m.get("dup_of") and not m.get("quarantined")]
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(one, todo))


def run_silver(
    data: Path,
    only: tuple[str, ...] = STEPS,
    online: bool = False,
    verify_hash: bool = True,
    workers: int = 4,
    window_min: int = 10,
    burst_gap_s: int = 10,
    reference: Path | None = None,
) -> dict:
    silver = data / "silver"
    base = data.parent
    report = read_json(silver / "silver_report.json") if (silver / "silver_report.json").exists() else {}
    media_path = silver / "media.parquet"

    if "validate" in only:
        t = time.perf_counter()
        manifests = load_manifests(data / "manifests")
        media, quarantine = validate(base, manifests, verify_hash=verify_hash, workers=workers)
        write_parquet(media_path, media)
        write_parquet(
            silver / "quarantine.parquet",
            quarantine or [{"table": "media", "row_key": "", "rule": "", "value": None, "detail": "", "at": ""}][:0],
        )
        by_rule: dict[str, int] = {}
        for q in quarantine:
            by_rule[q["rule"]] = by_rule.get(q["rule"], 0) + 1
        report["validate"] = {
            "manifest_rows": len(manifests),
            "media": len(media),
            "quarantined": len(quarantine),
            "by_rule": by_rule,
            "seconds": round(time.perf_counter() - t, 1),
        }
        _log(data, "validate", **report["validate"])
    media = read_parquet(media_path) if media_path.exists() else []

    ref = read_parquet(reference) if reference and reference.suffix == ".parquet" else None
    had_registry = (silver / "registry.parquet").exists()

    def names_step():
        registry = read_parquet(silver / "registry.parquet") if (silver / "registry.parquet").exists() else []
        xwalk, flagged = match_names(media, registry, ref, GbifCache(data / "bronze" / "names" / "match", online))
        write_parquet(silver / "name_xwalk.parquet", xwalk)
        write_review_sheet(data / "review" / "names_flagged.csv", flagged)
        report["names"] = {"names": len(xwalk), "flagged": len(flagged), "by_match_type": _count(xwalk, "match_type")}
        _log(data, "names", **report["names"])

    if "names" in only and media:
        names_step()

    if "dedup" in only and media:
        for m in media:
            m["dup_of"] = None
        d = dedup(media, base, workers=workers)
        report["dedup"] = {**d["counts"], "kept": d["kept"], "cross_split": len(d["cross_split"])}
        if d["cross_split"]:
            write_json(data / "review" / "cross_split_duplicates.json", d["cross_split"])
            log.error("cross-split duplicates found: tell A (split owner)", extra={"n": len(d["cross_split"])})
        _log(data, "dedup", **report["dedup"])

    if media and ({"names", "dedup"} & set(only)):
        write_parquet(media_path, media)

    if "quality" in only and media:
        q = compute_quality(media, base, workers)
        write_parquet(silver / "quality.parquet", q)
        report["quality"] = {"rows": len(q)}
        _log(data, "quality", **report["quality"])

    if "context" in only and media:
        t = time.perf_counter()
        report["context"] = run_context(data, media, ref)
        if "names" in only and not had_registry:
            names_step()  # first run: match labels against the registry just built
            report["context"].update(run_context(data, media, ref, registry_only=True))
        write_parquet(media_path, media)  # grid site ids filled in
        report["context"]["seconds"] = round(time.perf_counter() - t, 1)
        _log(data, "context", **{k: v for k, v in report["context"].items() if not isinstance(v, list)})

    if "events" in only and media:
        ev = build_events(media, window_min, burst_gap_s)
        write_parquet(silver / "events.parquet", ev)
        report["events"] = {"events": len(ev), "undated": sum(1 for e in ev if e["window_start"] is None)}
        _log(data, "events", **report["events"])

    write_json(silver / "silver_report.json", report)
    return report


def run_context(data: Path, media: list[dict], reference: list[dict] | None, registry_only: bool = False) -> dict:
    import duckdb

    from ooty_data.silver import context as cx

    silver = data / "silver"
    dem = cx.load_dem(data)
    iucn = cx.load_iucn(data)
    endemics = cx.load_endemics(data.parent)
    gpath = cx.gbif_csv(data)
    con = duckdb.connect(config={"threads": 4, "memory_limit": "2GB"}) if gpath else None
    if con is not None:
        cx.open_gbif(con, gpath)
    try:
        existing = read_parquet(silver / "registry.parquet") if (silver / "registry.parquet").exists() else []
        registry, rrep = cx.build_registry(media, con, dem, iucn, endemics, reference, existing)
        facts, near, given = cx.load_facts(data)
        if facts:
            registry = cx.apply_facts(registry, facts)
            rrep |= cx.count_known(registry)
        write_parquet(silver / "registry.parquet", registry)
        rep = {"registry": rrep}
        if registry_only:
            return rep
        sites, srep = cx.build_sites(media, dem, given=given)
        for m in media:
            has = m.get("lat") is not None and m.get("lon") is not None
            m["elevation_m"] = cx.dem_lookup(dem, m["lat"], m["lon"]) if has else None
        write_parquet(silver / "sites.parquet", sites)
        nearby = cx.build_nearby(registry, sites, con) + near
        write_parquet(silver / "nearby.parquet", nearby)
        scapes, screp = cx.build_soundscapes(media, sites)
        write_parquet(silver / "soundscapes.parquet", scapes)
        gh = cx.gbif_health(con, gpath)
        rep.update(
            {
                "sites": srep,
                "nearby_rows": len(nearby),
                "soundscapes": screp,
                "gbif": gh,
                "inputs": {
                    "gbif": str(gpath) if gpath else None,
                    "dem_points": len(dem),
                    "iucn": len(iucn),
                    "endemics_listed": len(endemics),
                },
            }
        )
        if srep["sites_without_elevation"]:
            write_json(data / "review" / "sites_without_elevation.json", srep["sites_without_elevation"])
            log.warning(
                "sites without DEM elevation: run A's DEM step (E8) for these coordinates",
                extra={"n": len(srep["sites_without_elevation"])},
            )
        return rep
    finally:
        if con is not None:
            con.close()


def _count(rows, key) -> dict:
    out: dict[str, int] = {}
    for r in rows:
        out[r[key]] = out.get(r[key], 0) + 1
    return out
