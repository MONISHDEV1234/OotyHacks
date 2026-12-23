"""Second round of training recordings for the known species (python -m ooty_audio download-more).

Only recordists on the training side are used: the same fixed recordist split as the first round, and no recordist
who has any validation or test recording (of any species, including the unknown ones). Recordings of the first
round, and copies of them, are never taken again, so validation and the reported numbers stay as they were.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ooty_audio import data as D


def plan(cfg: dict, root: Path) -> pd.DataFrame:
    mc, rng = cfg["more"], np.random.default_rng(cfg["seed"] + 5)
    first = pd.read_parquet(root / cfg["work"] / "plan.parquet")
    deep = {**cfg, "gbif": {**cfg["gbif"], "most": mc["most"]}}
    jobs = [(g, s, v[0], v[1:]) for g in D.GROUPS for s, v in cfg[g].items()]

    def find(job):
        group, species, key, names = job
        return D.search(key, names, deep if group == "known" else cfg).assign(group=group, species=species)

    with ThreadPoolExecutor(4) as ex:
        found = pd.concat(ex.map(find, jobs), ignore_index=True)
    found = found.sort_values(["group", "species", "id"]).drop_duplicates("id").reset_index(drop=True)
    side = D.split_recordists(found, cfg["split"], cfg["seed"])
    closed = set(first.recordist[first.split != "train"]) | {w for w, s in side.items() if s != "train"}
    x = found[(found.group == "known") & ~found.recordist.isin(closed) & ~found.id.isin(set(first.id))]
    have = first[first.group == "known"].groupby("recordist").size()
    out = []
    for _, rows in x.groupby("species", sort=True):
        rows = rows.iloc[rng.permutation(len(rows))]
        turn = rows.groupby("recordist").cumcount() + rows.recordist.map(have).fillna(0).astype(int).to_numpy()
        out.append(rows[turn.to_numpy() < mc["per_recordist"]].head(mc["per_class"]))
    got = pd.concat(out, ignore_index=True).assign(split="train", new=False, far=False)
    with ThreadPoolExecutor(cfg["workers"]) as ex:
        got["bytes"] = list(ex.map(lambda u: D.size_of(u, cfg["user_agent"]), got.url))
    big = got.bytes > cfg["limits"]["file_mb"] * 1e6
    got["skipped"] = np.where(got.bytes == 0, "gone", np.where(big, "big", ""))
    return got


def download(cfg: dict, root: Path, limit: int | None = None) -> pd.DataFrame:
    p = plan(cfg, root)
    p = p[p.skipped == ""].reset_index(drop=True)
    p = p.head(limit) if limit else p
    folder = root / cfg["data"]
    budget, line = D.Budget(cfg["more"]["extra_gb"] * 1e9), D.Line()
    with ThreadPoolExecutor(cfg["workers"]) as ex:
        res = list(ex.map(lambda r: D.get_one(r, folder, cfg, budget, line), p.itertuples()))
    p["sha256"], p["bytes"], p["error"] = zip(*res, strict=True)
    p["source"] = "iNaturalist, via GBIF"
    old = set(pd.read_parquet(root / cfg["work"] / "manifest.parquet").sha256.dropna())
    p["copy"] = (p.sha256.isin(old) | p.sha256.duplicated()) & p.error.isna()  # a copy of any first-round sound
    p.drop(columns="skipped").to_parquet(root / cfg["work"] / "manifest_more.parquet")
    return p
