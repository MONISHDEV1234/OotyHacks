"""What kind of noise: rain, wind, a chainsaw, an engine or something else. Asked only about recordings that the sound
model already calls noise, so it never changes an outcome.

Order: fit on the training noise clips → choose on the validation clips → score the test clips once.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import softmax

from ooty_audio.head import Bag, Head, is_group

OTHER = "other"
ALERTS = ("chainsaw", "engine")  # these become human-noise alerts (backend/backendDocs/03 § 2.1)
FILE = "noise_kind.npz"


def features(b: Bag) -> np.ndarray:
    """One row per recording: the average over its windows."""
    x = b.pool(b.x, 0)
    return x / np.linalg.norm(x, axis=1, keepdims=True)


@dataclass
class NoiseKind:
    kinds: list[str]
    weight: np.ndarray  # features × kinds
    bias: np.ndarray
    sure_at: float  # below this chance the answer is "other"

    def __call__(self, x: np.ndarray) -> list[str]:
        p = softmax(np.atleast_2d(x) @ self.weight + self.bias, axis=1)
        return [self.kinds[i] if v[i] >= self.sure_at else OTHER for v, i in zip(p, p.argmax(1), strict=True)]

    def save(self, path: Path) -> None:
        np.savez(path, kinds=np.array(self.kinds), weight=self.weight, bias=self.bias, sure_at=self.sure_at)

    @classmethod
    def load(cls, path: Path) -> NoiseKind | None:
        """None when it was never fitted: the noise is then left without a kind."""
        if not path.exists():
            return None
        d = np.load(path)
        return cls([str(k) for k in d["kinds"]], d["weight"], d["bias"], float(d["sure_at"]))


def truth(m: pd.DataFrame, cfg: dict) -> np.ndarray:
    named = {c: kind for kind, clips in cfg["noise_kinds"]["clips"].items() for c in clips}
    return m.species.map(named).fillna(OTHER).to_numpy(str)


def score(y: np.ndarray, said: np.ndarray, kinds: list[str]) -> dict:
    alert, real = np.isin(said, ALERTS), np.isin(y, ALERTS)
    return {
        "clips": len(y),
        "right": float((said == y).mean()),
        "always_other": float((y == OTHER).mean()),  # what is reached without listening
        "alerts": {"given": int(alert.sum()), "right_kind": int((alert & (said == y)).sum()), "real": int(real.sum())},
        "by_kind": {
            k: {
                "clips": int((y == k).sum()),
                "found": int(((said == k) & (y == k)).sum()),
                "given": int((said == k).sum()),
            }
            for k in kinds
        },
    }


def fit(m: pd.DataFrame, b: Bag, cfg: dict) -> tuple[NoiseKind, dict]:
    """For each strength, the lowest cut at which enough validation alerts are right; then the most right answers."""
    from sklearn.linear_model import LogisticRegression

    rule, tried, best = cfg["noise_kinds"], [], None
    tr, va = (np.flatnonzero(is_group(m, s, "noise")) for s in ("train", "val"))
    x, vx = features(b.take(tr)), features(b.take(va))
    y, vy = truth(m.iloc[tr], cfg), truth(m.iloc[va], cfg)
    for c in rule["try_c"]:
        f = LogisticRegression(C=c, class_weight="balanced", max_iter=5000).fit(x, y)
        for cut in rule["try_sure"]:
            k = NoiseKind([str(v) for v in f.classes_], f.coef_.T, f.intercept_, cut)
            r = score(vy, np.array(k(vx)), k.kinds)
            a = r["alerts"]
            ok = a["given"] > 0 and a["right_kind"] / a["given"] >= rule["alerts_right"]
            tried.append({"c": c, "sure_at": cut, "right": r["right"], **a, "enough_right": ok})
            if ok:
                if best is None or r["right"] > best[0]:
                    best = (r["right"], k, r)
                break
    if best is None:
        raise RuntimeError("no setting gives alerts that are right often enough on the validation clips")
    return best[1], {"val": best[2], "sure_at": best[1].sure_at, "tried_on_val": tried}


def measure(m: pd.DataFrame, b: Bag, h: Head, k: NoiseKind, cfg: dict, split: str) -> dict:
    """The clips of the noise collection, and the animal recordings wrongly called noise: do they raise an alert?"""
    use = np.flatnonzero(is_group(m, split, "noise"))
    unknown = "val_unknown" if split == "val" else "test_unknown"
    animals = np.flatnonzero(is_group(m, split, "known", unknown, "other", "birds"))
    missed = animals[h.decide(b.take(animals)).bucket.to_numpy() == "noise"]
    said = k(features(b.take(missed))) if len(missed) else []
    return score(truth(m.iloc[use], cfg), np.array(k(features(b.take(use)))), k.kinds) | {
        "animals_called_noise": {
            "recordings": len(animals),
            "called_noise": len(missed),
            "with_an_alert": sum(s in ALERTS for s in said),
        }
    }
