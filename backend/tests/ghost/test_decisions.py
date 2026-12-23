import itertools
import json

import numpy as np
import pytest

from ooty_data.io import read_parquet
from ooty_ghost import run, sites, trends
from tests.ghost.world import config, write_world


@pytest.mark.parametrize("seed", range(6))
def test_site_choice_is_optimal(seed):
    rng = np.random.default_rng(seed)
    value, cost, region = rng.random(10), rng.integers(1, 6, 10), np.array(list("AAAABBBCCC"))
    pick = sites.choose(value, cost, region, 18, 2)
    best = -1.0
    for n in range(6, 11):
        for c in itertools.combinations(range(10), n):
            c = list(c)
            if cost[c].sum() <= 18 and all((region[c] == r).sum() >= 2 for r in "ABC"):
                best = max(best, value[c].sum())
    if best < 0:
        pytest.skip("no plan fits this draw")
    assert value[pick].sum() == pytest.approx(best)
    assert cost[pick].sum() <= 18 and all((region[pick] == r).sum() >= 2 for r in "ABC")


def test_impossible_budget_is_an_error():
    with pytest.raises(ValueError, match="no plan fits"):
        sites.choose([1, 1], [5, 5], ["A", "A"], 6, 2)


def test_verdicts():
    assert trends.verdict(-0.3, -0.1, -0.2) == ("decline", False)
    assert trends.verdict(-0.05, 0.05, -0.3) == ("no_clear_change", True)
    assert trends.verdict(0.1, 0.3, float("nan")) == ("increase", False)


def test_full_run_writes_consistent_files(tmp_path):
    write_world(tmp_path / "in")
    cfg = config(site_selection={"budget": 12, "min_per_region": 1})
    s = run.run(cfg, tmp_path, workers=2)
    rows = read_parquet(tmp_path / "out" / "presence.parquet")
    assert len(rows) == s["predictions"] == 12 * 2 * 3
    assert all(0 <= r["low"] <= r["presence_probability"] <= r["high"] <= 1 for r in rows)
    plan = json.loads((tmp_path / "out" / "site_plan.json").read_text())
    known = {r["site_id"] for r in rows if r["source"] == "reference"}
    assert plan["spent"] <= 12 and not known & {x["site_id"] for x in plan["sites"]}


def test_works_without_reference_answers(tmp_path):
    (write_world(tmp_path / "in") / "reference_occupancy.csv").unlink()
    cfg = config(site_selection={"budget": 12, "min_per_region": 1})
    assert run.run(cfg, tmp_path, workers=2)["unlabelled_predictions"] == 12 * 2 * 3
