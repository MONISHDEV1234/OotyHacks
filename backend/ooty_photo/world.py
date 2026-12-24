"""Look-alikes from outside Asia (deer, bison, cattle, goats): more "none of the above" for training.

`python -m ooty_photo download-world` fetches research-grade iNaturalist photos (CC0, CC-BY, CC-BY-NC) through GBIF
into data/bronze/lila/images/world/ and writes data/photo/manifest_world.parquet. Species under `train` become
role "other" (split train). Species under `check` are never trained on: they stay in the manifest with role
"world_check" so `python -m ooty_photo world-check` can say how often the model still names them.
"""

from __future__ import annotations

import hashlib
import io
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests
from PIL import Image

LICENCES = ("publicdomain/zero", "licenses/by/", "licenses/by-nc/")


def _records(cfg: dict, w: dict, name: str, ua: dict) -> list[dict]:
    key = requests.get(w["match"], params={"name": name}, headers=ua, timeout=60).json().get("usageKey")
    out, offset = [], 0
    while key and len(out) < w["per_species"] and offset < w["most"]:
        page = requests.get(
            cfg["inat"]["search"],
            params={
                "taxonKey": key,
                "datasetKey": cfg["inat"]["dataset"],
                "mediaType": "StillImage",
                "limit": 100,
                "offset": offset,
            },
            headers=ua,
            timeout=90,
        ).json()
        for o in page.get("results", []):
            media = [
                m
                for m in o.get("media", [])
                if m.get("type") == "StillImage" and any(lic in str(m.get("license", "")) for lic in LICENCES)
            ]
            if media and len(out) < w["per_species"]:
                m = media[0]
                out.append(
                    {
                        "id": str(o["key"]),
                        "url": m["identifier"].replace("/original.", "/medium."),
                        "licence": m.get("license"),
                        "credit": m.get("rightsHolder") or m.get("creator") or "iNaturalist",
                    }
                )
        offset += 100
        if not page.get("results"):
            break
        time.sleep(0.2)
    return out


def download(cfg: dict, root: Path, limit: int | None = None) -> pd.DataFrame:
    w, ua = cfg["world_lookalikes"], {"User-Agent": cfg["user_agent"]}
    rows = []
    for role, names in (("other", w["train"]), ("world_check", w["check"])):
        for name in names:
            for r in _records(cfg, w, name, ua)[:limit]:
                species = name.lower().replace(" ", "_")
                rows.append(
                    r
                    | {
                        "source": "world",
                        "camera": f"world:{r['credit']}",
                        "label": name.lower(),
                        "species": species,
                        "role": role,
                        "split": "train" if role == "other" else "check",
                        "local": f"world/{species}/{r['id']}.jpg",
                    }
                )
    m = pd.DataFrame(rows)
    images = root / cfg["data"] / "images"

    def get(r) -> tuple[str | None, str | None, int]:
        path = images / r.local
        try:
            if not path.exists():
                b = requests.get(r.url, headers=ua, timeout=60).content
                path.parent.mkdir(parents=True, exist_ok=True)
                Image.open(io.BytesIO(b)).convert("RGB").save(path, quality=92)
            data = path.read_bytes()
            return None, hashlib.sha256(data).hexdigest(), len(data)
        except (OSError, requests.RequestException) as e:
            return str(e)[:200], None, 0

    with ThreadPoolExecutor(cfg["workers"]) as ex:
        got = list(ex.map(get, m.itertuples()))
    m["error"], m["sha256"], m["bytes"] = zip(*got, strict=True) if got else ([], [], [])
    m["extra"], m["visit"] = False, m.id
    m.to_parquet(root / cfg["work"] / "manifest_world.parquet")
    return m


def check(cfg: dict, root: Path) -> dict:
    """How often the trained model names a look-alike species it never saw (role world_check)."""
    from ooty_photo import run

    m = pd.read_parquet(root / cfg["work"] / "manifest_world.parquet")
    m = m[(m.role == "world_check") & m.error.isna()].reset_index(drop=True)
    images = root / cfg["data"] / "images"
    res = []
    for i in range(0, len(m), 256):
        res += run.predict(cfg, root, [images / p for p in m.local.iloc[i : i + 256]])
    m["bucket"] = [r["bucket"] for r in res]
    named = m.bucket.eq("known")
    return {
        "photos": len(m),
        "wrongly_named": round(float(named.mean()), 4),
        "by_species": {k: round(float(v), 4) for k, v in named.groupby(m.species).mean().items()},
        "buckets": m.bucket.value_counts(normalize=True).round(4).to_dict(),
    }
