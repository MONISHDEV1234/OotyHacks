"""The simulated recording + photo test, on small made-up items: how pairs are drawn and counted."""

import numpy as np

from ooty_models import pairs as P
from ooty_models.opinion import Answer, Cuts, row
from ooty_models_stub.fusion import Thresholds

TH, LAM, CUTS = Thresholds(), 0.5, Cuts(0.85, 0.43, 0.65)


def item(kind: str, name: str, right: float = 0.95) -> dict:
    a = Answer("known", right, 0.9, 0.9, 0.9, [name, "tiger", "sloth_bear"], [0.8, 0.15, 0.05])
    return row(a, CUTS, kind, 1.0, TH, LAM)


def items(kind: str, names: list[str]) -> P.Items:
    return P.Items(kind, ["known"] * len(names), names, [item(kind, n) for n in names])


def test_pairs_follow_the_case():
    sound, photo = items("audio", ["gaur", "sambar", "cricket"]), items("image", ["gaur", "gaur", "sambar"])
    rng = np.random.default_rng(0)
    same = P.draw(sound, photo, P.CASES["same_species"], rng, 200)
    assert (sound.species[same[:, 0]] == photo.species[same[:, 1]]).all()
    assert "cricket" not in sound.species[same[:, 0]]  # no photo of it: it cannot be in a same-species pair
    other = P.draw(sound, photo, P.CASES["two_species"], rng, 200)
    assert (sound.species[other[:, 0]] != photo.species[other[:, 1]]).all()


def test_a_name_counts_as_right_only_when_it_is_the_animal():
    assert P.outcome("known", "gaur", {"gaur"}) == "named_right"
    assert P.outcome("known", "gaur", {"sambar"}) == "named_wrong"
    assert P.outcome("known", "gaur", set()) == "named_wrong"  # nothing was there
    assert P.outcome("ambiguous", "gaur", {"gaur"}) == "ambiguous"


def test_agreeing_items_are_named_and_shares_add_up():
    sound, photo = items("audio", ["gaur"]), items("image", ["gaur"])
    got = P.judge(sound, photo, np.array([[0, 0]] * 4), TH, LAM)
    assert got == {k: ["named_right"] * 4 for k in ("sound", "photo", "both")}
    assert sum(P.share(["noise", "ambiguous", "noise"]).values()) == 1.0


def test_the_interval_holds_the_mean_and_widens_with_fewer_items():
    rng = np.random.default_rng(0)
    many = np.c_[np.arange(400), np.arange(400)]
    few = np.c_[np.arange(400) % 8, np.arange(400) % 8]
    right = (np.arange(400) % 8 < 4).astype(float)
    a, b = P.interval(many, right, rng), P.interval(few, right, rng)
    assert a[0] < 0.5 < a[1] and b[1] - b[0] > a[1] - a[0]
