import itertools

import numpy as np
import pytest
from scipy.special import expit

from ooty_ghost import clean, evaluate, model
from ooty_ghost.features import Scaler, build
from tests.ghost.world import config, write_world


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    cfg = config()
    t = clean.load(write_world(tmp_path_factory.mktemp("ghost") / "in"))
    d = build(t, cfg, Scaler())
    x = model.Params.start(d).flat()
    x = x + np.random.default_rng(1).normal(0, 0.05, len(x))
    return cfg, d, x


def test_gradient_is_exact(world):
    cfg, d, x = world
    prec, w = model.precision(d, cfg["ridge"]), np.random.default_rng(2).uniform(0, 2, d.n_series)
    _, g = model.objective(x, d, d.labels, w, prec)
    for i in range(0, len(x), 7):
        e = np.zeros(len(x))
        e[i] = 1e-5
        up, down = (model.objective(x + s * e, d, d.labels, w, prec)[0] for s in (1, -1))
        assert g[i] == pytest.approx((up - down) / 2e-5, rel=1e-3, abs=1e-3)


def test_probabilities_match_brute_force(world):
    """Sum over every possible history by hand and compare."""
    _, d, x = world
    p = model.Params.unflat(d, x)
    ev = model._emission(d, p)[0]
    nt = d.labels.shape[1]
    first, gain, loss = (expit(a @ p.v[b]) for a, b in ((d.x_first, "first"), (d.x_move, "gain"), (d.x_move, "loss")))
    got, lost = model.presence(d, p), model.change(d, p, 0, nt - 1, 1, 0)
    for i in range(6):
        prob = {}
        for h in itertools.product((0, 1), repeat=nt):
            q = first[i] if h[0] else 1 - first[i]
            for t in range(1, nt):
                go = loss[i, t - 1] if h[t - 1] else gain[i, t - 1]
                q *= go if h[t] != h[t - 1] else 1 - go
            prob[h] = q * np.exp(sum(ev[i, t, h[t]] for t in range(nt)))
        total = sum(prob.values())
        for t in range(nt):
            assert got[i, t] == pytest.approx(sum(v for h, v in prob.items() if h[t]) / total)
        assert lost[i] == pytest.approx(sum(v for h, v in prob.items() if h[0] and not h[-1]) / total)


def test_known_states_are_respected(world):
    _, d, x = world
    p = model.Params.unflat(d, x)
    known = d.labels >= 0
    assert np.allclose(model.presence(d, p, d.labels)[known], d.labels[known])
    z = model.sample(d, p, np.random.default_rng(0), d.labels)
    assert (z[known] == d.labels[known]).all()


def test_hidden_answers_cannot_leak(world):
    """Flip every answer of the held-out sites: their predictions must not move at all."""
    cfg, d, _ = world
    test = evaluate.folds(d, 2, 0)[0]
    a = evaluate.held_out(d, cfg, test)
    was = d.labels.copy()
    try:
        at = np.isin(d.series_site(), test)
        d.labels[at] = 1 - d.labels[at]
        b = evaluate.held_out(d, cfg, test)
    finally:
        d.labels[:] = was
    assert np.array_equal(a["present"], b["present"]) and np.array_equal(a["lost"], b["lost"])


def test_folds_never_split_or_repeat_a_site(world):
    _, d, _ = world
    parts = evaluate.folds(d, 2, 3)
    joined = np.concatenate(parts)
    assert len(joined) == len(set(joined)) == len(evaluate.labelled_sites(d))


def test_saved_scaling_is_required_when_frozen():
    with pytest.raises(KeyError):
        Scaler(frozen=True)("elevation_m", [1.0, 2.0])
