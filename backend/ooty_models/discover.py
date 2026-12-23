"""Groups of unfamiliar items, a map of everything, and the discovery probe. All on frozen features, on the CPU."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def unit(x: np.ndarray) -> np.ndarray:
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


@dataclass
class Space:
    """Directions in which training items differ most; similarity is measured there."""

    mean: np.ndarray
    axes: np.ndarray

    @classmethod
    def fit(cls, x: np.ndarray, dims: int, seed: int) -> Space:
        from sklearn.decomposition import PCA

        p = PCA(dims, random_state=seed).fit(x)
        return cls(p.mean_, p.components_)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        return unit((x - self.mean) @ self.axes.T)


def groups(x: np.ndarray, distance: float, smallest: int) -> np.ndarray:
    """Group number per item, −1 for items without enough company."""
    from sklearn.cluster import AgglomerativeClustering

    if len(x) < 2:
        return np.full(len(x), -1)
    g = AgglomerativeClustering(None, metric="cosine", linkage="average", distance_threshold=distance).fit_predict(x)
    size = np.bincount(g)
    keep = np.flatnonzero(size >= smallest)
    new = np.full(len(size), -1)
    new[keep[np.argsort(-size[keep], kind="stable")]] = np.arange(len(keep))
    return new[g]


def alone(g: np.ndarray) -> np.ndarray:
    """Every item without a group becomes its own group: leaving things out must cost something."""
    out = g.copy()
    out[g < 0] = g.max(initial=-1) + 1 + np.arange((g < 0).sum())
    return out


def agreement(truth: np.ndarray, g: np.ndarray) -> float:
    from sklearn.metrics import adjusted_mutual_info_score

    return float(max(0.0, adjusted_mutual_info_score(truth, alone(g))))


def matched(truth: np.ndarray, g: np.ndarray) -> float:
    """Share of items in the group matched to their species, one group per species."""
    from scipy.optimize import linear_sum_assignment

    if not len(truth):
        return 0.0
    names, t = np.unique(truth, return_inverse=True)
    g = alone(g)
    n = np.zeros((len(names), g.max() + 1), int)
    np.add.at(n, (t, g), 1)
    return float(n[linear_sum_assignment(-n)].sum() / len(truth))


def choose(train: np.ndarray, x: np.ndarray, truth: np.ndarray, cfg: dict, seed: int) -> tuple[Space, dict]:
    """Settings that group the validation unknowns best. The sealed unknowns are not looked at."""
    best, c = None, cfg["clusters"]
    for dims in c["dims"]:
        space = Space.fit(train, dims, seed)
        z = space(x)
        for d in c["distance"]:
            a = agreement(truth, groups(z, d, c["smallest"]))
            if best is None or a > best[1]["val_ami"]:
                best = space, {"dims": dims, "distance": d, "val_ami": round(a, 4)}
    return best


def flat_map(x: np.ndarray, seed: int, shift: float) -> np.ndarray:
    """Two numbers per item: near means similar. Each kind of evidence gets its own half of the page."""
    from sklearn.manifold import TSNE

    p = min(30.0, max(2.0, (len(x) - 1) / 4))
    y = TSNE(2, perplexity=p, metric="cosine", init="random", random_state=seed).fit_transform(x)
    y = (y - y.mean(0)) / np.abs(y - y.mean(0)).max() * 6
    y[:, 0] += shift
    return y


def probe(x: np.ndarray, pos: np.ndarray, neg: np.ndarray, seed: int) -> tuple[np.ndarray, float, float, float | None]:
    """A new class from a few examples: weight, bias, threshold and, with enough examples, the held-out AUC."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedKFold

    rng = np.random.default_rng(seed)
    if len(neg) < 5 * len(pos):  # the rest of the archive stands in for "something else"
        rest = np.setdiff1d(np.arange(len(x)), np.concatenate([pos, neg]))
        neg = np.concatenate([neg, rng.permutation(rest)[: 10 * len(pos)]]).astype(int)
    at, y = np.concatenate([pos, neg]), np.r_[np.ones(len(pos), int), np.zeros(len(neg), int)]
    fit = lambda i: LogisticRegression(alpha=0.1, class_weight="balanced", max_iter=1000).fit(x[at[i]], y[i])  # noqa: E731
    k, auc, cut = min(3, len(pos), len(neg)), None, 0.5
    if k >= 2:
        held = np.zeros(len(y))
        for a, b in StratifiedKFold(k, shuffle=True, random_state=seed).split(at, y):
            held[b] = fit(a).predict_proba(x[at[b]])[:, 1]
        auc = float(roc_auc_score(y, held))
        steps = np.unique(held)
        f1 = [2 * (y[held >= t]).sum() / max((held >= t).sum() + y.sum(), 1) for t in steps]
        cut = float(steps[int(np.argmax(f1))])
    m = fit(np.arange(len(y)))
    return m.coef_[0], float(m.intercept_[0]), cut, auc
