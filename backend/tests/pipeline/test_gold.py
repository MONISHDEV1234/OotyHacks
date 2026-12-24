import json
import shutil

import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from api import schemas as S
from api.main import create_app, reload_if_changed
from ooty_data.gold.build import build_gold
from ooty_data.gold.validate import ExportRejected, validate_export
from ooty_data.io import read_json, sha256_file, write_json
from ooty_models_stub.export import export
from tests.conftest import make_settings, wait_ready


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("gold") / "data"
    export(root, seed=7, n_obs=40, n_background=120)
    man = build_gold(root, render=True, workers=2)
    return root, man


def test_build_counts_and_media(built):
    root, man = built
    assert man["row_counts"]["observations"] == 40 and man["split_hash"] == "stub"
    obs = pq.read_table(root / "gold/app/observations.parquet").to_pylist()
    first = json.loads(obs[0]["obs_json"])
    url = (first.get("audio") or first.get("image"))["spectrogram_url" if "audio" in first else "url"]
    assert (root / "media" / url.removeprefix("/media/")).exists()
    assert [r["recorded_at"] for r in obs] == sorted(r["recorded_at"] for r in obs)  # sorted for cheap scans


def test_validate_rejects(built, tmp_path):
    root, _ = built
    ml = tmp_path / "ml"
    shutil.copytree(root / "gold/ml", ml)
    with pytest.raises(ExportRejected, match="different splits"):
        validate_export(ml, "other-hash")
    (ml / "metrics.json").write_text("{}")
    with pytest.raises(ExportRejected, match="sha256 mismatch"):
        validate_export(ml, None)
    shutil.rmtree(ml)
    shutil.copytree(root / "gold/ml", ml)
    t = pq.read_table(ml / "results.parquet").to_pylist()
    t[0]["conflict"] = 1.7
    import pyarrow as pa

    pq.write_table(pa.Table.from_pylist(t), ml / "results.parquet")
    reg = read_json(ml / "registry.json")
    reg["files"]["results.parquet"] = sha256_file(ml / "results.parquet")
    write_json(ml / "registry.json", reg)
    with pytest.raises(ExportRejected, match="outside"):
        validate_export(ml, None)


@pytest.fixture(scope="module")
def gold_client(built, tmp_path_factory):
    root, _ = built
    tmp = tmp_path_factory.mktemp("goldapi")
    s = make_settings(tmp, api_mode="gold")
    s.paths.gold_app, s.paths.media = root / "gold/app", root / "media"
    with TestClient(create_app(s)) as c:
        wait_ready(c)
        yield c


def test_gold_mode_endpoints(gold_client):
    c = gold_client
    assert c.get("/api/health").json()["store"] == "gold"
    for path, model in [
        ("/api/overview", S.Overview),
        ("/api/trends", S.Trends),
        ("/api/data-health", S.DataHealth),
        ("/api/metrics", S.Metrics),
        ("/api/map", S.MapPoints),
    ]:
        model.model_validate(c.get(path).json())
    seen, cur = [], None
    while True:
        page = c.get("/api/observations?sort=priority&limit=7" + (f"&cursor={cur}" if cur else "")).json()
        seen += [x["id"] for x in page["items"]]
        cur = page["next_cursor"]
        if not cur:
            break
    assert len(seen) == len(set(seen)) == 40
    # part of an id finds it ("_" is a wildcard in LIKE unless escaped)
    assert seen[0] in [x["id"] for x in c.get(f"/api/observations?q={seen[0][:-1]}&limit=200").json()["items"]]
    obs = c.get(f"/api/observations/{seen[0]}").json()
    S.Observation.model_validate(obs)
    media = obs.get("audio") or obs.get("image")
    assert c.get(media.get("spectrogram_url") or media["url"]).status_code == 200
    for x in c.get("/api/observations?bucket=unfamiliar&limit=200").json()["items"]:
        assert "headline_species" not in x
    cl = c.get("/api/clusters").json()
    if cl:
        assert len(c.get(f"/api/clusters/{cl[0]['id']}").json()["members"]) == cl[0]["size"]


def test_hot_reload(gold_client, built):
    root, _ = built
    app = gold_client.app
    old = app.state.store.version()
    man = root / "gold/app/manifest.json"
    man.write_text(man.read_text())  # new mtime, same content
    import os
    import time

    os.utime(man, (time.time() + 5, time.time() + 5))
    assert reload_if_changed(app) and app.state.store.version() != old
    assert gold_client.get("/api/health").json()["ml_export"] == "ok"


def test_adaption_quality_is_a_share(tmp_path):
    from ooty_data.gold.data_health import _share, build_data_health

    assert [_share(v) for v in (0.61, 61, "84", 140, -3)] == [0.61, 0.61, 0.84, 1.0, 0.0]
    ad = tmp_path / "bronze" / "adaption"
    ad.mkdir(parents=True)
    (ad / "adaptive_report.json").write_text('{"before": 61, "after": 84, "metric": "quality"}')
    q = build_data_health(tmp_path)["adaption_quality"]
    assert (q["before"], q["after"]) == (0.61, 0.84)
