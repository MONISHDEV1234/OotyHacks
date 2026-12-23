"""Families the frozen networks know by themselves, beyond the trained classes.

Photos: BioCLIP 2 was trained on full taxonomic names, so a photo is compared with the text
"a photo of Animalia Chordata <class> <order> <family>." for every family in the LILA list (216).
Sounds: Perch 2 scores about 14 800 species; each species of a target class (frogs, mammals, insects; no birds)
counts for its genus's GBIF family. Species of the
hidden genera (val and test unknowns) are left out, exactly as the sound model's own "other" list does.
"""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

SCALE = 100.0  # BioCLIP's own logit scale


def _cfg(root: Path, name: str) -> dict:
    return yaml.safe_load((root / "backend" / "config" / f"{name}.yaml").read_text())


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


# ------------------------------------------------------------------ photos
def photo_families(root: Path) -> list[tuple[str, str, str]]:
    pc = _cfg(root, "photo")
    n = pc["names"]
    t = pd.read_csv(root / pc["data"] / "meta" / n["list"].rsplit("/", 1)[1], dtype=str).fillna("")
    t = t[t["class"].isin(n["classes"]) & (t.family != "") & (t.order != "")]
    return sorted({(c, o, f) for c, o, f in zip(t["class"], t.order, t.family, strict=True)})


class PhotoFamilies:
    def __init__(self, root: Path, cfg: dict, encoder=None):
        fams = photo_families(root)
        self.names = [f for _, _, f in fams]
        path = root / cfg["work"] / "photo_families.npz"
        key = hashlib.sha256(json.dumps(fams).encode()).hexdigest()
        if path.exists() and str((z := np.load(path))["key"]) == key:
            self.text = z["text"]
        else:
            from ooty_photo import embed

            enc = encoder or embed.Encoder(_cfg(root, "photo"), root)
            words = [f"a photo of Animalia Chordata {c.title()} {o.title()} {f.title()}." for c, o, f in fams]
            self.text = np.concatenate([enc.texts(words[i : i + 128]) for i in range(0, len(words), 128)])
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(path, text=self.text, key=key)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        """Family shares for photo features (rows: photos)."""
        return _softmax(SCALE * np.asarray(x, np.float32) @ self.text.T.astype(np.float32))


# ------------------------------------------------------------------ sounds
def _genus_family(cfg: dict, genera: list[str], path: Path) -> dict[str, str]:
    """genus -> "family|class" from the GBIF backbone (cached)."""
    import requests  # only for lookups: the dashboard itself does not need it

    have = json.loads(path.read_text()) if path.exists() else {}
    ua = {"User-Agent": cfg["user_agent"]}

    def one(g: str) -> tuple[str, str]:
        for _ in range(4):
            try:
                j = requests.get(cfg["match"], params={"name": g, "rank": "GENUS"}, headers=ua, timeout=60).json()
                return g, f"{(j.get('family') or '').lower()}|{(j.get('class') or '').lower()}"
            except (requests.RequestException, ValueError):
                continue
        return g, ""

    todo = [g for g in genera if g not in have]
    with ThreadPoolExecutor(8) as ex:
        have.update(dict(ex.map(one, todo)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(have, indent=0, sort_keys=True))
    return have


class SoundFamilies:
    def __init__(self, root: Path, cfg: dict):
        import csv

        ac = _cfg(root, "audio")
        with (root / ac["encoder"]["labels"]).open(newline="") as f:
            labels = [r[0].lower() for r in csv.reader(f)][1:]
        hidden = {n.split()[0] for g in ("val_unknown", "test_unknown") for v in ac[g].values() for n in v[1:]}
        idx = [i for i, n in enumerate(labels) if " " in n and "_" not in n and n.split()[0] not in hidden]
        got = _genus_family(cfg, sorted({labels[i].split()[0] for i in idx}), root / cfg["work"] / "perch_taxa.json")
        target = set(cfg["sound_classes"])  # birds are not a target of this project: their families are left out
        fam = {g: v.split("|")[0] for g, v in got.items() if v.split("|")[0] and v.split("|")[1] in target}
        idx = [i for i in idx if labels[i].split()[0] in fam]
        self.names = sorted({fam[labels[i].split()[0]] for i in idx})
        self.idx = np.array(idx)
        self.col = np.array([self.names.index(fam[labels[i].split()[0]]) for i in idx])

    def __call__(self, z: np.ndarray) -> np.ndarray:
        """Family shares for one recording from Perch's label logits (rows: windows)."""
        z = np.asarray(z, np.float32)[:, self.idx]
        f = np.full((len(z), len(self.names)), -np.inf, np.float32)
        for j in range(len(z)):
            np.maximum.at(f[j], self.col, z[j])
        p = _softmax(f)
        act = 1 / (1 + np.exp(-z.max(axis=1)))  # windows with a clearer call count more
        return (p * act[:, None]).sum(0) / max(act.sum(), 1e-6)
