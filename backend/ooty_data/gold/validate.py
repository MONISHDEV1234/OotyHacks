"""Validate an ML export before anything is built from it (backend/backendDocs/03 § 2.3)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from ooty_data.io import read_json, read_parquet, sha256_file

BUCKETS = {"known", "unfamiliar", "ambiguous", "noise"}
NOISE_CLASSES = {"rain", "wind", "chainsaw", "engine", "other", None}
REQUIRED_RESULT_COLS = {
    "obs_id",
    "media_ids",
    "bucket",
    "reason",
    "fused_top_json",
    "conflict",
    "uncertainty",
    "novelty",
    "weights_json",
    "audio_opinion_json",
    "image_opinion_json",
}


class ExportRejected(Exception):
    pass


def _prob(v) -> bool:
    return v is None or (isinstance(v, int | float) and 0.0 <= v <= 1.0)


JSON_COLS = ("audio_opinion", "image_opinion", "tabular_opinion", "fused_top", "weights")


def plain_row(r: dict) -> dict:
    """results.parquet names its JSON columns `<name>_json`; live analyze rows use `<name>`. Accept both."""
    out = dict(r)
    for k in JSON_COLS:
        if f"{k}_json" in out:
            out[k] = out.pop(f"{k}_json")
    return out


def check_result_row(row: dict) -> None:
    """One results row against 03 § 2.1 (used for exports and for live analyze/perturb results)."""
    r = plain_row(row)
    missing = {c.removesuffix("_json") for c in REQUIRED_RESULT_COLS} - set(r)
    if missing:
        raise ExportRejected(f"{r.get('obs_id')}: result lacks {sorted(missing)}")
    if r["bucket"] not in BUCKETS:
        raise ExportRejected(f"{r['obs_id']}: bucket {r['bucket']!r} not in {sorted(BUCKETS)}")
    if r.get("noise_class") not in NOISE_CLASSES:  # optional column (03 § 2.1)
        raise ExportRejected(f"{r['obs_id']}: noise_class {r['noise_class']!r} not in rain|wind|chainsaw|engine|other")
    for k in ("conflict", "uncertainty", "novelty"):
        if not _prob(r[k]):
            raise ExportRejected(f"{r['obs_id']}: {k}={r[k]} outside [0, 1]")
    for t in r["fused_top"] or []:
        if not _prob(t["p"]):
            raise ExportRejected(f"{r['obs_id']}: probability {t['p']} outside [0, 1]")
    if not r["media_ids"]:
        raise ExportRejected(f"{r['obs_id']}: no media_ids")
    for m in ("audio", "image", "tabular"):
        op = r.get(f"{m}_opinion")
        if op and not all(_prob(op[k]) for k in ("quality", "energy_norm", "weight", "novelty", "p_noise")):
            raise ExportRejected(f"{r['obs_id']}: {m} opinion has a value outside [0, 1]")
    for m, w in (r["weights"] or {}).items():
        if not _prob(w):
            raise ExportRejected(f"{r['obs_id']}: weight {m}={w} outside [0, 1]")


def validate_export(ml: Path, expected_split_hash: str | None) -> dict:
    reg_path = ml / "registry.json"
    if not reg_path.exists():
        raise ExportRejected("registry.json missing")
    reg = read_json(reg_path)
    for name, digest in reg.get("files", {}).items():
        f = ml / name
        if not f.exists():
            raise ExportRejected(f"file listed in registry is missing: {name}")
        if sha256_file(f) != digest:
            raise ExportRejected(f"sha256 mismatch for {name}")
    if expected_split_hash is not None and reg.get("split_hash") != expected_split_hash:
        raise ExportRejected(
            f"ML export was built on different splits ({reg.get('split_hash')} != {expected_split_hash})"
        )

    results = read_parquet(ml / "results.parquet")
    if results:
        missing = REQUIRED_RESULT_COLS - set(results[0])
        if missing:
            raise ExportRejected(f"results.parquet lacks columns: {sorted(missing)}")
    ids = set()
    for r in results:
        if r["obs_id"] in ids:
            raise ExportRejected(f"duplicate obs_id {r['obs_id']}")
        ids.add(r["obs_id"])
        check_result_row(r)

    for name, col in (
        ("clusters.parquet", "obs_ids"),
        ("map.parquet", "obs_id"),
        ("regions.parquet", "obs_id"),
        ("references.parquet", "obs_id"),
    ):
        p = ml / name
        if not p.exists():
            continue
        for row in read_parquet(p):
            vals = row[col] if isinstance(row[col], list) else [row[col]]
            for v in vals:
                if v and not str(v).startswith("bg_") and v not in ids:
                    raise ExportRejected(f"{name} references unknown obs_id {v}")

    for emb in ("audio_perch", "image_bioclip", "audio_clap"):
        npy, idx = ml / "emb" / f"{emb}.f16.npy", ml / "emb" / f"{emb}.index.parquet"
        if npy.exists() and idx.exists():
            n = np.load(npy, mmap_mode="r").shape[0]
            if n != len(read_parquet(idx)):
                raise ExportRejected(f"{emb}: {n} embedding rows but a different number of index rows")
    return reg
