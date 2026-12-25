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


def logsumexp(z: np.ndarray) -> float:
    return float(z.max() + np.log(np.exp(z - z.max()).sum())) if len(z) else -np.inf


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


def in_indian_records(count: np.ndarray, prior: float, more: float, never: float) -> np.ndarray:
    """How often a species is recorded in India, as a weight on its score. `more`: how much more that counts here
    than in the rest of the world; `never`: taken off for a species without a single record in India."""
    return more * np.log1p(count) - never / max(prior, 1e-6) * (count == 0)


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


class SecondOpinion:
    """Is the name our photo model wants to give also what the wide list sees? The share of the name's own genus
    joins the model's own signs in one check. It was fitted on validation photos, from files that also hold animals
    we never taught. The result is put on the model's own scale, so its limit for giving a name stays where it was."""

    def __init__(self, folder: Path):
        d = np.load(folder / "photo_second.npz")
        n = np.load(folder / "photo_names.npz")
        self.text = n["text"].astype(np.float32)
        self.text /= np.linalg.norm(self.text, axis=1, keepdims=True)
        self.prior = float(d["prior"]) * np.log1p(n["count_world"])
        genus = n["genus"].astype(str)
        self.own = {str(k): np.isin(genus, str(g).split("|")) for k, g in zip(d["classes"], d["genera"], strict=True)}
        self.mean, self.sd, self.weight, self.bias, self.cut = (d[k] for k in ("mean", "sd", "weight", "bias", "cut"))

    @classmethod
    def installed(cls, folder: Path) -> SecondOpinion | None:
        ready = (folder / "photo_second.npz").exists() and (folder / "photo_names.npz").exists()
        return cls(folder) if ready else None

    def __call__(self, x, closest, right, familiarity, name_at: float) -> np.ndarray:
        seen = np.zeros(len(x))
        for i in range(0, len(x), 256):
            p = shares(SCALE * x[i : i + 256] @ self.text.T + self.prior)
            seen[i : i + 256] = [q[self.own[c]].sum() for q, c in zip(p, closest[i : i + 256], strict=True)]
        return checked(self, [right, familiarity], [seen], name_at)


def checked(check, chances: list, seen: list, name_at: float) -> np.ndarray:
    """The chance that the name is right, on a scale where the check's own cut sits at `name_at`."""
    odds = lambda v: np.log(v / (1 - v))  # noqa: E731
    s = [odds(np.clip(np.asarray(v, float), 1e-4, 1 - 1e-4)) for v in chances]
    s = np.stack([*s, *(np.clip(np.log(v + 1e-6), -14, 0) for v in seen)], 1)
    p = 1 / (1 + np.exp(-(((s - check.mean) / check.sd) @ check.weight + check.bias)))
    cut = float(check.cut)
    return np.where(p < cut, name_at * p / cut, name_at + (1 - name_at) * (p - cut) / (1 - cut))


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
    """Perch 2's own list for one recording. A small model trained on about 1 200 other species says which group of
    animals calls, a second one which family; Perch names the animal inside that. Perch mostly knows birds, so its own
    opinion of the group counts for little. Each rank has its own chance of being right, learned on those species."""

    SOURCE = "perch2"

    def __init__(self, folder: Path):
        d = np.load(folder / "sound_names.npz")
        self.d = {k: d[k] for k in d.files}
        self.tree = Tree({r: d[r] for r in RANKS})
        self.common = dict(zip(d["species"].astype(str), d["common"].astype(str), strict=True))
        self.groups = list(d["groups"].astype(str))
        self.rule = r = json.loads((folder / "sound_rule.json").read_text())
        india = in_indian_records(d["count_india"], r["prior"], r.get("india_more", 1.0), r.get("india_never", 0.0))
        self.count = {"india": india, "world": np.log1p(d["count_world"])}

    @classmethod
    def installed(cls, folder: Path) -> SoundNames | None:
        ready = (folder / "sound_names.npz").exists() and (folder / "sound_rule.json").exists()
        return cls(folder) if ready else None

    def _shares(self, z: np.ndarray, group: np.ndarray, family: np.ndarray, count: np.ndarray) -> np.ndarray:
        """A share for every label: first the group, then the label inside its group."""
        r, of = self.rule, self.d["group_of"]
        s = z / r["temperature"] + r["prior"] * count + r["family"] * family[self.d["family_of"]]
        inside = np.array([logsumexp(s[of == j]) for j in range(len(group))])
        g = r["own"] * (inside - logsumexp(inside)) + r["group"] * group
        g -= logsumexp(g)
        out, listed = np.zeros(len(s)), of < len(group)
        out[listed] = np.exp((s - inside[np.minimum(of, len(group) - 1)] + g[np.minimum(of, len(group) - 1)])[listed])
        return out

    def best(self, x: np.ndarray, z: np.ndarray, lat=None, lon=None) -> dict[str, tuple[str, float]]:
        """The likeliest entry of each rank with its chance of being right. `x`, `z`: features and scores per window."""
        d, of = self.d, self.d["group_of"]
        z = z[:, d["label"]].astype(np.float32)
        top = z.max(0)
        z = np.log(np.exp(z - top).mean(0)) + top
        group = np.log(shares(x @ d["group_weight"] + d["group_bias"]).mean(0) + 1e-4)
        family = np.log(shares(x @ d["family_weight"] + d["family_bias"]).mean(0) + 1e-5)
        best = self.tree.best(self._shares(z, group, family, self.count["india" if in_india(lat, lon) else "world"]))
        said = best["class"][0]
        j = self.groups.index(said) if said in self.groups else 0
        high, ours, perch = np.sort(z)[::-1], np.sort(np.exp(group))[::-1], shares(z / 0.5)
        perch = np.array([perch[of == k].sum() for k in range(len(group))])
        signs = [high[0], high[0] - high[1], ours[0], ours[0] - ours[1], np.exp(family.max())]
        signs += [float(perch.argmax() == group.argmax()), np.exp(group[j]), perch[j], *np.eye(len(group))[j]]
        out = {}
        for rank in RANKS:
            name, p = best[rank]
            p = min(max(p, 1e-3), 0.999)
            mean, sd, weight, bias = d[f"mean_{rank}"], d[f"sd_{rank}"], d[f"weight_{rank}"], d[f"bias_{rank}"]
            v = (np.array([np.log(p / (1 - p)), *signs]) - mean) / sd
            out[rank] = name, float(1 / (1 + np.exp(-(v @ weight + bias[0]))))
        return out

    def __call__(self, x: np.ndarray, z: np.ndarray, lat=None, lon=None) -> dict | None:
        best = self.best(x, z, lat, lon)
        return placement(best, answer(best, self.rule["cuts"]), self.tree, self.common, self.SOURCE)
