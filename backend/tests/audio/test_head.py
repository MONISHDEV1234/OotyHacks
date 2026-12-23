"""Training and the four outcomes, on a small made-up world. Made-up data is used for tests only."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ooty_audio import head
from ooty_audio.head import Bag, Head

CLASSES = ["a", "b", "c"]
CFG = {
    "esc50": {"could_be_known": ["frog"]},
    "rules": {
        "try_c": [30], "try_blend": [0.0, 0.3], "try_sharpness": [0.0, 4.0], "keep_window": 0.3,
        "noise_rejected": 0.95, "right_when_named": 0.95,
    },
}  # fmt: skip


@pytest.fixture(scope="module")
def world():
    """Each recording has one window with its animal and two with background."""
    rng, dim = np.random.default_rng(0), 24
    place = {n: v / np.linalg.norm(v) for n, v in zip("abcouvtn", rng.normal(size=(8, dim)), strict=True)}
    rows, x, own, rest, rec = [], [], [], [], []
    plan = [("known", s, sp, n) for s in CLASSES for sp, n in (("train", 40), ("val", 30), ("test", 30))]
    plan += [("other", "o", "train", 40), ("val_unknown", "u", "val", 40), ("test_unknown", "t", "test", 40)]
    plan += [("noise", "n", sp, 40) for sp in ("train", "val", "test")] + [
        ("esc_animal", "o", sp, 20) for sp in ("val", "test")
    ]
    for group, species, split, n in plan:
        for _ in range(n):
            i = len(rows)
            row = {"id": f"r{i}", "group": group, "species": species, "split": split, "far": False, "new": i % 2 == 0}
            rows.append(row | {"recordist": f"{split}{i % 25}"})
            for w in range(3):
                here = place[species] if w == 0 or group == "noise" else place["n"]
                v = here + rng.normal(0, 0.07, dim)
                x.append(v / np.linalg.norm(v))
                heard = w == 0 and group != "noise"
                own.append([4.0 * (heard and species == c) + rng.normal(0, 0.5) for c in CLASSES])
                rest.append([4.0 * (heard and species in "ouvt") + rng.normal(0, 0.5), 4.0 * (not heard), 0.0])
                rec.append(i)
    m = pd.DataFrame(rows)
    return m, Bag(np.array(x), np.array(own), np.array(rest), np.array(rec), len(m))


@pytest.fixture(scope="module")
def trained(world):
    return head.train(*world, None, CLASSES, CFG)


def test_pooling():
    b = Bag(np.zeros((3, 1)), np.zeros((3, 1)), np.zeros((3, 3)), np.array([0, 0, 1]), 2)
    v = np.array([[0.0, 4.0], [2.0, 0.0], [5.0, 6.0]])
    np.testing.assert_allclose(b.pool(v, 0), [[1, 2], [5, 6]])
    np.testing.assert_allclose(b.pool(v, 1), [[np.log((1 + np.e**2) / 2), np.log((np.e**4 + 1) / 2)], [5, 6]])
    np.testing.assert_allclose(b.best(v), [[2, 4], [5, 6]])


def test_take_keeps_windows_with_their_recording(world):
    m, b = world
    t = b.take(np.array([7, 2]))
    assert (
        t.n == 2
        and np.array_equal(t.x[t.rec == 0], b.x[b.rec == 7])
        and np.array_equal(t.x[t.rec == 1], b.x[b.rec == 2])
    )


def test_it_learns_and_uses_all_four_outcomes(world, trained):
    r = head.measure(*world, trained[0], "test")
    assert r["known"]["best_guess_right"] > 0.95 and r["known"]["right_when_named"] > 0.95
    assert r["unknown"]["wrongly_named"] < 0.1 and r["unknown"]["auroc"] > 0.9
    assert r["noise"]["rejected"] > 0.8 and r["known"]["buckets"]["noise"] < 0.15
    assert r["unknown_near"]["recordings"] == 40 and r["unknown_far"]["recordings"] == 0


def test_animals_from_the_noise_collection_are_not_called_noise(world, trained):
    """A quieter animal from the noise clips' own collection must count when the cut is placed."""
    r = head.measure(*world, trained[0], "test")["animals_from_the_noise_collection"]
    assert r["recordings"] == 20 and r["called_noise"] < 0.1 and r["auroc"] > 0.95


def test_background_windows_are_dropped_from_training(trained):
    w = trained[1]["training_windows"]
    assert w["dropped"] > 0.8 * 2 * (3 * 40 + 40) and w["kept"] >= 160 + 3 * 40


def test_training_never_looks_at_the_test_recordings(world, trained):
    m, b = world
    x = b.x.copy()
    x[(m.split == "test").to_numpy()[b.rec]] = 9.0
    h = head.train(m, Bag(x, b.own, b.rest, b.rec, b.n), None, CLASSES, CFG)[0]
    np.testing.assert_array_equal(h.weight, trained[0].weight)
    assert (h.name_at, h.bio_at, h.familiar_at) == (trained[0].name_at, trained[0].bio_at, trained[0].familiar_at)


def test_a_saved_model_gives_the_same_answers(world, trained, tmp_path):
    m, b = world
    trained[0].save(tmp_path / "h.npz")
    pd.testing.assert_frame_equal(Head.load(tmp_path / "h.npz").decide(b), trained[0].decide(b))


def test_long_recordings_do_not_outvote_short_ones():
    rng = np.random.default_rng(0)
    x = np.concatenate([rng.normal(-1, 1, (30, 2)), rng.normal(1, 1, (30, 2))])
    y, rec = np.repeat([0, 1], 30), np.arange(60)
    longer = np.concatenate([x, np.repeat(x[:1], 50, 0)]), np.append(y, [0] * 50), np.append(rec, [0] * 50)
    w1, w2 = head.fit_linear(x, y, rec, 2, 1.0)[0], head.fit_linear(*longer, 2, 1.0)[0]
    np.testing.assert_allclose(w1, w2, atol=0.02)
