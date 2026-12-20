import json
import time

import pytest
import yaml
from fastapi.testclient import TestClient

from api.demo import sweep_requests
from api.main import create_app
from tests.conftest import make_settings, wait_ready

GRID = {"snr_db": [20, 0], "blur_sigma": [0, 2], "drop": [[], ["image"]]}


def test_sweeps_one_axis_at_a_time():
    reqs = sweep_requests("obs_1", GRID)
    assert reqs[0] == {"obs_id": "obs_1", "noise_kind": "rain", "drop": [], "remove_location": False}
    assert len(reqs) == 5  # baseline, 2 SNR, blur 2 (blur 0 = baseline), drop image
    assert len({json.dumps(r, sort_keys=True) for r in reqs}) == len(reqs)


def _app(tmp, demo: dict):
    (tmp / "demo.yaml").write_text(yaml.safe_dump(demo))
    s = make_settings(tmp, n_obs=40, render=True, demo=True, demo_config=tmp / "demo.yaml", retrain_enabled=True)
    return TestClient(create_app(s))


def _pick(c):
    both = [
        x["id"]
        for x in c.get("/api/observations?limit=200").json()["items"]
        if x["modalities"]["audio"]["present"] and x["modalities"]["image"]["present"]
    ]
    members = c.get(f"/api/clusters/{c.get('/api/clusters').json()[0]['id']}").json()["members"]
    return both[:2], [m["id"] for m in members[:4]]


@pytest.fixture(scope="module")
def ids(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("pick")
    with TestClient(create_app(make_settings(tmp, n_obs=40))) as c:
        wait_ready(c)
        return _pick(c)


def test_demo_prep_ready_path(tmp_path, ids):
    heroes, probe = ids
    demo = {
        "hero_observations": heroes,
        "rehearsed_probe": {"name": "rehearsed", "positive_ids": probe},
        "robustness_grid": GRID,
        "retrain_enabled": False,
    }
    with _app(tmp_path, demo) as c:
        prep = c.app.state.demo_prep
        assert prep.done.wait(120)
        status = {x["check"]: x["status"] for x in prep.checks}
        assert prep.ready, prep.report()
        assert status["data"] == "warn" and status["models"] == "warn"  # fixtures + stub are flagged, not hidden
        assert status["robustness sweeps"] == "ok" and status["rehearsed probe"] == "ok"
        assert status["background retrain"] == "ok" and c.app.state.settings.retrain_enabled is False
        assert json.loads((tmp_path / "cache" / "demo_ready.json").read_text())["ready"] is True

        # the live click on a swept setting is answered from the cache
        # (best of 3: the first request after start-up can pay one-off costs on a busy laptop)
        times = []
        for _ in range(3):
            t = time.perf_counter()
            r = c.post("/api/robustness", json={"obs_id": heroes[0], "snr_db": 0})
            times.append((time.perf_counter() - t) * 1000)
            assert r.status_code == 200 and r.json()["cached"] is True
        assert min(times) < 50, f"cached robustness answer took {times} ms"
        assert c.post("/api/robustness", json={"obs_id": heroes[0], "snr_db": 5}).status_code == 202  # not swept
        assert any(p["name"] == "rehearsed" for p in c.get("/api/discovery/probes").json())


def test_demo_prep_flags_problems(tmp_path, ids):
    heroes, _ = ids
    demo = {
        "hero_observations": [heroes[0], "obs_does_not_exist"],
        "rehearsed_probe": {"positive_ids": ["obs_x"]},
        "upload_samples": ["data/demo/missing.wav"],
    }
    with _app(tmp_path, demo) as c:
        prep = c.app.state.demo_prep
        assert prep.done.wait(120)
        status = {x["check"]: x["status"] for x in prep.checks}
        assert not prep.ready
        assert status["hero obs_does_not_exist"] == "fail" and status[f"hero {heroes[0]}"] == "ok"
        assert status["rehearsed probe"] == "fail" and status["upload samples"] == "fail"
        assert status["background retrain"] == "warn"  # demo.yaml did not turn it off
        assert "NOT READY" in prep.report()
