"""Nilgiri species that no open camera-trap collection has: research-grade iNaturalist photos, found through GBIF.

Rules from docs/dataExtraction/sources/D5-inat-endemics.md: one photo per record, the photo's own licence, few per
photographer, split by photographer. Final photos are newer than the frozen network's own training data.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ooty_photo.data import save, split_cameras

OPEN = (
    "creativecommons.org/publicdomain/zero",
    "creativecommons.org/licenses/by/",
    "creativecommons.org/licenses/by-nc/",
)


def usable(rec: dict, names: list[str]) -> dict | None:
    """One row for a GBIF record, or None when the name, licence, photo or photographer is missing."""
    if not any(rec.get("verbatimScientificName", rec.get("scientificName", "")).lower().startswith(n) for n in names):
        return None
    photo = next((p for p in rec.get("media", []) if p.get("type") == "StillImage" and p.get("identifier")), None)
    by = rec.get("recordedBy")
    if not photo or not by or not any(k in (photo.get("license") or "") for k in OPEN):
        return None
    url = photo["identifier"].replace("/original.", "/large.")
    if "inaturalist-open-data" not in url:
        return None
    return {
        "id": str(rec["key"]),
        "source": "inat",
        "camera": f"inat:{by}",
        "label": names[0],
        "date": str(rec.get("eventDate", ""))[:10],
        "lat": rec.get("decimalLatitude"),
        "lon": rec.get("decimalLongitude"),
        "url": url,
        "local": f"inat/{rec['key']}.{url.rsplit('.', 1)[1].split('?')[0].lower()}",
        "licence": photo["license"],
        "credit": f"{photo.get('rightsHolder') or photo.get('creator') or by}, {rec.get('references', '')}",
    }


def search(key: int, names: list[str], cfg: dict, most: int, since: str | None = None) -> pd.DataFrame:
    c, rows = cfg["inat"], []
    q = [("datasetKey", c["dataset"]), ("mediaType", "StillImage"), ("country", c["country"]), ("limit", 300)]
    q += [("license", v) for v in ("CC0_1_0", "CC_BY_4_0", "CC_BY_NC_4_0")]
    q.append(("taxonKey", key) if key else ("scientificName", names[0].capitalize()))
    if since:
        q.append(("eventDate", f"{since},2030-01-01"))
    for offset in range(0, most, 300):
        url = f"{c['search']}?{urllib.parse.urlencode([*q, ('offset', offset)])}"
        ask = urllib.request.Request(url, headers={"User-Agent": cfg["user_agent"]})  # noqa: S310
        with urllib.request.urlopen(ask, timeout=60) as r:  # noqa: S310
            page = json.load(r)
        rows += [u for rec in page["results"] if (u := usable(rec, names))]
        time.sleep(0.3)
        if page["endOfRecords"]:
            break
    return pd.DataFrame(rows).drop_duplicates("id")


def pick(rows: pd.DataFrame, count: dict, cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    """Photographers, not photos, are split. The final set takes only photos the frozen network cannot have seen."""
    c = cfg["inat"]
    rows = rows.assign(split=rows.camera.map(split_cameras(sorted(rows.camera.unique()), c["split"], cfg["seed"])))
    rows = rows.iloc[rng.permutation(len(rows))]
    a, b, west, east = c["south_india"]
    rows["near"] = rows.lat.between(a, b) & rows.lon.between(west, east)
    out = []
    for split, n in count.items():
        # an unknown species is in one split only, so it may also use photographers meant for training
        r = rows[rows.split.isin([split, "train"] if list(count) == [split] else [split])]
        if split == "final":
            r = r[r.date > c["encoder_cutoff"]]
        r = r.groupby("camera").head(c["per_photographer"][split]).sort_values("near", ascending=False, kind="stable")
        out.append(r.head(n).assign(split=split))
    return pd.concat(out, ignore_index=True)


def plan(cfg: dict) -> pd.DataFrame:
    c, rng, out = cfg["inat"], np.random.default_rng(cfg["seed"] + 2), []
    want = [(group, species, spec) for group in c["count"] for species, spec in c[group].items()]

    def find(w) -> pd.DataFrame:
        key, *names = w[2]
        got = pd.concat([search(key, names, cfg, 900), search(key, names, cfg, 600, c["encoder_cutoff"])])
        return got.drop_duplicates("id").sort_values("id")

    with ThreadPoolExecutor(4) as ex:
        found = list(ex.map(find, want))
    for (group, species, _), rows in zip(want, found, strict=True):
        role = "unknown" if group.endswith("unknown") else "known"
        out.append(pick(rows, c["count"][group], cfg, rng).assign(species=species, role=role))
    got = pd.concat(out, ignore_index=True)
    # a photographer belongs to one split for all species together
    trained_on = set(got[got.split == "train"].camera)
    got = got[~((got.role == "unknown") & got.camera.isin(trained_on))].reset_index(drop=True)
    return got.assign(visit=got.id, extra=False)


def download(cfg: dict, root: Path, limit: int | None = None) -> pd.DataFrame:
    p = plan(cfg)
    return save(p.head(limit) if limit else p, cfg, root, "manifest_inat.parquet")
