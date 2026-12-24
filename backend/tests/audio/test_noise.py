"""The kinds of noise, on made-up features."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ooty_audio import noise
from ooty_audio.head import Bag
from ooty_audio.noise import NoiseKind
from ooty_models_stub.fusion import Thresholds, join_rows

CFG = {
    "noise_kinds": {
        "clips": {"rain": ["rain"], "wind": ["wind"], "chainsaw": ["chainsaw"], "engine": ["engine", "train"]},
        "try_c": [10, 100],
        "try_sure": [0.0, 0.5, 0.9],
        "alerts_right": 0.95,
    }
}


def world(spread: float):
    rng = np.random.default_rng(0)
    place = {s: rng.normal(size=16) for s in ("rain", "wind", "chainsaw", "engine", "train", "clapping", "door")}
    rows = [
        {"group": "noise", "species": s, "split": sp}
        for s in place
        for sp in ("train", "val", "test")
        for _ in "12345678"
    ]
    m = pd.DataFrame(rows)
    x = np.stack([place[s] + rng.normal(0, spread, 16) for s in m.species for _ in "12"])
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    n = len(x)
    return m, Bag(x, np.zeros((n, 1)), np.zeros((n, 3)), np.repeat(np.arange(len(m)), 2), len(m))


def test_fit_names_the_kind_and_reads_no_test_clip():
    m, b = world(0.1)
    k, info = noise.fit(m, b, CFG)
    test = np.flatnonzero(m.split == "test")
    assert (np.array(k(noise.features(b.take(test)))) == noise.truth(m.iloc[test], CFG)).mean() > 0.95
    assert info["val"]["alerts"]["right_kind"] == info["val"]["alerts"]["given"] > 0
    m.loc[m.split == "test", "species"] = "rain"
    np.testing.assert_array_equal(noise.fit(m, b, CFG)[0].weight, k.weight)


def test_fit_stops_when_alerts_cannot_be_trusted():
    with pytest.raises(RuntimeError, match="right often enough"):
        noise.fit(*world(50.0), CFG)


def test_unsure_is_other_and_saved_file_answers_the_same(tmp_path):
    k = NoiseKind(["engine", "rain"], np.array([[4.0, 0.0], [0.0, 4.0]]), np.zeros(2), 0.9)
    x = np.array([[1.0, 0.0], [0.0, 1.0], [0.7, 0.7]])
    assert k(x) == ["engine", "rain", "other"]
    k.save(tmp_path / noise.FILE)
    assert NoiseKind.load(tmp_path / noise.FILE)(x) == k(x)
    assert NoiseKind.load(tmp_path / "missing.npz") is None


@pytest.mark.parametrize(("photo_noise", "want"), [(0.9, "chainsaw"), (0.1, None)])
def test_joined_row_keeps_the_kind_only_when_it_is_noise(photo_noise, want):
    def one(kind, p_noise, noise_class):
        o = {"quality": 0.9, "energy_norm": 0.1, "evidence": {"a": 50.0, "b": 0.0}, "novelty": 0.1, "p_noise": p_noise}
        return {"media_ids": [kind], f"{kind}_opinion": o, "noise_class": noise_class}

    r = join_rows([one("audio", 0.9, "chainsaw"), one("image", photo_noise, None)], 0.5, Thresholds())
    assert (r["bucket"] == "noise") == (want is not None)
    assert r["noise_class"] == want
