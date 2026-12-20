from api import schemas as S


def test_health(client):
    h = client.get("/api/health").json()
    S.Health.model_validate(h)
    assert h["store"] == "fixtures" and h["models"] == "stub" and h["models_ready"]


def test_every_get_validates(client):
    for path, model in [
        ("/api/overview", S.Overview),
        ("/api/trends", S.Trends),
        ("/api/data-health", S.DataHealth),
        ("/api/metrics", S.Metrics),
        ("/api/map", S.MapPoints),
    ]:
        r = client.get(path)
        assert r.status_code == 200, path
        model.model_validate(r.json())
    for c in client.get("/api/clusters").json():
        S.Cluster.model_validate(c)
    for i in client.get("/api/inbox").json():
        S.InboxItem.model_validate(i)
    for s in client.get("/api/soundscapes").json():
        S.Soundscape.model_validate(s)


def test_metrics_lambda_alias(client):
    m = client.get("/api/metrics").json()
    assert "lambda" in m and "lambda_" not in m


def test_paging_no_gaps_or_duplicates(client):
    for sort in ("time", "priority", "confidence"):
        seen, cur = [], None
        while True:
            url = f"/api/observations?sort={sort}&limit=17" + (f"&cursor={cur}" if cur else "")
            page = client.get(url).json()
            seen += [x["id"] for x in page["items"]]
            cur = page["next_cursor"]
            if not cur:
                break
        assert len(seen) == len(set(seen)) == page["total"], sort


def test_filters(client):
    for b in ("known", "unfamiliar", "ambiguous", "noise"):
        items = client.get(f"/api/observations?bucket={b}&limit=200").json()["items"]
        assert all(x["bucket"] == b for x in items)
    img = client.get("/api/observations?modality=image&limit=200").json()["items"]
    assert img and all(x["modalities"]["image"]["present"] for x in img)
    noimg = client.get("/api/observations?missing=image&limit=200").json()["items"]
    assert noimg and all(not x["modalities"]["image"]["present"] for x in noimg)
    hi = client.get("/api/observations?conf_min=0.9&limit=200").json()["items"]
    assert all(x["p"] >= 0.9 for x in hi)


def test_no_forced_species_name(client):
    """RULES § 1.1: unfamiliar and ambiguous summaries never carry a headline species."""
    for b in ("unfamiliar", "ambiguous"):
        for x in client.get(f"/api/observations?bucket={b}&limit=200").json()["items"]:
            assert "headline_species" not in x


def test_detail_and_404(client):
    first = client.get("/api/observations?limit=1").json()["items"][0]["id"]
    S.Observation.model_validate(client.get(f"/api/observations/{first}").json())
    r = client.get("/api/observations/obs_nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert client.get("/api/clusters/clu_nope").status_code == 404


def test_validation_errors(client):
    assert client.get("/api/observations?foo=1").json()["error"]["code"] == "validation_error"
    assert client.get("/api/observations?limit=999").status_code == 422
    assert client.get("/api/observations?bucket=weird").status_code == 422
    assert client.get("/api/observations?cursor=%%%").status_code == 400


def test_etag_304(client):
    r = client.get("/api/clusters")
    etag = r.headers["etag"]
    assert client.get("/api/clusters", headers={"If-None-Match": etag}).status_code == 304


def test_cluster_detail_members(client):
    c = client.get("/api/clusters").json()[0]
    d = client.get(f"/api/clusters/{c['id']}").json()
    assert len(d["members"]) == d["size"]


def test_ecology_never_changes_bucket(client):
    """RULES § 1.5: flagged items keep their fused bucket (flags only)."""
    for x in client.get("/api/trends").json()["anomalies"]:
        obs = client.get(f"/api/observations/{x['id']}").json()
        assert obs["ecology"]["flags"] and obs["fusion"]["bucket"] == x["bucket"]


def test_unknown_api_path_and_spa(client):
    assert client.get("/api/nope").status_code == 404
    assert client.get("/some/page").status_code == 404  # no web build in tests


def test_intake_progress_is_shown(client):
    import json

    s = client.app.state.settings
    p = s.path(s.paths.intake_status)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(
            {
                "status": "running",
                "stage": "profile",
                "started_at": "2026-12-20T12:01:00+05:30",
                "stages": [
                    {"stage": "copy", "status": "done", "seconds": 41.2},
                    {"stage": "profile", "status": "running"},
                ],
            }
        )
    )
    try:
        assert client.get("/api/overview").json()["intake"] == {
            "status": "running",
            "stage": "profile",
            "started_at": "2026-12-20T12:01:00+05:30",
        }
        stages = client.get("/api/data-health").json()["intake_stages"]
        assert stages[0] == {"stage": "copy", "status": "done", "seconds": 41.2}
    finally:
        p.unlink()


def test_map_is_cached_per_gold_version(client):
    a = client.get("/api/map")
    b = client.get("/api/map")
    assert a.status_code == b.status_code == 200 and a.headers["etag"] == b.headers["etag"]
    assert a.content == b.content
    assert client.get("/api/map", headers={"If-None-Match": a.headers["etag"]}).status_code == 304
    cache = client.app.state.body_cache
    assert cache["_version"] == client.app.state.store.version() and "map" in cache
