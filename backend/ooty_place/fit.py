"""Choose the place and season rules on validation files, on top of the photo and sound models' own answers.

Only files with coordinates count (sound recordings, Nilgiri photo-app pictures; camera traps have none).
Records that are themselves one of the models' files are left out, so a file never finds itself.
A rule is kept when it costs at most `keep_if.known_named_drop` of the correct names and removes wrong names.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from ooty_place.rule import Place


def _all_file_ids(root: Path) -> set[str]:
    ids = set(pd.read_parquet(root / "data/audio/manifest.parquet").id.astype(str))
    for n in ("manifest_inat.parquet", "manifest_world.parquet"):
        if (p := root / "data/photo" / n).exists():
            ids |= set(pd.read_parquet(p).id.astype(str))
    return ids


def saved_answers(root: Path, split: str) -> Path:
    """Named after the two heads that gave the answers, so a retrained head never meets the old head's answers."""
    h = hashlib.sha256()
    for work in ("photo", "audio"):
        h.update((root / "data" / work / "head.npz").read_bytes())
    return root / "data/place" / f"answers_{split}_{h.hexdigest()[:10]}.parquet"


def model_answers(root: Path, split: str) -> pd.DataFrame:
    """The photo and sound models' answers for the files with coordinates of one split (saved per split and heads)."""
    out = saved_answers(root, split)
    if out.exists():
        return pd.read_parquet(out)
    from ooty_audio.embed import Perch, decode, windows
    from ooty_audio.head import Bag
    from ooty_audio.head import Head as SoundHead
    from ooty_photo import run as photo

    pc = yaml.safe_load((root / "backend/config/photo.yaml").read_text())
    ac = yaml.safe_load((root / "backend/config/audio.yaml").read_text())
    rows = []
    a = pd.read_parquet(root / "data/audio/manifest.parquet")
    a = a[a.error.isna() & (a.split == split) & a.lat.notna()]
    e = ac["encoder"]
    perch, head = Perch(ac, root), SoundHead.load(root / ac["work"] / "head.npz")
    for r in a.itertuples():
        try:
            y = decode(root / ac["data"] / r.local, e["rate"], e["seconds"] * e["most_windows"])
            w, _ = windows(y, e["rate"] * e["seconds"], e["most_windows"])
            f = perch(w)
            x = f["x"].astype(np.float32)
            x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
            d = head.decide(Bag(x, f["own"], f["rest"], np.zeros(len(x), int), 1)).iloc[0]
        except (ValueError, OSError):
            continue
        rows.append(
            {
                "modality": "audio",
                "truth": r.species if r.group == "known" else None,
                "group": r.group,
                "bucket": d.bucket,
                "named": d.closest if d.bucket == "known" else None,
                "lat": r.lat,
                "lon": r.lon,
                "month": int(str(r.date)[5:7] or 0),
            }
        )
    p = pd.read_parquet(root / "data/photo/manifest_inat.parquet")
    p = p[p.error.isna() & (p.split == split) & p.lat.notna()].reset_index(drop=True)
    images = root / pc["data"] / "images"
    res = []
    for i in range(0, len(p), 256):
        res += photo.predict(pc, root, [images / q for q in p.local.iloc[i : i + 256]])
    for r, o in zip(p.itertuples(), res, strict=True):
        rows.append(
            {
                "modality": "image",
                "truth": r.species if r.role == "known" else None,
                "group": r.role,
                "bucket": o["bucket"],
                "named": o["species"],
                "lat": r.lat,
                "lon": r.lon,
                "month": int(str(r.date)[5:7] or 0),
            }
        )
    d = pd.DataFrame(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    d.to_parquet(out)
    return d


def score(d: pd.DataFrame, withdrawn: np.ndarray) -> dict:
    named = (d.bucket == "known").to_numpy() & ~withdrawn
    known = d.truth.notna().to_numpy()
    return {
        "known_named_right": float((named & known & (d.named == d.truth).to_numpy()).sum() / max(known.sum(), 1)),
        "others_wrongly_named": float((named & ~known).sum() / max((~known).sum(), 1)),
        "known_files": int(known.sum()),
        "other_files": int((~known).sum()),
    }


def fit(cfg: dict, root: Path) -> dict:
    place = Place(cfg, root, leave_out=_all_file_ids(root))
    d = model_answers(root, "val")
    chosen, report = {}, {}
    for mod in ("audio", "image"):
        m = d[d.modality == mod].reset_index(drop=True)
        checks = {}
        for r in m.itertuples():
            checks[r.Index] = (
                (place.far_km(mod, r.named, r.lat, r.lon), place.season(mod, r.named, r.lat, r.lon, r.month))
                if r.bucket == "known"
                else (np.nan, np.nan)
            )
        km = np.array([checks[i][0] for i in range(len(m))])
        sp = np.array([checks[i][1] for i in range(len(m))])
        base = score(m, np.zeros(len(m), bool))
        best = ({"far_km": None, "season_below": None}, base)
        tried = []
        for far, sea in itertools.product([None, *cfg["try"]["far_km"]], [None, *cfg["try"]["season_below"]]):
            out = np.zeros(len(m), bool)
            if far:
                out |= np.isfinite(km) & (km > far)
            if sea:
                out |= np.isfinite(sp) & (sp < sea)
            s = score(m, out)
            tried.append({"far_km": far, "season_below": sea, **{k: round(v, 4) for k, v in s.items()}})
            cost = base["known_named_right"] - s["known_named_right"]
            if (
                cost <= cfg["keep_if"]["known_named_drop"]
                and s["others_wrongly_named"] < best[1]["others_wrongly_named"] - 1e-9
            ):
                best = ({"far_km": far, "season_below": sea}, s)
        chosen[mod] = best[0]
        report[mod] = {
            "before": {k: round(v, 4) for k, v in base.items()},
            "after": {k: round(v, 4) for k, v in best[1].items()},
            "rule": best[0],
            "tried": tried,
        }
    (root / cfg["work"] / "rules.json").write_text(json.dumps(chosen, indent=1))
    return {k: {kk: vv for kk, vv in v.items() if kk != "tried"} for k, v in report.items()}


def evaluate(cfg: dict, root: Path, split: str = "test") -> dict:
    """The chosen rules on held-out files (audio test, Nilgiri photo final): run once, after `fit`."""
    rules = json.loads((root / cfg["work"] / "rules.json").read_text())
    place = Place(cfg, root, leave_out=_all_file_ids(root))
    out = {}
    for mod, sp in (("audio", "test"), ("image", "final")):
        m = model_answers(root, sp if split == "test" else split)
        m = m[m.modality == mod].reset_index(drop=True)
        gone = np.array(
            [
                r.bucket == "known" and place.check(mod, r.named, r.lat, r.lon, r.month, rules[mod])[0] is not None
                for r in m.itertuples()
            ]
        )
        out[mod] = {
            "split": sp,
            "rule": rules[mod],
            "before": score(m, np.zeros(len(m), bool)),
            "after": score(m, gone),
        }
    return out
