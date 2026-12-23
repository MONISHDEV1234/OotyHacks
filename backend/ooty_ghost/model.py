"""Occupancy over time with imperfect sensors (a two-state hidden Markov model per site × species).

Hidden state: present or absent in each period. A present species is often missed; an absent one is sometimes
reported (false alarm). Both rates depend on the sensor and the conditions. Presence carries over between periods
through colonisation and loss, which depend on the habitat. Labelled sites fix the hidden state while fitting;
unlabelled sites contribute only their detections. Fitted by penalised maximum likelihood with exact gradients.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, log_expit, logsumexp

from ooty_ghost.features import Design

BLOCKS = ("det", "false", "score_absent", "score_shift", "score_logsd", "first", "gain", "loss")
FREE_VARIANCE = 10.0
IMPOSSIBLE = -1e6


@dataclass
class Params:
    v: dict[str, np.ndarray]

    def flat(self) -> np.ndarray:
        return np.concatenate([self.v[b] for b in BLOCKS])

    @staticmethod
    def shapes(d: Design) -> dict[str, int]:
        nd, nf = d.x_det.shape[1], d.x_false.shape[1]
        nm = d.x_move.shape[2]
        return dict(zip(BLOCKS, (nd, nf, nf, nd, 2, d.x_first.shape[1], nm, nm), strict=True))

    @classmethod
    def unflat(cls, d: Design, x: np.ndarray) -> Params:
        out, i = {}, 0
        for b, n in cls.shapes(d).items():
            out[b], i = x[i : i + n], i + n
        return cls(out)

    @classmethod
    def start(cls, d: Design) -> Params:
        v = {b: np.zeros(n) for b, n in cls.shapes(d).items()}
        for i, n in enumerate(d.names["det"]):
            if n.endswith(":level"):
                v["det"][i], v["score_shift"][i] = -1.0, 0.02
        for i, n in enumerate(d.names["false"]):
            if n.endswith(":level"):
                v["false"][i], v["score_absent"][i] = -3.0, 0.15
        v["score_logsd"][:] = np.log(0.12)
        v["gain"][0] = v["loss"][0] = -1.5
        return cls(v)


def precision(d: Design, ridge: dict) -> np.ndarray:
    var = {"free": FREE_VARIANCE, **ridge}
    det, false = ([1 / var[g] for g in d.kind[n]] for n in ("det", "false"))
    move = [1 / var[g] for g in d.kind["move"]]
    # score effects live on a 0–1 scale, about ten times smaller than log-odds effects
    small = [np.array(p) * 100 for p in (false, det)]
    small[0][[g == "free" for g in d.kind["false"]]] = 1 / FREE_VARIANCE
    return np.concatenate([det, false, *small, [0.0, 0.0], [1 / var[g] for g in d.kind["first"]], move, move])


def _emission(d: Design, p: Params):
    """Log-likelihood of every survey row if absent / present, and what the gradients need."""
    y, ld, lf = d.detected, d.x_det @ p.v["det"], d.x_false @ p.v["false"]
    log_q1 = log_expit(-ld) + log_expit(-lf)  # present, but neither detected nor a false alarm
    q1 = np.exp(log_q1)
    p1 = np.maximum(-np.expm1(log_q1), 1e-12)
    l0 = np.where(y > 0, log_expit(lf), log_expit(-lf))
    l1 = np.where(y > 0, np.log(p1), log_q1)
    use = (y == 0) & np.isfinite(d.score)
    s = np.where(use, d.score, 0.0)
    m0 = d.x_false @ p.v["score_absent"]
    m1 = m0 + d.x_det @ p.v["score_shift"]
    sd0, sd1 = np.exp(p.v["score_logsd"])
    r0, r1 = np.where(use, (s - m0) / sd0, 0.0), np.where(use, (s - m1) / sd1, 0.0)
    l0 = l0 - use * p.v["score_logsd"][0] - 0.5 * r0**2
    l1 = l1 - use * p.v["score_logsd"][1] - 0.5 * r1**2
    n = d.labels.size
    evidence = np.stack([np.bincount(d.cell, v, minlength=n) for v in (l0, l1)], -1).reshape(*d.labels.shape, 2)
    return evidence, (expit(ld), expit(lf), q1, p1, use, r0, r1, sd0, sd1)


def _chain(d: Design, p: Params, evidence: np.ndarray, fixed: np.ndarray):
    """Forward–backward. `fixed`: 1/0 where the state is given, −1 where it is unknown."""
    ev = evidence.copy()
    ev[..., 0][fixed == 1] = IMPOSSIBLE
    ev[..., 1][fixed == 0] = IMPOSSIBLE
    lp, lg, ll = d.x_first @ p.v["first"], d.x_move @ p.v["gain"], d.x_move @ p.v["loss"]
    step = np.stack(
        [np.stack([log_expit(-lg), log_expit(lg)], -1), np.stack([log_expit(ll), log_expit(-ll)], -1)], -2
    )  # series × step × from × to
    nt = ev.shape[1]
    f = np.empty_like(ev)
    b = np.zeros_like(ev)
    f[:, 0] = np.stack([log_expit(-lp), log_expit(lp)], -1) + ev[:, 0]
    for t in range(1, nt):
        f[:, t] = logsumexp(f[:, t - 1, :, None] + step[:, t - 1], axis=1) + ev[:, t]
    for t in range(nt - 2, -1, -1):
        b[:, t] = logsumexp(step[:, t] + (ev[:, t + 1] + b[:, t + 1])[:, None, :], axis=2)
    total = logsumexp(f[:, -1], axis=1)
    return ev, f, b, step, total, (lp, lg, ll)


def objective(x: np.ndarray, d: Design, fixed: np.ndarray, weight: np.ndarray, prec: np.ndarray):
    """Negative penalised log-likelihood and its exact gradient."""
    p = Params.unflat(d, x)
    evidence, (pd_, pf, q1, p1, use, r0, r1, sd0, sd1) = _emission(d, p)
    ev, f, b, step, total, (lp, lg, ll) = _chain(d, p, evidence, fixed)
    post = np.exp(f + b - total[:, None, None])  # series × period × state
    w_cell = post * weight[:, None, None]
    g0, g1 = (w_cell[..., s].reshape(-1)[d.cell] for s in (0, 1))
    y = d.detected
    a_det = g1 * np.where(y > 0, q1 * pd_ / p1, -pd_)
    a_false = g1 * np.where(y > 0, q1 * pf / p1, -pf) + g0 * (y - pf)
    e0, e1 = g0 * r0 / sd0, g1 * r1 / sd1
    pair = np.exp(f[:, :-1, :, None] + step + (ev[:, 1:] + b[:, 1:])[:, :, None, :] - total[:, None, None, None])
    pair = pair * weight[:, None, None, None]
    gain = pair[:, :, 0, 1] - expit(lg) * pair[:, :, 0].sum(-1)
    loss = pair[:, :, 1, 0] - expit(ll) * pair[:, :, 1].sum(-1)
    grad = np.concatenate(
        [
            d.x_det.T @ a_det,
            d.x_false.T @ a_false,
            d.x_false.T @ (e0 + e1),
            d.x_det.T @ e1,
            [np.sum(use * g0 * (r0**2 - 1)), np.sum(use * g1 * (r1**2 - 1))],
            d.x_first.T @ (w_cell[:, 0, 1] - weight * expit(lp)),
            np.einsum("it,itj->j", gain, d.x_move),
            np.einsum("it,itj->j", loss, d.x_move),
        ]
    )
    value = -(weight @ total) + 0.5 * np.sum(prec * x**2)
    return value, -grad + prec * x


def fit(d: Design, cfg: dict, labels: np.ndarray, weight: np.ndarray | None = None, start: Params | None = None):
    """`labels`: known states to learn from (−1 elsewhere). `weight`: per series; 0 leaves a series out of the fit."""
    w = np.ones(d.n_series) if weight is None else weight
    x0 = (start or Params.start(d)).flat()
    prec = precision(d, cfg["ridge"])
    unit = np.concatenate([np.full(n, 0.05 if b.startswith("score") else 1.0) for b, n in Params.shapes(d).items()])

    def scaled(u):  # score effects are far smaller numbers than log-odds; equal step sizes converge faster
        value, grad = objective(u * unit, d, labels, w, prec)
        return value, grad * unit

    res = minimize(scaled, x0 / unit, jac=True, method="L-BFGS-B", options={"maxiter": cfg["max_iter"], "ftol": 1e-8})
    info = {"converged": bool(res.success), "iterations": int(res.nit), "loss": float(res.fun)}
    return Params.unflat(d, res.x * unit), info


def presence(d: Design, p: Params, fixed: np.ndarray | None = None) -> np.ndarray:
    """P(present) per series × period, given every period's evidence."""
    fx = np.full(d.labels.shape, -1) if fixed is None else fixed
    _, f, b, _, total, _ = _chain(d, p, _emission(d, p)[0], fx)
    return np.clip(np.exp(f[..., 1] + b[..., 1] - total[:, None]), 0.0, 1.0)  # rounding can exceed 1 slightly


def change(d: Design, p: Params, a: int, b: int, was: int, now: int, fixed: np.ndarray | None = None) -> np.ndarray:
    """P(state `was` in period a AND state `now` in period b): a joint probability, not a product of two."""
    fx = np.full(d.labels.shape, -1) if fixed is None else fixed
    evidence = _emission(d, p)[0]
    total = _chain(d, p, evidence, fx)[4]
    want = fx.copy()
    clash = ((fx[:, a] >= 0) & (fx[:, a] != was)) | ((fx[:, b] >= 0) & (fx[:, b] != now))
    want[:, a], want[:, b] = was, now
    out = np.exp(_chain(d, p, evidence, want)[4] - total)
    return np.where(clash, 0.0, np.clip(out, 0, 1))


def sample(d: Design, p: Params, rng: np.random.Generator, fixed: np.ndarray | None = None) -> np.ndarray:
    """One plausible history (0/1 per period) for every series."""
    fx = np.full(d.labels.shape, -1) if fixed is None else fixed
    _, f, _, step, _, _ = _chain(d, p, _emission(d, p)[0], fx)
    n, nt = d.labels.shape
    z = np.empty((n, nt), dtype=int)
    z[:, -1] = rng.random(n) < expit(f[:, -1, 1] - f[:, -1, 0])
    row = np.arange(n)
    for t in range(nt - 2, -1, -1):
        s = f[:, t] + step[row, t, :, z[:, t + 1]]
        z[:, t] = rng.random(n) < expit(s[:, 1] - s[:, 0])
    return z
