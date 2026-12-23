"""Third round: many more training photos, from training cameras only (python -m ooty_photo download-bulk).

A camera that any val, test or final photo came from is never used, and no visit of the earlier rounds is reused,
so validation and the reported numbers stay exactly as they were.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ooty_photo import data as D

ROUNDS = {"bulk": ("manifest_bulk.parquet", 3), "bulk2": ("manifest_bulk2.parquet", 4)}


def plan(cfg: dict, root: Path, name: str = "bulk") -> pd.DataFrame:
    b, rng = cfg[name], np.random.default_rng(cfg["seed"] + ROUNDS[name][1])
    x = D.catalogue(cfg, root)
    first = D.choose(x, cfg)
    used = pd.concat([first, D.extend(x, first, cfg)], ignore_index=True)
    x = x[~x.label.isin(cfg["broken_labels"]) & x.country_code.isin(cfg["asia"])]
    x = x.assign(split=x.camera.map(D.split_cameras(sorted(x.camera.unique()), cfg["split"], cfg["seed"])))
    held = set(used[used.split.isin(["val", "test", "final"])].camera)
    seen = set(used.source + used.seq_id.astype(str))
    for earlier, _ in (v for k, v in ROUNDS.items() if k != name):  # never a visit another bulk round took
        if (f := root / cfg["work"] / earlier).exists():
            e = pd.read_parquet(f)
            seen |= set(e.source + e.seq_id.astype(str))
    x = x[(x.split == "train") & ~x.camera.isin(held) & ~(x.source + x.seq_id.astype(str)).isin(seen)]
    out = [
        D.take(x[x.label.isin(labels)], b["per_class"], b["per_camera"], rng).assign(
            species=key, role="known", split="train"
        )
        for key, labels in cfg["known"].items()
    ]
    got = pd.concat(out, ignore_index=True)
    got["local"] = got.source + "/" + got.file_name
    return got.assign(visit=got.id, extra=False)


def download(cfg: dict, root: Path, limit: int | None = None, name: str = "bulk") -> pd.DataFrame:
    p = D.with_source(plan(cfg, root, name), cfg)
    return D.save(p.head(limit) if limit else p, cfg, root, ROUNDS[name][0])


def download2(cfg: dict, root: Path, limit: int | None = None) -> pd.DataFrame:
    return download(cfg, root, limit, "bulk2")
