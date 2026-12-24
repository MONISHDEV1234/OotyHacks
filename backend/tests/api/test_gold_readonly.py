"""The API never writes to the gold folder (backend/backendDocs/05 § 1, 09): gold is made read-only on disk, every read
and write endpoint is exercised, and the folder must be byte-for-byte unchanged afterwards."""

import hashlib
import os
import stat

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from ooty_data.gold.build import build_gold
from ooty_models_stub.export import export
from tests.conftest import make_settings, wait_job, wait_ready


def snapshot(folder):
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def set_mode(folder, writable: bool):
    for p in [folder, *folder.rglob("*")]:
        if p.is_dir():
            p.chmod(stat.S_IRWXU if writable else stat.S_IRUSR | stat.S_IXUSR)
        else:
            p.chmod(stat.S_IRUSR | stat.S_IWUSR if writable else stat.S_IRUSR)


@pytest.mark.skipif(getattr(os, "geteuid", lambda: 1)() == 0, reason="root ignores file permissions")
def test_api_never_writes_gold(tmp_path):
    root = tmp_path / "data"
    export(root, seed=11, n_obs=24, n_background=40)
    build_gold(root, render=False, workers=2)
    gold = root / "gold"
    before = snapshot(gold)
    set_mode(gold, writable=False)
    try:
        s = make_settings(tmp_path / "api", api_mode="gold")
        s.paths.gold_app, s.paths.gold_ml, s.paths.media = gold / "app", gold / "ml", root / "media"
        with TestClient(create_app(s)) as c:
            wait_ready(c)
            items = c.get("/api/observations?limit=50").json()["items"]
            oid = items[0]["id"]
            for path in [
                "/api/overview",
                "/api/trends",
                "/api/data-health",
                "/api/metrics",
                "/api/map",
                "/api/clusters",
                "/api/inbox",
                "/api/soundscapes",
                "/api/candidates",
                f"/api/observations/{oid}",
                f"/api/dossier/observation/{oid}",
            ]:
                assert c.get(path).status_code == 200, path
            inbox = c.get("/api/inbox").json()
            assert (
                c.patch(f"/api/inbox/{inbox[0]['id']}", json={"status": "investigating", "note": "x"}).status_code
                == 200
            )
            assert c.post("/api/inbox", json={"title": "Odd trill", "obs_ids": [oid]}).status_code == 201
            assert c.post("/api/feedback", json={"obs_id": oid, "action": "confirm"}).status_code == 200
            r = c.post("/api/robustness", json={"obs_id": oid, "snr_db": 5})
            assert r.status_code == 202, r.text
            assert wait_job(c, r.json()["job"])["status"] == "done"  # result cached in SQLite, not in gold
    finally:
        set_mode(gold, writable=True)
    assert snapshot(gold) == before
