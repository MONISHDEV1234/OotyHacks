"""`python -m ooty_ml bench`: how fast predict runs on this machine, per device, and whether
CPU and GPU give the same answers. Uses a fixed random sample of VALIDATION files (never test)."""

from __future__ import annotations

import json
import random
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

import pandas as pd

from ooty_ml.config import MLConfig
from ooty_ml.predict import predict_path


def _peak_rss_gb() -> float | None:
    """Peak resident memory in GB, or None if the platform cannot report it.

    `resource` is POSIX-only, so Windows goes through psutil instead.
    """
    try:
        import resource

        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2)
    except ImportError:
        pass
    try:
        import psutil

        return round(psutil.Process().memory_info().peak_wset / 1e9, 2)
    except Exception:
        return None


def _sample(cfg: MLConfig, n_images: int, n_audio: int) -> list[Path]:
    root = cfg.data_cfg.bronze_dir.parent
    img = pd.read_parquet(cfg.gold_labels_dir / "image_labels_clean.parquet")
    aud = pd.read_parquet(cfg.gold_labels_dir / "audio_labels_clean.parquet")
    iv = sorted(img[img.split == "val"].local_path.dropna().unique())
    av = sorted(aud[aud.split == "val"].local_path.dropna().unique())
    rng = random.Random(cfg.seed)
    return [root / p for p in rng.sample(iv, min(n_images, len(iv))) + rng.sample(av, min(n_audio, len(av)))]


def run_bench(cfg: MLConfig, *, n_images: int = 60, n_audio: int = 20, devices=("cuda", "cpu"),
              out_dir: str | Path = "reports/runtime") -> dict[str, Any]:
    import torch

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = _sample(cfg, n_images, n_audio)
    res: dict[str, Any] = {"n_images": sum(f.suffix.lower() in (".jpg", ".jpeg", ".png") for f in files),
                           "n_audio": sum(f.suffix.lower() not in (".jpg", ".jpeg", ".png") for f in files),
                           "devices": {}}
    preds = {}
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in"
        src.mkdir()
        for i, f in enumerate(files):
            shutil.copyfile(f, src / f"b{i:05d}{f.suffix.lower()}")
        for dev in devices:
            if dev == "cuda" and not torch.cuda.is_available():
                res["devices"][dev] = {"skipped": "no CUDA"}
                continue
            if torch.cuda.is_available():
                torch.cuda.reset_peak_memory_stats()
            t0 = time.perf_counter()
            df = predict_path(cfg, src, Path(td) / f"{dev}.parquet", device=dev, cache=False)
            dt = time.perf_counter() - t0
            preds[dev] = df.set_index("observation_id")
            img = df[df.modality == "image"]
            aud = df[df.modality == "audio"]
            res["devices"][dev] = {
                "seconds_total_incl_model_load": round(dt, 1),
                "files_per_second": round(len(df) / dt, 2),
                "n_image_preds": int(len(img)), "n_audio_preds": int(len(aud)),
                "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 3) if dev == "cuda" else 0.0,
                "peak_rss_gb": _peak_rss_gb(),
            }
    if len(preds) == 2:
        a, b = (preds[d] for d in devices)
        j = a.join(b, lsuffix="_a", rsuffix="_b", how="inner")
        res["agreement"] = {
            "bucket": round(float((j.bucket_a == j.bucket_b).mean()), 4),
            "closest_known": round(float((j.closest_known_a == j.closest_known_b).mean()), 4),
            "max_abs_prob_diff": round(float((j.calibrated_prob_a - j.calibrated_prob_b).abs().max()), 4),
            "n": int(len(j)),
        }
    (out / "bench.json").write_text(json.dumps(res, indent=2) + "\n")
    return res
