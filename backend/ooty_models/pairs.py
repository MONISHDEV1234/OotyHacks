"""Does a recording and a photo together do better than either alone? (python -m ooty_models pairs)

There is no real recording + photo pair of one event in our data, so pairs are SIMULATED: one recording and one photo,
drawn separately, of the same species or not. Both come from the models' held-out tests. The rules are those of
the fusion rules as served, with the thresholds and lambda of dashboard.yaml: nothing is fitted here.
`--split val` was used while writing this file; the `test` numbers are the ones to report.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np

from ooty_data.io import write_json
from ooty_models import export as E
from ooty_models.archive import read
from ooty_models.opinion import answers, row
from ooty_models_stub.fusion import Opinion, Thresholds, fuse, voters

PAIRS, REPEATS = 2000, 200
SPLITS = {"val": ("val", "val", "val_unknown"), "test": ("final", "test", "test_unknown")}
# name: (kind of recording, kind of photo, species: same | different | any)
CASES = {
    "same_species": ("known", "known", "same"),
    "two_species": ("known", "known", "different"),
    "sound_and_empty_photo": ("known", "empty", "any"),
    "noise_and_photo": ("empty", "known", "any"),
    "noise_and_empty_photo": ("empty", "empty", "any"),
    "both_unknown": ("unknown", "unknown", "any"),
}


class Items:
    """Every held-out item of one model: what it is, and the dashboard row the model gives it."""

    def __init__(self, kind: str, role, species, rows: list[dict]):
        self.kind, self.role, self.species, self.rows = kind, np.asarray(role, str), np.asarray(species, str), rows

    def opinion(self, i: int) -> Opinion:
        o = self.rows[i][f"{self.kind}_opinion"]
        return Opinion(True, o["quality"], o["energy_norm"], dict(o["evidence"]), o["novelty"], o["p_noise"])

    def alone(self, i: int) -> tuple[str, str]:
        top = self.rows[i]["fused_top"]
        return self.rows[i]["bucket"], top[0]["species_key"] if top else ""


def load(cfg: dict, root: Path, split: str) -> tuple[Items, Items]:
    th, lam = Thresholds(**cfg["thresholds"]), cfg["lambda"]
    photo_split, sound_split, unknown = SPLITS[split]

    c = read(root, "audio")
    m, b = E.sound.load(c, root)
    h = E.SoundHead.load(root / c["work"] / "head.npz")
    at = np.flatnonzero(E.is_group(m, sound_split, "known", unknown, "noise"))
    t, b = m.iloc[at], b.take(at)
    a = answers(h.decide(b), h.species(b), h.classes, "alive")
    role = t.group.replace({unknown: "unknown", "noise": "empty"})
    sound = Items("audio", role, t.species.fillna(""), [row(x, E.sound_cuts(h), "audio", 1.0, th, lam) for x in a])

    c = read(root, "photo")
    m, x, _ = E.photo.load(c, root)
    h = E.PhotoHead.load(root / c["work"] / "head.npz")
    use = ((m.split == photo_split) & m.role.isin(["known", "unknown", "empty"]) & ~m.extra).to_numpy()
    t, x = m[use], x[use]
    p = t.p_animal.to_numpy()
    a = answers(h.decide(x, p), h.species(h.raw(x, p)), h.classes, "any_animal")
    photo = Items("image", t.role, t.species.fillna(""), [row(y, E.photo_cuts(h), "image", 1.0, th, lam) for y in a])
    return sound, photo


def draw(sound: Items, photo: Items, case: tuple[str, str, str], rng, n: int) -> np.ndarray:
    a, b = np.flatnonzero(sound.role == case[0]), np.flatnonzero(photo.role == case[1])
    if case[2] == "same":
        shared = set(sound.species[a]) & set(photo.species[b])
        a = a[np.isin(sound.species[a], list(shared))]
    out = []
    for i in rng.choice(a, n):
        same = photo.species[b] == sound.species[i]
        out.append((i, rng.choice(b[same] if case[2] == "same" else b[~same] if case[2] == "different" else b)))
    return np.array(out)


def outcome(bucket: str, name: str, truth: set[str]) -> str:
    return bucket if bucket != "known" else "named_right" if name in truth else "named_wrong"


def judge(sound: Items, photo: Items, pairs: np.ndarray, th: Thresholds, lam: float) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"sound": [], "photo": [], "both": []}
    for i, j in pairs:
        truth = {sound.species[i], photo.species[j]} - {""}
        empty = {m for m, (b, _) in (("audio", sound.alone(i)), ("image", photo.alone(j))) if b == "noise"}
        f = fuse(voters({"audio": sound.opinion(i), "image": photo.opinion(j)}, empty), lam, th)
        out["sound"].append(outcome(*sound.alone(i), truth))
        out["photo"].append(outcome(*photo.alone(j), truth))
        out["both"].append(outcome(f.bucket, max(f.probs, key=f.probs.get), truth))
    return out


def share(outcomes: list[str]) -> dict[str, float]:
    return {k: round(v / len(outcomes), 4) for k, v in sorted(Counter(outcomes).items())}


def interval(pairs: np.ndarray, right: np.ndarray, rng) -> list[float]:
    """95 % interval of a mean over pairs. Recordings and photos are redrawn, not pairs: one item is in many pairs."""
    means = []
    for _ in range(REPEATS):
        w = np.ones(len(pairs))
        for side in (0, 1):
            ids, inv = np.unique(pairs[:, side], return_inverse=True)
            w *= rng.multinomial(len(ids), np.full(len(ids), 1 / len(ids)))[inv]
        if w.sum():
            means.append((w * right).sum() / w.sum())
    return [round(float(v), 4) for v in np.quantile(means, [0.025, 0.975])]


def build(cfg: dict, root: Path, split: str = "test") -> dict:
    th, lam = Thresholds(**cfg["thresholds"]), cfg["lambda"]
    sound, photo = load(cfg, root, split)
    out: dict = {"split": split, "simulated_pairs": True, "pairs_per_case": PAIRS, "cases": {}}
    for n, (name, case) in enumerate(CASES.items()):
        rng = np.random.default_rng([cfg["seed"], n])
        p = draw(sound, photo, case, rng, PAIRS)
        got = judge(sound, photo, p, th, lam)
        r = {"recordings": len(set(p[:, 0])), "photos": len(set(p[:, 1]))} | {k: share(v) for k, v in got.items()}
        if name == "same_species":
            right = {k: np.array([x == "named_right" for x in v], float) for k, v in got.items()}
            r["named_right_95"] = {k: interval(p, v, rng) for k, v in right.items()}
            r["gain_over_photo_95"] = interval(p, right["both"] - right["photo"], rng)
            r["species"] = {}
            for s in np.unique(sound.species[p[:, 0]]):
                at = sound.species[p[:, 0]] == s
                r["species"][str(s)] = {"recordings": len(set(p[at, 0])), "photos": len(set(p[at, 1]))} | {
                    k: round(float(v[at].mean()), 4) for k, v in right.items()
                }
        out["cases"][name] = r
    write_json(root / "data" / "gold" / "ml" / f"pairs_{split}.json", out)
    return out
