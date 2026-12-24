import json

import pytest
from fastapi.testclient import TestClient

from api.export_snapshot import SnapshotError, export_snapshot, file_name
from api.main import create_app, media_dir
from tests.conftest import make_settings, wait_ready


def test_file_names():
    assert (
        file_name("/api/observations?sort=priority&bucket=unfamiliar")
        == "observations__bucket=unfamiliar__sort=priority"
    )
    assert file_name("/api/observations/obs_000123") == "observations/obs_000123"
    assert file_name("/api/data-health") == "data-health"
    with pytest.raises(SnapshotError):
        file_name("/api/observations?cursor=ab__cd")


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("snap")
    s = make_settings(tmp, n_obs=80, render=True)
    with TestClient(create_app(s)) as c:
        wait_ready(c)
        yield c, s, tmp


def test_snapshot_export(rendered):
    c, s, tmp = rendered
    out = tmp / "snapshot"
    hero = c.get("/api/observations?sort=priority&limit=1").json()["items"][0]["id"]
    m = export_snapshot(c, out, media_dir(s), {"hero_observations": [hero]}, max_obs=50)
    assert m["missing"] == [] and m["errors"] == [] and m["media_files"] > 0
    assert m["absent"] == ["/api/ghost"] and not (out / "ghost.json").exists()  # not run yet: absent, not an error
    health = json.loads((out / "health.json").read_text())
    assert health["mode"] == "snapshot" and health["models_ready"] is False
    for name in ("overview", "trends", "data-health", "metrics", "map", "clusters", "inbox", "pulse", "candidates"):
        assert (out / f"{name}.json").exists(), name

    # one list with every observation, and the names the search needs for those with a detail file
    listing = json.loads((out / "observations.json").read_text())
    assert listing["next_cursor"] is None and listing["total"] == len({x["id"] for x in listing["items"]})
    assert listing["total"] == c.get("/api/observations?limit=1").json()["total"]
    row = next(x for x in listing["items"] if x["id"] == hero)
    top = json.loads((out / f"observations/{hero}.json").read_text())["fusion"]["top"]
    assert all(t["species"]["common"].lower() in row["species_text"] for t in top)

    # media rewritten to /snapshot/media/ and every referenced file copied
    detail = json.loads((out / f"observations/{hero}.json").read_text())
    blob = json.dumps(detail)
    assert '"/media/' not in blob and "/snapshot/media/" in blob
    for url in [u for u in blob.split('"') if u.startswith("/snapshot/media/")]:
        assert (out / "media" / url.removeprefix("/snapshot/media/")).is_file()
    assert (out / f"dossier/observation/{hero}.html").exists()
    assert "/snapshot/media/" in (out / f"dossier/observation/{hero}.html").read_text()
    n_obs = len(list((out / "observations").glob("*.json")))
    assert 0 < n_obs <= 50


def test_snapshot_fails_on_missing_media(rendered, tmp_path):
    c, s, _ = rendered
    with pytest.raises(SnapshotError, match="missing"):
        export_snapshot(c, tmp_path / "snap", tmp_path / "empty_media", {}, max_obs=5)
    man = json.loads((tmp_path / "snap/manifest.json").read_text())
    assert man["missing"]


def test_snapshot_fails_on_bad_hero(rendered, tmp_path):
    c, s, _ = rendered
    with pytest.raises(SnapshotError, match="failed"):
        export_snapshot(c, tmp_path / "snap", media_dir(s), {"hero_observations": ["obs_nope"]}, max_obs=5)


def _write_ghost_results(folder):
    """The smallest set of files `python -m ooty_ghost run` + `evaluate` leave behind (see api/ghost.py)."""
    score = {"presence": {"accuracy": 0.9}, "accuracy_95ci": [0.88, 0.92], "accuracy_by_period": {"W0": 1}}
    score["loss_first_to_last"] = {"real_losses": 10.0, "recall": 0.8, "precision": 0.7}
    files = {
        "summary": {
            "unlabelled_site_changes": {},
            "misleading_trends": 0,
            "data_fixes": {},
            "record": {"at": "2026-12-20"},
        },
        "metrics": {"model": score, "labelled_sites": 5, "simple_rules": {"a": {"presence": {"accuracy": 0.7}}}},
        "trends": [],
        "site_plan": {"budget": 3, "spent": 2, "sites": [], "regions_by_priority": []},
        "cleaning_report": {"reference_occupancy": {"rows_out": 20}},
    }
    folder.mkdir(parents=True, exist_ok=True)
    for name, d in files.items():
        (folder / f"{name}.json").write_text(json.dumps(d))
    (folder / "tables" / "cleaned").mkdir(parents=True, exist_ok=True)
    (folder / "tables" / "cleaned" / "species.csv").write_text("species_id,guild\nX1,frog\n")


def test_snapshot_includes_ghost_results_when_they_exist(rendered):
    c, s, tmp = rendered
    _write_ghost_results(s.path(s.paths.ghost))
    out = tmp / "snapshot_ghost"
    m = export_snapshot(c, out, media_dir(s), {"hero_observations": []}, max_obs=5)
    assert m["absent"] == [] and m["errors"] == []
    assert json.loads((out / "ghost.json").read_text()) == c.get("/api/ghost").json()
