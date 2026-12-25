"""The most exact name the evidence supports, out of many thousand animals.

A frozen network scores every name on its list. Scores are added up along the tree of life: species into genera,
genera into families, orders and classes. The answer is the most exact rank whose share passes that rank's cut
(chosen on validation species). When no rank passes, there is no name: "an animal, kind unknown".

These names never replace the answer of our own models. They are shown next to "unfamiliar" and "ambiguous".
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

RANKS = ("species", "genus", "family", "order", "class")  # most exact first
SCALE = 100.0  # BioCLIP's own scale
INDIA = (6.0, 37.0, 68.0, 98.0)  # south, north, west, east: here the record counts of India are used


def shares(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


class Tree:
    """For every name its place at each rank. An empty rank counts for nothing."""

    def __init__(self, ranks: dict[str, np.ndarray]):
        self.names, self.at = {}, {}
        for r in RANKS:
            v = np.asarray(ranks[r], str)
            self.names[r], at = np.unique(v, return_inverse=True)
            self.at[r] = np.where(v == "", -1, at)

    def best(self, p: np.ndarray) -> dict[str, tuple[str, float]]:
        """The likeliest entry of each rank, for one row of species shares."""
        out = {}
        for r in RANKS:
            ok = self.at[r] >= 0
            total = np.bincount(self.at[r][ok], p[ok], len(self.names[r]))
            i = int(total.argmax())
            out[r] = str(self.names[r][i]), float(total[i])
        return out

    def parents(self, rank: str, name: str) -> dict[str, str]:
        """The wider ranks of a name, from the first entry that has it."""
        i = int(np.flatnonzero(self.at[rank] == np.searchsorted(self.names[rank], name))[0])
        wider = RANKS[RANKS.index(rank) :]
        return {r: str(self.names[r][self.at[r][i]]) for r in wider if self.at[r][i] >= 0}


def answer(best: dict[str, tuple[str, float]], cuts: dict[str, float]) -> tuple[str, str, float] | None:
    """(rank, name, share) of the most exact rank that is sure enough."""
    for r in RANKS:
        name, p = best[r]
        if p >= cuts[r]:
            return r, name, p
    return None


@dataclass
class Rule:
    cuts: dict[str, float]
    prior: float  # weight of how often a species is recorded

    @classmethod
    def load(cls, path: Path) -> Rule:
        d = json.loads(path.read_text())
        return cls({r: float(d["cuts"][r]) for r in RANKS}, float(d["prior"]))


def in_india(lat: float | None, lon: float | None) -> bool:
    if lat is None or lon is None:
        return False
    south, north, west, east = INDIA
    return south <= float(lat) <= north and west <= float(lon) <= east


class PhotoNames:
    """BioCLIP 2.5's names for one photo."""

    SOURCE = "bioclip2.5"

    def __init__(self, folder: Path):
        d = np.load(folder / "photo_names.npz")
        self.text = d["text"].astype(np.float32)
        self.text /= np.linalg.norm(self.text, axis=1, keepdims=True)
        self.tree = Tree({r: d[r] for r in RANKS})
        self.common = dict(zip(d["species"].astype(str), d["common"].astype(str), strict=True))
        self.count = {"india": np.log1p(d["count_india"]), "world": np.log1p(d["count_world"])}
        self.rule = Rule.load(folder / "photo_rule.json")

    @classmethod
    def installed(cls, folder: Path) -> PhotoNames | None:
        ready = (folder / "photo_names.npz").exists() and (folder / "photo_rule.json").exists()
        return cls(folder) if ready else None

    def __call__(self, x: np.ndarray, lat: float | None = None, lon: float | None = None) -> dict | None:
        """The placement of one photo, for the dashboard. `x`: its BioCLIP 2.5 features."""
        known = self.count["india" if in_india(lat, lon) else "world"]
        best = self.tree.best(shares(SCALE * self.text @ np.asarray(x, np.float32) + self.rule.prior * known))
        return placement(best, answer(best, self.rule.cuts), self.tree, self.common, self.SOURCE)


def placement(best: dict, got: tuple[str, str, float] | None, tree: Tree, common: dict, source: str) -> dict | None:
    if got is None:
        return None
    rank, name, p = got
    line = tree.parents(rank, name)
    show = lambda r: line[r].capitalize() if r in line else None  # noqa: E731
    out = {"rank": rank, "name": name.capitalize(), "name_p": round(p, 4), "source": source}
    if rank == "species" and common.get(name):
        out["common"] = str(common[name])
    for r in ("genus", "family"):  # the share of the group the name belongs to, never below that of the name itself
        if r in line:
            out[r] = show(r)
            out[f"{r}_p"] = round(min(1.0, max(p, best[r][1] if best[r][0] == line[r] else 0.0)), 4)
    return out | {k: v for k, v in (("order", show("order")), ("animal_class", show("class"))) if v}


class SoundNames:
    """Perch 2's own list for one recording, steered by two small models trained on about 1 200 other species:
    which group of animals it is, and which family. Each rank has its own chance of being right."""

    SOURCE = "perch2"

    def __init__(self, folder: Path):
        d = np.load(folder / "sound_names.npz")
        self.d = {k: d[k] for k in d.files}
        self.tree = Tree({r: d[r] for r in RANKS})
        self.common = dict(zip(d["species"].astype(str), d["common"].astype(str), strict=True))
        self.count = {"india": np.log1p(d["count_india"]), "world": np.log1p(d["count_world"])}
        self.rule = json.loads((folder / "sound_rule.json").read_text())

    @classmethod
    def installed(cls, folder: Path) -> SoundNames | None:
        ready = (folder / "sound_names.npz").exists() and (folder / "sound_rule.json").exists()
        return cls(folder) if ready else None

    def best(self, x: np.ndarray, z: np.ndarray, lat=None, lon=None) -> dict[str, tuple[str, float]]:
        """The likeliest entry of each rank with its chance of being right. `x`, `z`: features and scores per window."""
        d, r = self.d, self.rule
        z = z[:, d["label"]].astype(np.float32)
        top = z.max(0)
        z = np.log(np.exp(z - top).mean(0)) + top
        group = np.log(shares(x @ d["group_weight"] + d["group_bias"]).mean(0) + 1e-4)
        family = np.log(shares(x @ d["family_weight"] + d["family_bias"]).mean(0) + 1e-5)
        s = z / r["temperature"] + r["prior"] * self.count["india" if in_india(lat, lon) else "world"]
        s = s + r["group"] * np.append(group, -6.0)[d["group_of"]] + r["family"] * family[d["family_of"]]
        best = self.tree.best(shares(s))
        high = np.sort(z)[::-1]
        out = {}
        for rank in RANKS:
            name, p = best[rank]
            p = min(max(p, 1e-3), 0.999)
            sure = np.exp(group.max()), np.exp(family.max())
            signs = np.array([np.log(p / (1 - p)), high[0], high[0] - high[1], *sure])
            mean, sd, weight, bias = d[f"right_{rank}"][:5], *np.split(d[f"right_{rank}"][5:], [5, 10])
            out[rank] = name, float(1 / (1 + np.exp(-(((signs - mean) / sd) @ weight + bias[0]))))
        return out

    def __call__(self, x: np.ndarray, z: np.ndarray, lat=None, lon=None) -> dict | None:
        best = self.best(x, z, lat, lon)
        return placement(best, answer(best, self.rule["cuts"]), self.tree, self.common, self.SOURCE)
