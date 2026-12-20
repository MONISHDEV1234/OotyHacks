"""`python -m ooty_models_stub export`: a full fake ML export (backend/backendDocs/03 § 2) plus silver-shaped
inputs and raw synthetic files, so `python -m ooty_data gold` and GoldStore run before real models exist."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf

from ooty_data.io import sha256_file, write_json, write_parquet
from ooty_models_stub.bundle import ISO_DEMO_COUNT, band_mask
from ooty_models_stub.world import IST, SR, generate, synth_audio, synth_image

ML_FILES = (
    "results.parquet",
    "boxes.parquet",
    "regions.parquet",
    "clusters.parquet",
    "map.parquet",
    "anchors.json",
    "soundscape_detections.parquet",
    "references.parquet",
    "metrics.json",
    "emb/audio_perch.index.parquet",
    "emb/image_bioclip.index.parquet",
)


def export(root: Path, seed: int = 2026, n_obs: int = 600, n_background: int = 19_400, workers: int = 4) -> dict:
    w = generate(seed, n_obs, n_background)
    bronze = root / "bronze" / "stub"
    silver = root / "silver"
    ml = root / "gold" / "ml"

    # ---- raw files (bronze) + silver media/quality
    def write_media(m):
        if m["modality"] == "audio":
            p = bronze / "audio" / f"{m['media_id']}.wav"
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                sf.write(p, synth_audio(m["synth"]), SR, subtype="PCM_16")
        else:
            p = bronze / "images" / f"{m['media_id']}.jpg"
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                synth_image(m["synth"]).save(p, "JPEG", quality=88)
        return m["media_id"], p

    with ThreadPoolExecutor(workers) as ex:
        paths = dict(ex.map(write_media, w.media))
    sc_paths = {}
    for s in w.soundscapes:
        p = bronze / "soundscapes" / f"{s['soundscape_media_id']}.wav"
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            sf.write(p, synth_audio(s["synth"]), SR, subtype="PCM_16")
        sc_paths[s["soundscape_media_id"]] = p

    site = {s["id"]: s for s in w.sites}
    media_rows, quality_rows = [], []
    for m in w.media:
        p = paths[m["media_id"]]
        st = site[m["site_id"]]
        media_rows.append(
            {
                "media_id": m["media_id"],
                "source": "stub",
                "item_id": m["media_id"],
                "modality": m["modality"],
                "path": str(p.relative_to(root.parent) if root.parent in p.parents else p),
                "sha256": sha256_file(p),
                "bytes": p.stat().st_size,
                "duration_s": m.get("duration_s"),
                "sample_rate": m.get("sample_rate"),
                "channels": 1 if m["modality"] == "audio" else None,
                "width": m.get("width"),
                "height": m.get("height"),
                "is_greyscale": m.get("ir"),
                "recorded_at": m["recorded_at"],
                "site_id": m["site_id"],
                "device_id": None,
                "lat": st["lat"],
                "lon": st["lon"],
                "label_raw": None,
                "species_key": None,
                "label_level": "none",
                "role": "archive",
                "split": "archive",
                "group_id": m["site_id"],
                "licence": "mock (generated)",
                "attribution": "ooty_models_stub",
                "dup_of": None,
                "missing_fields": [],
                "quarantined": False,
            }
        )
        q = {"media_id": m["media_id"]}
        for k in (
            "snr_db",
            "rain_energy",
            "wind_energy",
            "q_audio",
            "blur",
            "brightness",
            "ir",
            "occlusion",
            "q_image",
        ):
            q[k] = m.get(k)
        quality_rows.append(q)
    write_parquet(silver / "media.parquet", media_rows)
    write_parquet(silver / "quality.parquet", quality_rows)
    write_parquet(silver / "sites.parquet", w.sites)
    write_parquet(
        silver / "registry.parquet",
        [
            {
                "accepted_key": s["key"],
                "display_name": s["common"],
                "scientific": s["scientific"],
                "class": s["class"],
                "family": s["family"],
                "genus": s["genus"],
                "gbif_key": s["gbif_key"],
                "iucn_code": s["iucn"],
                "elev_min_m": float(s["elev_range"][0]),
                "elev_max_m": float(s["elev_range"][1]),
                "month_records": s["months"],
                "in_training": True,
                "endemic_wg": None,
            }
            for s in w.species
        ],
    )
    write_parquet(
        silver / "soundscapes.parquet",
        [
            {
                "soundscape_media_id": s["soundscape_media_id"],
                "site_id": s["site_id"],
                "start": s["start"],
                "duration_s": s["duration_s"],
                "path": str(sc_paths[s["soundscape_media_id"]]),
            }
            for s in w.soundscapes
        ],
    )
    # mock nearby GBIF counts (real: computed from the GBIF table within 5 km)
    from ooty_models_stub.bundle import world_bundle

    nearby = world_bundle(w, root / "_unused", render=False).nearby_records
    write_parquet(
        silver / "nearby.parquet", [{"species_key": k, "site_id": s, "records": n} for (k, s), n in nearby.items()]
    )
    write_json(
        silver / "data_health_inputs.json", __import__("ooty_models_stub.bundle", fromlist=["x"]).mock_data_health()
    )

    # ---- ML export
    results = []
    for r in w.results:
        results.append(
            {
                **{
                    k: v
                    for k, v in r.items()
                    if k
                    not in (
                        "audio_opinion",
                        "image_opinion",
                        "tabular_opinion",
                        "fused_top",
                        "taxonomy_json",
                        "weights",
                    )
                },
                "audio_opinion_json": r["audio_opinion"],
                "image_opinion_json": r["image_opinion"],
                "tabular_opinion_json": r["tabular_opinion"],
                "fused_top_json": r["fused_top"],
                "taxonomy_json": r["taxonomy_json"],
                "weights_json": r["weights"],
            }
        )
    write_parquet(ml / "results.parquet", results)
    write_parquet(ml / "boxes.parquet", w.boxes)
    write_parquet(ml / "regions.parquet", [{k: v for k, v in g.items() if k != "obs_media"} for g in w.regions])
    write_parquet(
        ml / "clusters.parquet",
        [
            {**{k: v for k, v in c.items() if k != "taxonomy_json"}, "taxonomy_json": c["taxonomy_json"]}
            for c in w.clusters
        ],
    )
    write_parquet(ml / "map.parquet", w.map_points)
    write_json(ml / "anchors.json", w.anchors)
    write_parquet(ml / "soundscape_detections.parquet", w.soundscape_detections)
    write_parquet(ml / "references.parquet", w.references)
    write_json(ml / "metrics.json", w.metrics)
    # fake embeddings (float16) + index, so loaders and row-count checks can be exercised
    rng = np.random.default_rng(seed)
    aud = [m for m in w.media if m["modality"] == "audio"]
    img = [m for m in w.media if m["modality"] == "image"]
    obs_of = {mid: r["obs_id"] for r in w.results for mid in r["media_ids"]}
    (ml / "emb").mkdir(parents=True, exist_ok=True)
    np.save(ml / "emb" / "audio_perch.f16.npy", rng.standard_normal((len(aud), 1536)).astype(np.float16))
    np.save(ml / "emb" / "image_bioclip.f16.npy", rng.standard_normal((len(img), 768)).astype(np.float16))
    write_parquet(
        ml / "emb" / "audio_perch.index.parquet",
        [
            {"row": i, "media_id": m["media_id"], "t0": 0.0, "t1": 5.0, "obs_id": obs_of[m["media_id"]]}
            for i, m in enumerate(aud)
        ],
    )
    write_parquet(
        ml / "emb" / "image_bioclip.index.parquet",
        [
            {"row": i, "media_id": m["media_id"], "box_id": 0, "obs_id": obs_of[m["media_id"]]}
            for i, m in enumerate(img)
        ],
    )
    # masks for the first demo regions (backend inverts them, 05 § 3.4)
    (ml / "masks").mkdir(parents=True, exist_ok=True)
    by_media = {m["media_id"]: m for m in w.media}
    for g in w.regions[:ISO_DEMO_COUNT]:
        if g.get("obs_id"):
            y = synth_audio(by_media[g["obs_media"]]["synth"])
            np.savez_compressed(
                ml / "masks" / f"{g['obs_id']}.npz", mask=band_mask(y, g["f0"], g["f1"], g["t0"], g["t1"])
            )

    files = {name: sha256_file(ml / name) for name in ML_FILES}
    files["emb/audio_perch.f16.npy"] = sha256_file(ml / "emb" / "audio_perch.f16.npy")
    files["emb/image_bioclip.f16.npy"] = sha256_file(ml / "emb" / "image_bioclip.f16.npy")
    registry = {
        **w.registry,
        "created_at": datetime.now(IST).isoformat(timespec="seconds"),
        "git_commit": None,
        "files": files,
    }
    write_json(ml / "registry.json", registry)
    return {"observations": len(w.results), "media": len(w.media), "clusters": len(w.clusters), "out": str(root)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ooty_models_stub")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="write a fake ML export + silver inputs under --root")
    e.add_argument("--root", type=Path, default=Path("data"))
    e.add_argument("--seed", type=int, default=2026)
    e.add_argument("--n-obs", type=int, default=600)
    e.add_argument("--n-background", type=int, default=19_400)
    rh = sub.add_parser("rehearse", help="stub ML export for the REAL silver media (labels, not a model)")
    rh.add_argument("--data", type=Path, default=Path("data"))
    rh.add_argument("--include-train", action="store_true", help="also make observations of training media")
    rh.add_argument("--max-obs", type=int, default=None)
    a = ap.parse_args(argv)
    if a.cmd == "rehearse":
        from ooty_models_stub.rehearse import rehearse

        print(rehearse(a.data, a.include_train, a.max_obs))
        return 0
    print(export(a.root, a.seed, a.n_obs, a.n_background))
    return 0
