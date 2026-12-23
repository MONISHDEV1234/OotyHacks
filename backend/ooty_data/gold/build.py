"""Gold builder (backend/backendDocs/02 § 4): ML export + silver → data/gold/app/* + data/media/**."""

from __future__ import annotations

import hashlib
import json
import logging
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

from ooty_data.gold.assemble import Bundle, assemble
from ooty_data.gold.explain import load_explanations
from ooty_data.gold.media import SPEC_META, MediaWriter, load_audio
from ooty_data.gold.pulse import soundscape_indices
from ooty_data.gold.validate import validate_export
from ooty_data.io import read_json, read_parquet, write_json, write_parquet

log = logging.getLogger("ooty.gold")


def _git_commit(root: Path) -> str | None:
    try:
        return subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.strip()
    except Exception:  # noqa: BLE001
        return None


def build_gold(
    data: Path, media_dir: Path | None = None, split_hash: str | None = None, workers: int = 4, render: bool = True
) -> dict:
    t0 = time.perf_counter()
    silver, ml, app = data / "silver", data / "gold" / "ml", data / "gold" / "app"
    media_dir = media_dir or data / "media"
    reg = validate_export(ml, split_hash)
    base = data.parent

    sites = read_parquet(silver / "sites.parquet")
    media = {m["media_id"]: m for m in read_parquet(silver / "media.parquet") if not m.get("quarantined")}
    quality = {q["media_id"]: q for q in read_parquet(silver / "quality.parquet")}
    registry = read_parquet(silver / "registry.parquet")
    species = [
        {
            "key": r["accepted_key"],
            "common": r["display_name"],
            "scientific": r["scientific"],
            "gbif_key": r.get("gbif_key"),
            "iucn": r.get("iucn_code"),
            "family": r.get("family"),
            "genus": r.get("genus"),
            "elev_range": [r["elev_min_m"], r["elev_max_m"]] if r.get("elev_min_m") is not None else None,
            "months": r.get("month_records"),
        }
        for r in registry
    ]
    nearby = (
        {(r["species_key"], r["site_id"]): r["records"] for r in read_parquet(silver / "nearby.parquet")}
        if (silver / "nearby.parquet").exists()
        else {}
    )

    results = []
    for r in read_parquet(ml / "results.parquet"):
        results.append(
            {
                **r,
                "audio_opinion": r.pop("audio_opinion_json"),
                "image_opinion": r.pop("image_opinion_json"),
                "tabular_opinion": r.pop("tabular_opinion_json"),
                "fused_top": r.pop("fused_top_json"),
                "weights": r.pop("weights_json"),
            }
        )
    placed = {s["id"] for s in sites}
    unplaceable = [
        r["obs_id"]
        for r in results
        if media.get(r["media_ids"][0], {}).get("site_id") not in placed and r["media_ids"][0] in media
    ]
    if unplaceable:  # no site with coordinates + elevation: cannot be shown on the map or checked for ecology
        log.warning("results without a placed site dropped", extra={"n": len(unplaceable)})
        drop = set(unplaceable)
        results = [r for r in results if r["obs_id"] not in drop]
    # embedding near-duplicates (02 § 4): an observation whose every media item duplicates another is dropped
    from ooty_data.gold.refine import apply_box_coverage, embedding_duplicates

    emb_dups, emb_cross = embedding_duplicates(ml, media, {mid for r in results for mid in r["media_ids"]} & set(media))
    copies = {r["obs_id"] for r in results if all(mid in emb_dups for mid in r["media_ids"])}
    results = [r for r in results if r["obs_id"] not in copies]
    write_json(
        data / "review" / "embedding_duplicates.json", [{"media_id": k, **v} for k, v in sorted(emb_dups.items())]
    )
    if emb_cross:
        write_json(data / "review" / "cross_split_duplicates_embedding.json", emb_cross)
        log.error("cross-split embedding duplicates: tell A (split owner)", extra={"n": len(emb_cross)})
    used = {mid for r in results for mid in r["media_ids"]}
    missing = used - set(media)
    if missing:
        raise ValueError(f"{len(missing)} media ids in results are not in silver (e.g. {sorted(missing)[:3]})")

    # ---- media rendering
    writer = MediaWriter(media_dir, dry=not render)

    def path_of(m):
        p = Path(m["path"])
        return p if p.is_absolute() else base / p

    def render_one(mid):
        m = {**media[mid], **quality.get(mid, {})}
        key = f"{m['sha256']}"
        if m["modality"] == "audio":
            y = load_audio(path_of(m)) if render else np.zeros(int((m["duration_s"] or 5) * 32000), np.float32)
            m["spectrogram_url"] = writer.spectrogram(mid, y, key)
            writer.mini_spectrogram(mid, y, key)
            m["clip_url"] = writer.clip(mid, y, key)
            m["spec_meta"] = SPEC_META
            m["sample_rate"] = 32000
        else:
            if render:
                img = Image.open(path_of(m))
                m["url"], m["thumb_url"] = writer.image(mid, img, key)
            else:
                m["url"], m["thumb_url"] = (
                    writer._out("img", mid, key, "jpg")[1],
                    writer._out("thumb", mid, key, "webp")[1],
                )
            m.setdefault("occlusion", 0.0)
        return m

    boxes = read_parquet(ml / "boxes.parquet") if (ml / "boxes.parquet").exists() else []
    person = {b["media_id"] for b in boxes if b["label"] == "person"}  # never rendered (RULES § 5.5)
    coverage_updated = apply_box_coverage(quality, media, boxes) if (ml / "boxes.parquet").exists() else 0
    to_render = sorted(used - person)
    with ThreadPoolExecutor(workers) as ex:
        rendered = list(ex.map(render_one, to_render))
    results = [r for r in results if not (set(r["media_ids"]) & person)]

    iso = {}
    masks = ml / "masks"
    if masks.exists():
        by_media = {m["media_id"]: m for m in rendered}
        for r in results:
            f = masks / f"{r['obs_id']}.npz"
            amid = next((x for x in r["media_ids"] if media[x]["modality"] == "audio"), None)
            if f.exists() and amid:
                y = load_audio(path_of(media[amid])) if render else None
                iso[r["obs_id"]] = (
                    writer.isolated(r["obs_id"], y, np.load(f)["mask"], by_media[amid]["sha256"])
                    if render
                    else writer._out("iso", r["obs_id"], by_media[amid]["sha256"] + "|iso", "ogg")[1]
                )

    soundscapes = []
    if (silver / "soundscapes.parquet").exists():
        for s in read_parquet(silver / "soundscapes.parquet"):
            p = Path(s["path"])
            p = p if p.is_absolute() else base / p
            y = load_audio(p) if render else np.zeros(int(s["duration_s"] * 32000), np.float32)
            key = hashlib.sha256(str(p).encode()).hexdigest()
            soundscapes.append(
                {
                    **s,
                    "tiles": writer.tiles(s["soundscape_media_id"], y, key),
                    "clip_url": writer.clip(s["soundscape_media_id"], y, key),
                    "spec_meta": SPEC_META,
                    "indices": soundscape_indices(y),
                }
            )

    report = read_json(silver / "silver_report.json") if (silver / "silver_report.json").exists() else {}
    if report.get("validate"):  # a real silver run: numbers from what the pipeline did
        from ooty_data.gold.data_health import build_data_health

        dh = build_data_health(data)
    elif (silver / "data_health_inputs.json").exists():  # stub export (mock numbers, fixtures only)
        dh = read_json(silver / "data_health_inputs.json")
    else:
        dh = {"sources": [], "name_flags": []}
    bundle = Bundle(
        species=species,
        sites=sites,
        media=rendered,
        results=results,
        boxes=boxes,
        regions=read_parquet(ml / "regions.parquet") if (ml / "regions.parquet").exists() else [],
        clusters=read_parquet(ml / "clusters.parquet") if (ml / "clusters.parquet").exists() else [],
        map_points=[p for p in read_parquet(ml / "map.parquet") if p["obs_id"] not in copies]
        if (ml / "map.parquet").exists()
        else [],
        anchors=read_json(ml / "anchors.json") if (ml / "anchors.json").exists() else [],
        soundscapes=soundscapes,
        soundscape_detections=read_parquet(ml / "soundscape_detections.parquet")
        if (ml / "soundscape_detections.parquet").exists()
        else [],
        references=read_parquet(ml / "references.parquet") if (ml / "references.parquet").exists() else [],
        metrics=read_json(ml / "metrics.json") if (ml / "metrics.json").exists() else None,
        data_health=dh,
        nearby_records=nearby,
        iso_urls=iso,
        explanations=load_explanations(ml / "explanations"),
    )
    out = assemble(bundle)
    counts = write_app(app, out, species, nearby)
    manifest = {
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": _git_commit(base),
        "ml_export_id": reg.get("export_id"),
        "ml_registry_hash": hashlib.sha256(json.dumps(reg, sort_keys=True).encode()).hexdigest()[:16],
        "split_hash": reg.get("split_hash"),
        "row_counts": counts,
        "dropped_unplaceable": len(unplaceable),
        "embedding_duplicates": len(emb_dups),
        "q_image_with_coverage": coverage_updated,
        "data_health": "pipeline" if report.get("validate") else "stub mock",
        "seconds": round(time.perf_counter() - t0, 1),
    }
    write_json(app / "manifest.json", manifest)  # written last: the API reloads when it changes
    return manifest


def write_app(app: Path, out: dict, species_raw: list[dict], nearby: dict) -> dict:
    obs_rows = []
    for oid, o in out["observations"].items():
        s = out["summaries"][oid]
        f = o["fusion"]
        obs_rows.append(
            {
                "id": oid,
                "site_id": o["site_id"],
                "recorded_at": o["recorded_at"],
                "bucket": f["bucket"],
                "p": s.get("p"),
                "priority_score": s.get("priority"),
                "conflict": f["conflict"],
                "cluster_id": o.get("cluster_id"),
                "audio_present": "audio" in o,
                "image_present": "image" in o,
                "tabular_present": "tabular" in o,
                "species_text": " ".join(
                    f"{t['species']['key']} {t['species']['common']} {t['species']['scientific']}" for t in f["top"]
                ).lower(),
                "summary_json": s,
                "obs_json": o,
            }
        )
    write_parquet(app / "observations.parquet", obs_rows, sort_by="recorded_at")
    write_parquet(
        app / "clusters.parquet",
        [
            {"id": c["id"], "priority_score": c["priority"]["score"], "cluster_json": c}
            for c in out["clusters"].values()
        ],
    )
    write_parquet(app / "inbox.parquet", [{"id": i["id"], "rank": i["rank"], "item_json": i} for i in out["inbox"]])
    write_json(app / "licences.json", out["licences"])
    write_json(app / "pulse.json", out["pulse"])
    write_json(app / "candidates.json", out["candidates"])
    write_parquet(app / "soundscapes.parquet", [{"id": k, "soundscape_json": v} for k, v in out["soundscapes"].items()])
    write_parquet(app / "sites.parquet", out["sites"])
    write_parquet(app / "species.parquet", [{"key": s["key"], "species_json": s} for s in out["species"]])
    write_parquet(app / "species_raw.parquet", [{"key": s["key"], "raw_json": s} for s in species_raw])
    write_parquet(
        app / "nearby.parquet", [{"species_key": k, "site_id": s, "records": n} for (k, s), n in nearby.items()]
    )
    write_json(app / "map.json", out["map"])
    write_json(app / "trends.json", out["trends"])
    write_json(app / "metrics.json", out["metrics"])
    write_json(app / "data_health.json", out["data_health"])
    return {
        "observations": len(obs_rows),
        "clusters": len(out["clusters"]),
        "inbox": len(out["inbox"]),
        "soundscapes": len(out["soundscapes"]),
        "map_points": len(out["map"]["id"]),
    }
