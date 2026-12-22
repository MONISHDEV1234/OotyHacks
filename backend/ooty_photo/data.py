"""Choose and download real camera-trap photos.

Cameras, not photos, are split into train / val / test: photos from one camera share a background, and a model that
has seen the background can look better than it is. One photo per burst, few per camera, so classes stay varied.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["file_name", "seq_id", "country_code", "location", "width", "height"]


def fetch(url: str, dest: Path, agent: str, tries: int = 4) -> str | None:
    """Download once, to a .part file first. Returns an error text, or None when the file is there."""
    if dest.exists():
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    part, err = dest.with_name(dest.name + ".part"), "no attempt"
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": agent}), timeout=60) as r:  # noqa: S310
                part.write_bytes(r.read())
            os.replace(part, dest)
            return None
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except OSError as e:
            err = type(e).__name__
        time.sleep(2**i)
    part.unlink(missing_ok=True)
    return err


def read_boxes(path: Path, source: str) -> pd.DataFrame:
    """One row per photo with a single usable label. Any photo that may show a person is left out."""
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as f:
        d = json.load(f)
    names = {c["id"]: c["name"].strip().lower() for c in d["categories"]}
    ann = pd.DataFrame([(a["image_id"], names[a["category_id"]]) for a in d["annotations"]], columns=["id", "label"])
    img = pd.DataFrame(d["images"])
    img = img[~img.corrupt.astype(bool)]
    if "country_code" not in img:
        img["country_code"] = img.file_name.str.split("/").str[1]
    labels = ann.groupby("id").label.agg(lambda s: tuple(sorted(set(s))))
    img = img.assign(labels=img.id.map(labels)).dropna(subset=["labels"])
    img = img[img.labels.map(len) == 1]
    img["label"] = img.labels.map(lambda t: t[0])
    first = img.file_name.str.split("/").str[0].str.lower()
    img = img[~first.isin(["humans", "human", "private"]) & (img.label != "human")]
    img["source"] = source
    img["camera"] = source + ":" + img.country_code.astype(str) + ":" + img.location.astype(str)
    return img[["id", "source", "camera", "label", *COLUMNS]]


def split_cameras(cameras, share: dict, seed: int) -> dict[str, str]:
    """A fixed, repeatable place for every camera, independent of which photos are chosen."""
    out, names, edges = {}, list(share), np.cumsum(list(share.values()))
    for c in cameras:
        u = int(hashlib.sha256(f"{seed}:{c}".encode()).hexdigest()[:12], 16) / 16**12
        out[c] = names[min(int(np.searchsorted(edges, u, side="right")), len(names) - 1)]
    return out


def take(rows: pd.DataFrame, n: int, per_camera: int, rng: np.random.Generator) -> pd.DataFrame:
    """Up to `n` photos: one per burst, at most `per_camera` per camera, spread over cameras and sources."""
    rows = rows.iloc[rng.permutation(len(rows))].drop_duplicates(["source", "seq_id"])
    rows = rows.assign(turn=rows.groupby("camera").cumcount())
    rows = rows[rows.turn < per_camera].sort_values("turn", kind="stable")
    # both collections are used; WCS files are about three times smaller, so it gives two photos for each SWG one
    rows["place"] = rows.groupby("source").cumcount() * rows.source.map({"swg": 2.0}).fillna(1.0)
    return rows.sort_values("place", kind="stable").head(n).drop(columns=["turn", "place"])


def choose(x: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    rng = np.random.default_rng(cfg["seed"])
    x = x[~x.label.isin(cfg["broken_labels"])]
    x = x.assign(split=x.camera.map(split_cameras(sorted(x.camera.unique()), cfg["split"], cfg["seed"])))
    asia, out = x[x.country_code.isin(cfg["asia"])], []
    cap = cfg["per_camera"]

    def add(rows, n, key, role):
        out.append(take(rows, n, cap, rng).assign(species=key, role=role))

    for key, labels in cfg["known"].items():
        rows = asia[asia.label.isin(labels)]
        for s, n in cfg["per_class"].items():
            add(rows[rows.split == s], n, key, "known")
    for role, split in (("val_unknown", "val"), ("test_unknown", "test")):
        for key, labels in cfg[role].items():
            rows = asia[asia.label.isin(labels)]
            add(rows[rows.split == split], cfg["per_unknown"], key, "unknown")
    o = cfg["other_animals"]
    far = x[~x.country_code.isin(cfg["asia"]) & (x.split == "train")]
    used = {lab for r in ("known", "val_unknown", "test_unknown") for v in cfg[r].values() for lab in v}
    genus = far.label.str.split().str[0]
    named = far.label.str.fullmatch(r"[a-z]+ [a-z]+") & ~genus.isin(["unknown", "unidentified", *o["never_genera"]])
    far = far[named & ~far.label.str.endswith((" sp", " spp")) & ~far.label.isin(used)]
    size = far.groupby("label").camera.nunique().sort_values(ascending=False, kind="stable")
    for label in size.index[: o["species"]]:
        add(far[far.label == label], o["per_species"], label.replace(" ", "_"), "other")
    for s, n in cfg["empty"].items():
        add(asia[(asia.label == "empty") & (asia.split == s)], n, "empty", "empty")
    got = pd.concat(out, ignore_index=True)
    got["local"] = got.source + "/" + got.file_name
    return got


def extend(x: pd.DataFrame, first: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """More photos for training and tuning, and a fresh "final" set. No visit from the first selection is reused.

    Every camera keeps the place it already has. The final set prefers cameras that have never been used at all; the
    hidden species may use any never-used camera, because they are in no other split.
    """
    m, rng = cfg["more"], np.random.default_rng(cfg["seed"] + 1)
    x = x[~x.label.isin(cfg["broken_labels"])]
    x = x.assign(split=x.camera.map(split_cameras(sorted(x.camera.unique()), cfg["split"], cfg["seed"])))
    x = x[x.country_code.isin(cfg["asia"])]
    x = x[~(x.source + x.seq_id.astype(str)).isin(first.source + first.seq_id.astype(str))]
    x["new_camera"], out = ~x.camera.isin(set(first.camera)), []

    def add(rows, n, key, role, split) -> pd.DataFrame:
        fresh = take(rows[rows.new_camera], n, cfg["per_camera"], rng)
        rest = take(rows[~rows.new_camera], n - len(fresh), cfg["per_camera"], rng)
        out.append(pd.concat([fresh, rest]).assign(species=key, role=role, split=split))
        return out[-1]

    # hidden species first: a never-used camera they take is then closed to training and tuning
    for key, labels in cfg["test_unknown"].items():
        rows = x[x.label.isin(labels) & (x.new_camera | (x.split == "test"))]
        add(rows, m["unknown_final"], key, "unknown", "final")
    x = x[~x.camera.isin(set(pd.concat(out).camera)) | (x.split == "test")]
    for key, labels in cfg["known"].items():
        rows = x[x.label.isin(labels)]
        for source, n in m["train"].items():
            add(rows[(rows.split == "train") & (rows.source == source)], n, key, "known", "train")
        add(rows[rows.split == "val"], m["val"], key, "known", "val")
        add(rows[rows.split == "test"], m["final"], key, "known", "final")
    for split, n in m["empty"].items():
        add(x[(x.label == "empty") & (x.split == ("test" if split == "final" else split))], n, "empty", "empty", split)
    for key, labels in cfg["val_unknown"].items():
        add(x[x.label.isin(labels) & (x.split == "val")], m["unknown_val"], key, "unknown", "val")
    look = m["lookalikes"]
    for key, labels in look["labels"].items():
        rows = x[x.label.isin(labels) & (x.split == "train")]
        out.append(take(rows, look["per_species"], look["per_camera"], rng).assign(species=key, role="other"))
    got = pd.concat(out, ignore_index=True)
    visit, empty = got.source + got.seq_id.astype(str), got.role == "empty"
    got = got[~(empty & visit.isin(visit[~empty]))].reset_index(drop=True)  # an animal's own visit is not "empty"
    got["local"] = got.source + "/" + got.file_name
    return got.drop(columns="new_camera")


def other_frames(x: pd.DataFrame, chosen: pd.DataFrame, n: int) -> pd.DataFrame:
    """Up to `n` more photos of the same visit (camera burst), whatever they show: that is what a camera delivers."""
    key = ["source", "camera", "seq_id"]
    main = chosen[[*key, "id", "species", "role", "split"]].rename(columns={"id": "visit"})
    rows = x.merge(main.drop_duplicates(key), on=key)
    rows = rows[~rows.id.isin(set(chosen.id))].sort_values("file_name").groupby("visit").head(n)
    return rows.assign(local=rows.source + "/" + rows.file_name).reset_index(drop=True)


def catalogue(cfg: dict, root: Path) -> pd.DataFrame:
    frames = []
    for name, s in cfg["sources"].items():
        z = root / cfg["data"] / "meta" / s["boxes"].rsplit("/", 1)[1]
        if err := fetch(s["boxes"], z, cfg["user_agent"]):
            raise RuntimeError(f"{s['boxes']}: {err}")
        frames.append(read_boxes(z, name))
    return pd.concat(frames, ignore_index=True)


def save(plan: pd.DataFrame, cfg: dict, root: Path, name: str) -> pd.DataFrame:
    """Download every photo in the plan and write its manifest: file, hash, source, licence, credit, split."""
    folder = root / cfg["data"] / "images"

    def one(r) -> tuple[str | None, str | None, int]:
        dest = folder / r.local
        err = fetch(r.url, dest, cfg["user_agent"])
        return err, None if err else hashlib.sha256(dest.read_bytes()).hexdigest(), 0 if err else dest.stat().st_size

    with ThreadPoolExecutor(cfg["workers"]) as ex:
        got = list(ex.map(one, plan.itertuples()))
    plan[["error", "sha256", "bytes"]] = pd.DataFrame(got, index=plan.index)
    out = root / cfg["work"]
    out.mkdir(parents=True, exist_ok=True)
    plan.to_parquet(out / name)
    return plan


def with_source(plan: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    src = cfg["sources"]
    return plan.assign(
        url=[src[r.source]["images"] + urllib.parse.quote(r.file_name) for r in plan.itertuples()],
        licence=plan.source.map({k: v["licence"] for k, v in src.items()}),
        credit=plan.source.map({k: v["credit"] for k, v in src.items()}),
    )


def download(cfg: dict, root: Path, limit: int | None = None) -> pd.DataFrame:
    plan = with_source(choose(catalogue(cfg, root), cfg), cfg)
    return save(plan.head(limit) if limit else plan, cfg, root, "manifest.parquet")


def download_more(cfg: dict, root: Path, limit: int | None = None) -> pd.DataFrame:
    x = catalogue(cfg, root)
    first = choose(x, cfg)
    more = extend(x, first, cfg)
    single = pd.concat([first, more], ignore_index=True)
    single = single[single.split.isin(["val", "final"]) & single.role.isin(["known", "unknown"])]
    burst = other_frames(x, single, cfg["more"]["frames"])
    plan = pd.concat([more.assign(visit=more.id, extra=False), burst.assign(extra=True)], ignore_index=True)
    plan = with_source(plan, cfg)
    return save(plan.head(limit) if limit else plan, cfg, root, "manifest_more.parquet")
