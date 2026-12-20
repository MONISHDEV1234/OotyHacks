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
    health = json.loads((out / "health.json").read_text())
    assert health["mode"] == "snapshot" and health["models_ready"] is False
    for name in ("overview", "trends", "data-health", "metrics", "map", "clusters", "inbox", "pulse", "candidates"):
        assert (out / f"{name}.json").exists(), name

    # paging: page 1 links to the s2 file, which exists and links to s3 (or ends)
    p1 = json.loads((out / "observations__sort=priority.json").read_text())
    assert p1["next_cursor"] == "s2"
    p2 = json.loads((out / "observations__cursor=s2__sort=priority.json").read_text())
    assert p2["items"][0]["id"] != p1["items"][0]["id"] and p2["next_cursor"] in ("s3", None)
    p3 = out / "observations__cursor=s3__sort=priority.json"
    if p3.exists():
        assert json.loads(p3.read_text())["next_cursor"] is None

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
