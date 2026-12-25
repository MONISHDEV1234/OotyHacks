"""The small part we train, on top of frozen features, and the rules for "I am not sure" and "not one I know".

1. A linear classifier trained on our photos: every known species, plus "another animal" and "no animal". Its answer
   for the known species is blended with the frozen network's own match between photo and species name.
2. Three small checks, each a logistic regression on a few signals: is there an animal, is it one of the known
   species, and is the name right?
3. Four outcomes: "known" gets a name; "ambiguous" is familiar but unsure, and gets candidates; "unfamiliar" looks
   like no known species; "noise" has no animal. Photos of one visit can be judged together.

Order: fit on train → choose settings and thresholds on val → score the final photos once.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import ClassVar

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import expit, log_softmax, logit, softmax

from ooty_wide.names import SecondOpinion

SAME_PHOTO = 0.985
CLEAR = 4  # how much more the clearest photos of a visit count (chosen on val)
TEXT_SCALE = 100.0  # the frozen network's own scale for photo–name similarity
BUCKETS = ("known", "ambiguous", "unfamiliar", "noise")
KNOWN_SIGNS = ("top", "lead", "near", "gap", "ours", "animal")
ANIMAL_SIGNS = ("animal", "not_empty", "near", "gap")
FAMILIAR_SIGNS = ("near", "gap", "ours")


@dataclass
class Check:
    """Logistic regression on standardised signals."""

    mean: np.ndarray
    sd: np.ndarray
    coef: np.ndarray
    bias: float

    def __call__(self, s: np.ndarray) -> np.ndarray:
        return expit(((s - self.mean) / self.sd) @ self.coef + self.bias)

    @classmethod
    def fit(cls, s: np.ndarray, y: np.ndarray) -> Check:
        mean, sd = s.mean(0), s.std(0) + 1e-9
        w, b = fit_linear((s - mean) / sd, y.astype(int), 2, 1.0, balanced=False)
        return cls(mean, sd, w[:, 1], float(b[1]))

    def pack(self) -> np.ndarray:
        return np.stack([self.mean, self.sd, self.coef, np.full_like(self.mean, self.bias)])

    @classmethod
    def unpack(cls, a: np.ndarray) -> Check:
        return cls(a[0], a[1], a[2], float(a[3, 0]))


def gate_signs(x: np.ndarray, p_animal: np.ndarray) -> np.ndarray:
    return np.hstack([4 * x, logit(np.clip(p_animal, 0.01, 0.99))[:, None] / 4])


def any_animal(gate: np.ndarray, x: np.ndarray, p_animal: np.ndarray) -> np.ndarray:
    """Chance of an animal of any kind. `gate`: one weight per sign, then the bias."""
    return expit(gate_signs(x, p_animal) @ gate[:-1] + gate[-1])


@dataclass
class Head:
    classes: list[str]
    weight: np.ndarray  # features × (known species, another animal, no animal)
    bias: np.ndarray
    names: np.ndarray  # name features of the known species
    centre: np.ndarray  # average photo of each known species
    others: np.ndarray  # name features of many other animals
    blend: float = 0.0
    temperature: float = 1.0
    is_right: np.ndarray = field(default_factory=lambda: np.zeros((4, len(KNOWN_SIGNS))))
    is_animal: np.ndarray = field(default_factory=lambda: np.zeros((4, len(ANIMAL_SIGNS))))
    is_familiar: np.ndarray = field(default_factory=lambda: np.zeros((4, len(FAMILIAR_SIGNS))))
    name_at: float = 0.5  # chance that the name is right, needed to give one
    animal_at: float = 0.5  # chance of an animal, needed to go on
    familiar_at: float = 0.5  # chance of a known species, needed for "ambiguous" instead of "unfamiliar"
    # "is there an animal?" for animals of every kind (ooty_wide/gate.py); empty: the check above decides
    gate: np.ndarray = field(default_factory=lambda: np.zeros(0))
    second: ClassVar = None  # a second opinion on the name (ooty_wide), when its files are installed

    def raw(self, x: np.ndarray, p_animal: np.ndarray, visit: np.ndarray | None = None) -> dict[str, np.ndarray]:
        """Basic measurements per photo, or per visit: the average over its photos, clearer animals counting more."""
        z = x @ self.weight + self.bias
        r = {
            "z": z,
            "near": x @ self.centre.T,
            "text": TEXT_SCALE * x @ self.names.T,
            "other_text": TEXT_SCALE * (x @ self.others.T).max(1, keepdims=True),
            "animal": logit(np.clip(p_animal, 0.01, 0.99))[:, None],
        }
        if visit is None:
            return r
        _, at = np.unique(visit, return_inverse=True)
        w = np.clip(p_animal, 0.02, 1.0) ** CLEAR
        total = np.bincount(at, w)
        out = {k: np.stack([np.bincount(at, w * c) for c in v.T], 1) / total[:, None] for k, v in r.items()}
        out["animal"] = np.full((len(total), 1), -np.inf)
        np.maximum.at(out["animal"], at, r["animal"])
        return out

    def signs(self, r: dict[str, np.ndarray]) -> pd.DataFrame:
        k = len(self.classes)
        z = (r["z"][:, :k] + self.blend * r["text"]) / self.temperature
        every = softmax(r["z"], axis=1)
        order, at = np.sort(z, axis=1), np.arange(len(z))
        pred = z.argmax(1)
        p = softmax(z, axis=1)
        return pd.DataFrame(
            {
                "closest": pred,
                "probability": p.max(1),
                "top": logit(np.clip(p.max(1), 1e-4, 1 - 1e-4)),
                "lead": order[:, -1] - order[:, -2],
                "near": r["near"][at, pred],
                "gap": r["text"].max(1) - r["other_text"][:, 0],
                "ours": logit(np.clip(every[:, :k].sum(1), 1e-4, 1 - 1e-4)),
                "not_empty": -logit(np.clip(every[:, -1], 1e-4, 1 - 1e-4)),
                "animal": r["animal"][:, 0],
            }
        )

    def species(self, r: dict[str, np.ndarray]) -> np.ndarray:
        return softmax((r["z"][:, : len(self.classes)] + self.blend * r["text"]) / self.temperature, axis=1)

    def decide(self, x: np.ndarray, p_animal: np.ndarray, visit: np.ndarray | None = None) -> pd.DataFrame:
        """One row per photo, or per visit in sorted order of the visit names."""
        s = self.signs(self.raw(x, p_animal, visit))
        s["right"] = Check.unpack(self.is_right)(s[list(KNOWN_SIGNS)].to_numpy())
        s["any_animal"] = Check.unpack(self.is_animal)(s[list(ANIMAL_SIGNS)].to_numpy())
        if len(self.gate) and visit is None:  # one photo at a time: the only way it was tested
            s["any_animal"] = any_animal(self.gate, x, p_animal)
        s["familiarity"] = Check.unpack(self.is_familiar)(s[list(FAMILIAR_SIGNS)].to_numpy())
        if self.second is not None and visit is None:
            names = np.array(self.classes)[s.closest]
            s["right"] = self.second(x, names, s.right, s.familiarity, self.name_at)
        bucket = np.where(s.familiarity >= self.familiar_at, "ambiguous", "unfamiliar")
        bucket = np.where(s.right >= self.name_at, "known", bucket)
        s["bucket"] = np.where(s.any_animal < self.animal_at, "noise", bucket)
        s["closest"] = np.array(self.classes)[s.closest]
        return s

    def save(self, path: Path) -> None:
        np.savez(path, **{f.name: np.asarray(getattr(self, f.name)) for f in fields(self)})

    @classmethod
    def load(cls, path: Path) -> Head:
        d = np.load(path)
        v = {k: (float(d[k]) if d[k].ndim == 0 else d[k]) for k in d.files}
        h = cls(**{**v, "classes": [str(c) for c in d["classes"]]})
        h.second = SecondOpinion.installed(Path(path).parent.parent / "wide")
        return h


def fit_linear(x: np.ndarray, y: np.ndarray, n: int, c: float, balanced: bool = True) -> tuple[np.ndarray, np.ndarray]:
    from sklearn.linear_model import LogisticRegression

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        m = LogisticRegression(C=c, max_iter=2000, class_weight="balanced" if balanced else None).fit(x, y)
    if list(m.classes_) != list(range(n)):
        raise ValueError("a class has no training photos")
    if n == 2:
        return np.stack([np.zeros(x.shape[1]), m.coef_[0]], 1), np.array([0.0, m.intercept_[0]])
    return m.coef_.T, m.intercept_


def auroc(known: np.ndarray, unknown: np.ndarray) -> float:
    from scipy.stats import rankdata

    r = rankdata(np.concatenate([known, unknown]))[: len(known)].sum()
    return float((r - len(known) * (len(known) + 1) / 2) / (len(known) * len(unknown)))


def nll(z: np.ndarray, y: np.ndarray) -> float:
    return float(-log_softmax(z, axis=1)[np.arange(len(y)), y].mean())


def calibration_error(p: np.ndarray, right: np.ndarray, bins: int = 10) -> float:
    b = np.clip((p * bins).astype(int), 0, bins - 1)
    return float(sum(abs(p[b == i].mean() - right[b == i].mean()) * (b == i).mean() for i in np.unique(b)))


def drop_repeats(m: pd.DataFrame, x: np.ndarray) -> np.ndarray:
    """Train rows whose picture is (nearly) in a held-out split, or appears earlier in train."""
    tr, held = np.flatnonzero(m.split == "train"), np.flatnonzero(m.split != "train")
    bad = (x[tr] @ x[held].T).max(1) > SAME_PHOTO if len(held) else np.zeros(len(tr), bool)
    twin = np.triu(x[tr] @ x[tr].T > SAME_PHOTO, 1).any(0)
    out = np.zeros(len(m), bool)
    out[tr[bad | twin]] = True
    return out


def rows(m: pd.DataFrame, role: str, split: str) -> np.ndarray:
    """The chosen photos; other photos of the same visit are used only when a whole visit is judged."""
    return ((m.role == role) & (m.split == split) & ~m.extra).to_numpy()


def held_out(s: np.ndarray, y: np.ndarray, group: np.ndarray, folds: int = 5) -> np.ndarray:
    """Check scores for photos from cameras that this fit of the check has not seen: honest input for a threshold."""
    names = np.unique(group)
    fold = pd.Series(np.random.default_rng(0).permutation(len(names)) % folds, index=names)[group].to_numpy()
    out = np.zeros(len(y))
    for f in range(folds):
        out[fold == f] = Check.fit(s[fold != f], y[fold != f])(s[fold == f])
    return out


def lowest_cut(score: np.ndarray, right: np.ndarray, wanted: float, least: int = 40) -> float:
    """The lowest threshold from which on the share of right names stays at or above the wanted share."""
    order = np.argsort(-score)
    share = np.cumsum(right[order]) / np.arange(1, len(order) + 1)
    good = np.flatnonzero(share >= wanted)
    good = good[good >= least - 1]
    return float(score[order][good[-1]]) if len(good) else 1.01


def train(m: pd.DataFrame, x: np.ndarray, classes: list[str], names: np.ndarray, others: np.ndarray, cfg: dict):
    """Returns the head and what was tried. Sees train and val only."""
    rule, k = cfg["rules"], len(classes)
    p_animal = m.p_animal.to_numpy()
    seen = p_animal >= cfg["detector"]["train_floor"]
    y = m.species.map({c: i for i, c in enumerate(classes)}).fillna(k).to_numpy(int)
    y[(m.role == "empty").to_numpy()] = k + 1
    known = rows(m, "known", "train") & seen
    fit_on = np.flatnonzero(known | (rows(m, "other", "train") & seen) | rows(m, "empty", "train"))
    centre = np.stack([x[known & (y == i)].mean(0) for i in range(k)])
    centre /= np.linalg.norm(centre, axis=1, keepdims=True)
    va, vu, ve = (rows(m, r, "val") for r in ("known", "unknown", "empty"))
    clear, tried, best = va & seen, [], None
    for c in rule["try_c"]:
        w, b = fit_linear(x[fit_on], y[fit_on], k + 2, c)
        for blend in rule["try_blend"]:
            h = Head(classes, w, b, names, centre, others, blend)
            r = h.raw(x[clear], p_animal[clear])
            z = r["z"][:, :k] + blend * r["text"]
            t = float(minimize_scalar(lambda s, z=z: nll(z / s, y[clear]), bounds=(0.05, 20), method="bounded").x)
            h.temperature, loss = t, nll(z / t, y[clear])
            tried.append(
                {"c": c, "blend": blend, "val_right": float((z.argmax(1) == y[clear]).mean()), "val_loss": loss}
            )
            if best is None or loss < best[0]:
                best = (loss, h)
    h = best[1]
    # the three checks and their thresholds, on val cameras: every photo alone, and every visit as a whole
    alone = np.flatnonzero(va | vu | ve)
    val = np.flatnonzero((m.split == "val") & m.role.isin(["known", "unknown", "empty"]))
    visit = m.visit.astype(str).to_numpy()
    main = pd.Series(alone, index=visit[alone]).sort_index()  # one main photo per visit, in the order of raw()
    parts = [h.signs(h.raw(x[alone], p_animal[alone])), h.signs(h.raw(x[val], p_animal[val], visit[val]))]
    s = pd.concat(parts, ignore_index=True)
    who = np.concatenate([alone, main.to_numpy()])
    if len(who) != len(s):
        raise ValueError("a visit without its main photo")
    group, animal, in_list = m.camera.to_numpy()[who], (va | vu)[who], va[who]
    right = in_list & (s.closest.to_numpy() == y[who])
    a, b, c = (s[list(n)].to_numpy() for n in (ANIMAL_SIGNS, FAMILIAR_SIGNS, KNOWN_SIGNS))
    h.is_animal, h.is_right = Check.fit(a, animal).pack(), Check.fit(c, right).pack()
    h.is_familiar = Check.fit(b[animal], in_list[animal]).pack()
    has = held_out(a, animal, group)
    h.animal_at = float(np.quantile(has[animal], 1 - rule["animals_kept"]))
    fam = held_out(b[animal], in_list[animal], group[animal])
    steps = np.unique(fam)
    kept = np.array([(fam[in_list[animal]] >= t).mean() + (fam[~in_list[animal]] < t).mean() for t in steps])
    h.familiar_at = float(steps[int(kept.argmax())])
    ok, sure = has >= h.animal_at, held_out(c, right, group)
    h.name_at = lowest_cut(sure[ok], right[ok], rule["right_when_named"])
    trade = []
    for wanted in (0.90, 0.925, 0.95, 0.975):  # naming more animals costs more wrong names: the choice, in numbers
        cut = lowest_cut(sure[ok], right[ok], wanted)
        called = ok & (sure >= cut)
        named, wrong = float(called[in_list].mean()), float(called[animal & ~in_list].mean())
        trade.append({"right_when_named": wanted, "cut": cut, "known_named": named, "unknown_named": wrong})
    info = {
        "tried_on_val": tried,
        "train_photos": {
            r: int((rows(m, r, "train") & (seen | (r == "empty"))).sum()) for r in ("known", "other", "empty")
        },
        "val_photos": {"known": int(va.sum()), "unknown": int(vu.sum()), "empty": int(ve.sum())},
        "val_unknown_auroc": auroc(fam[in_list[animal]], fam[~in_list[animal]]),
        "val_animal_auroc": auroc(has[animal], has[~animal]),
        "val_trade_off": trade,
    }
    return h, info


def measure(m: pd.DataFrame, x: np.ndarray, h: Head, split: str, visits: bool = False) -> dict:
    """End to end: every photo (or every visit) counts, including those where the detector missed the animal."""
    use = ((m.split == split) & m.role.isin(["known", "unknown", "empty"]) & (visits | ~m.extra)).to_numpy()
    m, x = m[use].reset_index(drop=True), x[use]
    visit = m.visit.astype(str).to_numpy() if visits else None
    d = h.decide(x, m.p_animal.to_numpy(), visit)
    p = h.species(h.raw(x, m.p_animal.to_numpy(), visit))
    if visits:
        m = m.sort_values("extra", kind="stable").drop_duplicates("visit").sort_values("visit").reset_index(drop=True)
        assert list(m.visit.astype(str)) == sorted(set(visit))
    kn, un, em = ((m.role == r).to_numpy() for r in ("known", "unknown", "empty"))
    truth, bucket = m.species.to_numpy(), d.bucket.to_numpy()
    right, called = d.closest.to_numpy() == truth, bucket == "known"
    top3 = (np.array(h.classes)[np.argsort(-p, axis=1)[:, :3]] == truth[:, None]).any(1)
    cam = pd.DataFrame({"c": m.camera[kn], "r": right[kn], "n": called[kn], "nr": (called & right)[kn]})
    cam = cam.assign(one=1).groupby("c")[["r", "one", "nr", "n"]].sum().to_numpy()
    boot = cam[np.random.default_rng(0).integers(0, len(cam), (3000, len(cam)))].sum(1)
    ci = lambda a, b: [float(v) for v in np.percentile(boot[:, a] / np.maximum(boot[:, b], 1), [2.5, 97.5])]  # noqa: E731
    share = lambda k: {b: float((bucket[k] == b).mean()) for b in BUCKETS} if k.any() else None  # noqa: E731
    mean = lambda v: float(v.mean()) if len(v) else None  # noqa: E731
    recall = {c: float(right[kn & (truth == c)].mean()) for c in h.classes if (kn & (truth == c)).any()}
    return {
        "known": {
            "photos": int(kn.sum()),
            "cameras": len(cam),
            "best_guess_right": mean(right[kn]),
            "best_guess_right_95ci": ci(0, 1),
            "best_guess_right_class_average": float(np.mean(list(recall.values()))),
            "right_in_best_three": mean(top3[kn]),
            "named_and_right": mean((called & right)[kn]),
            "right_when_named": mean(right[kn & called]),
            "right_when_named_95ci": ci(2, 3),
            "in_candidates_when_ambiguous": mean(top3[kn & (bucket == "ambiguous")]),
            "buckets": share(kn),
            "by_species": recall,
            "by_source": {
                s: {
                    "photos": int((kn & k).sum()),
                    "best_guess_right": mean(right[kn & k]),
                    "right_when_named": mean(right[kn & k & called]),
                    "buckets": share(kn & k),
                }
                for s in sorted(set(m.source[kn]))
                for k in [(m.source == s).to_numpy()]
            },
        },
        "unknown": {
            "photos": int(un.sum()),
            "auroc": auroc(d.familiarity[kn].to_numpy(), d.familiarity[un].to_numpy()),
            "wrongly_named": mean(called[un]),
            "buckets": share(un),
            "wrongly_named_by_species": {
                s: [int((un & (truth == s)).sum()), mean(called[un & (truth == s)])] for s in sorted(set(truth[un]))
            },
        },
        "empty": {"photos": int(em.sum()), "rejected": mean(bucket[em] == "noise"), "buckets": share(em)},
        "right_when_named_all_photos": mean((right & kn)[called]),
        "calibration_error": calibration_error(d.right.to_numpy(), right & kn),
    }
