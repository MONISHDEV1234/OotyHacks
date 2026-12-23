"""More training photos of the photo-app species (python -m ooty_photo download-nilgiri-more).

Same photographer split as the first round (a fixed hash per photographer); only photographers on the training
side who have no validation, final or unknown-species photo are used, and no photo of the first round is reused.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ooty_photo.data import save, split_cameras
from ooty_photo.inat import search


def plan(cfg: dict, root: Path) -> pd.DataFrame:
    c, mc = cfg["inat"], cfg["inat_more"]
    rng = np.random.default_rng(cfg["seed"] + 6)
    first = pd.read_parquet(root / cfg["work"] / "manifest_inat.parquet")
    closed = set(first.camera[(first.split != "train") | (first.role != "known")])
    have = first[first.split == "train"].groupby("camera").size()
    want = [(g, s, v) for g in ("known", "also_on_traps") for s, v in c[g].items()]

    def find(w) -> pd.DataFrame:
        key, *names = w[2]
        return search(key, names, cfg, mc["most"])

    with ThreadPoolExecutor(4) as ex:
        found = list(ex.map(find, want))
    out = []
    for (group, species, _), rows in zip(want, found, strict=True):
        side = split_cameras(sorted(rows.camera.unique()), c["split"], cfg["seed"])
        r = rows[(rows.camera.map(side) == "train") & ~rows.camera.isin(closed) & ~rows.id.isin(set(first.id))]
        r = r.iloc[rng.permutation(len(r))]
        turn = r.groupby("camera").cumcount().to_numpy() + r.camera.map(have).fillna(0).astype(int).to_numpy()
        r = r[turn < c["per_photographer"]["train"]].head(mc["per_species"][group])
        out.append(r.assign(species=species, role="known", split="train"))
    got = pd.concat(out, ignore_index=True)
    return got.assign(visit=got.id, extra=False)


def download(cfg: dict, root: Path, limit: int | None = None) -> pd.DataFrame:
    p = plan(cfg, root)
    return save(p.head(limit) if limit else p, cfg, root, "manifest_inat_more.parquet")
