import json
import subprocess
import time

import pytest
import yaml
from fastapi.testclient import TestClient

from api.demo import ghost_check, heads_check, measured_check, sweep_requests
from api.main import create_app
from tests.api.test_snapshot import _write_ghost_results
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
        assert status["measured numbers"] == "warn" and status["ghost results"] == "warn"  # fixtures; none built
        assert "trained heads" in status  # depends on this laptop's data/, never a failure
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
    (tmp_path / "snapshot").mkdir()
    (tmp_path / "snapshot" / "manifest.json").write_text(json.dumps({"gold_version": "old"}))
    with _app(tmp_path, demo) as c:
        prep = c.app.state.demo_prep
        assert prep.done.wait(120)
        status = {x["check"]: x["status"] for x in prep.checks}
        assert not prep.ready
        assert status["hero obs_does_not_exist"] == "fail" and status[f"hero {heroes[0]}"] == "ok"
        assert status["rehearsed probe"] == "fail" and status["upload samples"] == "fail"
        assert status["background retrain"] == "warn"  # demo.yaml did not turn it off
        assert "NOT READY" in prep.report()
        snap = next(x for x in prep.checks if x["check"] == "snapshot")
        assert snap["status"] == "warn" and snap["detail"].startswith("built from old")  # paths.snapshot is read


GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


def _model_repo(root):
    for f in (
        "backend/ooty_photo/a.py",
        "backend/ooty_audio/a.py",
        "backend/ooty_ghost/a.py",
        "backend/ooty_models/a.py",
    ):
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        (root / f).write_text("x = 1\n")
    (root / "README.md").write_text("readme\n")
    subprocess.run([*GIT, "init", "-q"], cwd=root, check=True)
    subprocess.run([*GIT, "add", "."], cwd=root, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "one"], cwd=root, check=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()


def _export(gold_ml, commit, dirty=False, cards=("photo", "audio", "ghost")):
    gold_ml.mkdir(parents=True, exist_ok=True)
    run = {"at": "2026-12-23T10:00:00+00:00", "git_commit": commit, "git_dirty": dirty, "config_sha256": "c", "seed": 1}
    models = [{"id": i, "scores": [], "made_by": run} for i in cards]
    (gold_ml / "metrics.json").write_text(json.dumps({"models": models}))
    (gold_ml / "registry.json").write_text(json.dumps({"git_commit": commit, "git_dirty": dirty}))


def test_measured_numbers_check(tmp_path):
    root, ml = tmp_path / "repo", tmp_path / "ml"
    root.mkdir()
    assert measured_check(ml, root)[0] == "warn"  # no export at all
    head = _model_repo(root)
    _export(ml, head)
    status, detail = measured_check(ml, root)
    assert status == "ok" and f"photo {head[:7]}" in detail
    (root / "README.md").write_text("docs change\n")
    assert measured_check(ml, root)[0] == "ok"  # only model code and config matter
    (root / "backend/ooty_photo/a.py").write_text("x = 2\n")
    status, detail = measured_check(ml, root)
    assert status == "warn" and "photo: 1 model file(s) changed" in detail and "export: 1" in detail
    assert "audio" not in detail and "ghost" not in detail and detail.endswith("re-run make eval")
    _export(ml, "0" * 40)
    assert "is not in this clone" in measured_check(ml, root)[1]
    _export(ml, head, dirty=True, cards=("photo",))
    assert "photo: measured with uncommitted changes" in measured_check(ml, root)[1]
    (ml / "metrics.json").write_text(json.dumps({"models": [{"id": "audio", "scores": []}]}))
    assert "audio: no run record" in measured_check(ml, root)[1]


def test_trained_heads_check(tmp_path):
    status, detail = heads_check(tmp_path)
    assert status == "warn" and "data/photo/head.npz" in detail and "data/audio/head.npz" in detail
    (tmp_path / "backend" / "config").mkdir(parents=True)
    (tmp_path / "backend" / "config" / "audio.yaml").write_text("work: data/sound\n")  # the config decides the folder
    for f in ("data/photo/head.npz", "data/sound/head.npz"):
        (tmp_path / f).parent.mkdir(parents=True)
        (tmp_path / f).write_bytes(b"x")
    assert heads_check(tmp_path) == ("ok", "photo, audio")


def test_ghost_results_check(tmp_path):
    assert ghost_check(tmp_path)[0] == "warn"
    _write_ghost_results(tmp_path)
    assert ghost_check(tmp_path)[0] == "ok"
