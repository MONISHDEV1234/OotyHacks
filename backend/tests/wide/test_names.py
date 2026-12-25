"""Names for any animal, on a made-up tree of life."""

from __future__ import annotations

import json

import numpy as np
import pytest

from ooty_photo.head import Head
from ooty_wide.names import RANKS, PhotoNames, Tree, answer, checked, in_india, in_indian_records

LINES = [  # species, genus, family, order, class
    ("naja naja", "naja", "elapidae", "", "squamata"),
    ("naja kaouthia", "naja", "elapidae", "", "squamata"),
    ("rusa unicolor", "rusa", "cervidae", "artiodactyla", "mammalia"),
    ("axis axis", "axis", "cervidae", "artiodactyla", "mammalia"),
]
CUTS = dict.fromkeys(RANKS, 0.8)


@pytest.fixture
def folder(tmp_path):
    ranks = {r: np.array([line[i] for line in LINES]) for i, r in enumerate(RANKS)}
    np.savez(
        tmp_path / "photo_names.npz",
        text=np.eye(4, dtype=np.float16),
        common=np.array(["Indian cobra", "", "Sambar", ""]),
        count_india=np.array([100000, 0, 0, 0]),
        count_world=np.zeros(4, int),
        **ranks,
    )
    (tmp_path / "photo_rule.json").write_text(json.dumps({"prior": 1.0, "cuts": CUTS}))
    return tmp_path


def test_the_most_exact_sure_rank_is_given(folder):
    net = PhotoNames(folder)
    sure = net(np.array([0.0, 0.0, 1.0, 0.0]))
    assert (sure["rank"], sure["name"], sure["common"], sure["family"]) == (
        "species",
        "Rusa unicolor",
        "Sambar",
        "Cervidae",
    )
    torn = net(np.array([0.0, 0.0, 0.7, 0.7]))
    assert (torn["rank"], torn["name"]) == ("family", "Cervidae") and "genus" not in torn
    assert net(np.full(4, 0.5)) is None


def test_records_of_the_place_decide_between_look_alikes(folder):
    net, x = PhotoNames(folder), np.array([0.7, 0.7, 0.0, 0.0])
    assert net(x)["rank"] == "genus"
    assert net(x, 11.4, 76.7)["name"] == "Naja naja"
    assert in_india(11.4, 76.7) and not in_india(None, None) and not in_india(48.0, 2.0)


def test_an_empty_rank_counts_for_nothing():
    tree = Tree({r: np.array([line[i] for line in LINES]) for i, r in enumerate(RANKS)})
    best = tree.best(np.array([0.9, 0.1, 0.0, 0.0]))
    assert best["order"][1] == 0.0
    assert "order" not in tree.parents("species", "naja naja")
    assert answer(best, dict.fromkeys(RANKS, 0.95)) == ("genus", "naja", 1.0)


def test_nothing_changes_without_the_files(tmp_path):
    assert PhotoNames.installed(tmp_path) is None


def test_the_gate_decides_what_is_an_animal():
    x, p = np.array([[1.0, 0.0], [-1.0, 0.0]]), np.array([0.01, 0.99])  # the detector is wrong on both
    h = Head(["a", "b"], np.zeros((2, 4)), np.zeros(4), np.eye(2), np.eye(2), np.ones((1, 2)))
    h.gate = np.array([5.0, 0.0, 0.0, 0.0])
    assert list(h.decide(x, p).bucket == "noise") == [False, True]


def test_a_file_without_an_animal_has_no_vote():
    from ooty_models_stub.fusion import Thresholds, join_rows

    def one(kind, bucket, **o):
        op = {"quality": 0.9, "energy_norm": 0.1, "evidence": {}, "novelty": 0.1, "p_noise": 0.1} | o
        return {"media_ids": [kind], "bucket": bucket, f"{kind}_opinion": op, "taxonomy_json": None}

    photo = one("image", "known", evidence={"sambar": 30.0, "gaur": 1.0})
    silence = one("audio", "noise", novelty=0.95, p_noise=0.9)
    both = join_rows([silence, photo], 0.5, Thresholds())
    assert (both["bucket"], both["fused_top"][0]["species_key"]) == ("known", "sambar")
    assert both["weights"]["audio"] == 0.0 and both["audio_opinion"]["weight"] == 0.0
    assert join_rows([silence, one("image", "noise", p_noise=0.9)], 0.5, Thresholds())["bucket"] == "noise"


def test_in_india_a_species_without_indian_records_loses():
    count = np.array([0, 10, 1000])
    assert np.allclose(in_indian_records(count, 0.1, 1.0, 0.0), np.log1p(count))
    w = 0.1 * in_indian_records(count, 0.1, 3.0, 4.0)
    assert w[0] == -4.0 and w[0] < 0 < w[1] < w[2]


class Check:
    """The model's own chance counts, and so does the share of the name's genus."""

    mean, sd, weight, bias, cut = np.zeros(2), np.ones(2), np.array([1.0, 1.0]), np.array(0.0), np.array(0.3)


def test_the_second_opinion_keeps_the_limit_where_it_was():
    p = checked(Check, [np.full(50, 0.9)], [np.logspace(-6, 0, 50)], 0.8)
    own = 1 / (1 + np.exp(-(np.log(9) + np.log(np.logspace(-6, 0, 50) + 1e-6))))
    assert (np.diff(p) > 0).all() and p.min() >= 0 and p.max() <= 1
    assert list(p >= 0.8) == list(own >= 0.3)
