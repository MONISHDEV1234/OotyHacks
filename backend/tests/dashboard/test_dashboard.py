"""The parts between the trained models and the dashboard, without the networks: small made-up numbers only."""

import json

import numpy as np
import pytest

from api.ghost import report
from api.schemas import GhostReport
from ooty_data.gold.data_health import _short
from ooty_data.silver.context import apply_facts, count_known
from ooty_models.discover import agreement, alone, groups, matched, probe, unit
from ooty_models.opinion import Answer, Cuts, moved, row
from ooty_models_stub.fusion import Thresholds, join_rows

TH, LAM = Thresholds(), 0.5
CUTS = Cuts(0.85, 0.43, 0.65)


@pytest.mark.parametrize("cut, line", [(0.57, 0.6), (0.35, 0.62), (0.15, 0.5)])
def test_moving_a_score_never_changes_its_side_of_the_cut(cut, line):
    v = np.r_[np.linspace(0, 1, 2001), cut, np.nextafter(cut, 0), np.nextafter(cut, 1)]
    out = np.array([moved(float(x), cut, line, bool(x >= cut)) for x in v])
    assert ((out >= line) == (v >= cut)).all()
    assert (np.diff(out[:2001]) >= 0).all() and out.min() >= 0 and out.max() <= 1


def answer(bucket, right=0.95, alive=0.9, familiar=0.9):
    return Answer(bucket, right, alive, familiar, 0.9, ["gaur", "sambar", "tiger"], [0.8, 0.15, 0.05])


@pytest.mark.parametrize(
    "bucket, kw",
    [
        ("known", {}),
        ("ambiguous", {"right": 0.6}),
        ("unfamiliar", {"right": 0.3, "familiar": 0.2}),
        ("noise", {"alive": 0.1}),
    ],
)
def test_the_dashboard_shows_the_bucket_the_model_chose(bucket, kw):
    for kind in ("audio", "image"):
        for quality in (0.0, 0.5, 1.0):
            r = row(answer(bucket, **kw), CUTS, kind, quality, TH, LAM)
            assert r["bucket"] == bucket
            assert bool(r["fused_top"]) == (bucket != "noise")


def test_a_row_that_disagrees_with_the_model_stops_the_export():
    with pytest.raises(RuntimeError):
        row(answer("known", right=0.3, familiar=0.1), CUTS, "audio", 1.0, TH, LAM)


def test_groups_and_their_scores():
    r = np.random.default_rng(0)
    centre = unit(r.normal(size=(3, 16)))
    truth = np.repeat([0, 1, 2], [9, 7, 2])
    x = unit(centre[truth] + r.normal(0, 0.02, (18, 16)))
    g = groups(x, 0.4, 3)
    assert g[:16].tolist() == truth[:16].tolist() and (g[16:] == -1).all()  # two items are not a group
    assert len(set(alone(g)[16:])) == 2
    assert matched(truth, g) == pytest.approx(17 / 18)
    assert 0.8 < agreement(truth, g) < 1


def test_a_probe_finds_the_new_class_and_says_when_it_cannot_be_tested():
    r = np.random.default_rng(1)
    x = unit(np.r_[r.normal(0, 1, (60, 8)), r.normal(0, 0.2, (12, 8)) + np.eye(8)[0] * 3])
    w, b, cut, auc = probe(x, np.arange(60, 68), np.arange(0, 20), 0)
    assert auc > 0.95 and (1 / (1 + np.exp(-(x[68:] @ w + b))) >= cut).all()
    assert probe(x, np.array([60]), np.arange(0, 20), 0)[3] is None


def test_prepared_facts_win_and_are_counted():
    empty = {"gbif_key": None, "elev_min_m": None, "iucn_code": None, "endemic_wg": False, "in_training": False}
    out = apply_facts(
        [{"accepted_key": "gaur", **empty}],
        [{"accepted_key": "gaur", "iucn_code": "VU"}, {"accepted_key": "tiger", "iucn_code": None}],
    )
    assert {r["accepted_key"]: r["iucn_code"] for r in out} == {"gaur": "VU", "tiger": None}
    assert count_known(out)["with_iucn"] == 1  # an unknown status is not "not evaluated"


def test_licence_names():
    assert _short("http://creativecommons.org/licenses/by-nc/4.0/legalcode") == "CC BY-NC 4.0"
    assert _short("http://creativecommons.org/publicdomain/zero/1.0/legalcode") == "CC0 1.0"
    assert _short("own terms") == "own terms"


def test_ghost_report_is_absent_or_complete(tmp_path):
    assert report(tmp_path) is None
    score = {"presence": {"accuracy": 0.9}, "accuracy_95ci": [0.88, 0.92], "accuracy_by_period": {"W1": 1, "W0": 1}}
    score["loss_first_to_last"] = {"real_losses": 10.0, "recall": 0.8, "precision": 0.7}
    files = {
        "summary": {
            "unlabelled_site_changes": {"unclear": 1},
            "misleading_trends": 0,
            "data_fixes": {},
            "record": {"at": "2026-01-01"},
        },
        "metrics": {
            "model": score,
            "labelled_sites": 5,
            "simple_rules": {"a": {"presence": {"accuracy": 0.7}}, "b": {"presence": {"accuracy": 0.8}}},
        },
        "trends": [],
        "site_plan": {"budget": 3, "spent": 2, "sites": [], "regions_by_priority": []},
        "cleaning_report": {"reference_occupancy": {"rows_out": 20}},
    }
    for name, d in files.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(d))
    (tmp_path / "tables" / "cleaned").mkdir(parents=True)
    (tmp_path / "tables" / "cleaned" / "species.csv").write_text("species_id,guild\nX1,frog\n")
    r = GhostReport.model_validate(report(tmp_path))
    assert (r.score.best_simple_rule, r.periods, r.species) == (0.8, ["W0", "W1"], {"X1": "frog"})


def both(sound: Answer, photo: Answer) -> dict:
    rows = [row(a, CUTS, k, 1.0, TH, LAM) | {"media_ids": [k]} for a, k in ((sound, "audio"), (photo, "image"))]
    return join_rows(rows, LAM, TH)


def test_a_recording_and_a_photo_are_judged_together():
    sure, unsure = answer("known"), answer("ambiguous", right=0.7)
    r = both(unsure, sure)
    assert (r["bucket"], r["prediction_set"], r["media_ids"]) == ("known", ["gaur"], ["audio", "image"])
    assert set(r["weights"]) == {"audio", "image"} and r["audio_opinion"] and r["image_opinion"]

    other = Answer("known", 0.95, 0.9, 0.9, 0.9, ["golden_jackal", "palm_squirrel", "tiger"], [0.8, 0.15, 0.05])
    r = both(other, sure)  # two animals: both are candidates, neither is forced
    assert (r["bucket"], r["reason"], r["co_occurrence_hint"]) == ("ambiguous", "conflict", True)
    assert set(r["prediction_set"]) == {"golden_jackal", "gaur"}

    nothing = answer("noise", alive=0.05)
    r = both(nothing, nothing)
    assert (r["bucket"], r["fused_top"]) == ("noise", [])
    strange = answer("unfamiliar", right=0.1, familiar=0.1)
    r = both(strange, strange)
    assert r["bucket"] == "unfamiliar" and r["prediction_set"] == [] and r["closest_known_key"]
