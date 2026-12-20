def test_inbox_patch_persists(client):
    item = client.get("/api/inbox").json()[0]
    r = client.patch(f"/api/inbox/{item['id']}", json={"status": "investigating", "note": "check tonight"})
    assert r.status_code == 200 and r.json()["status"] == "investigating"
    again = next(i for i in client.get("/api/inbox").json() if i["id"] == item["id"])
    assert again["status"] == "investigating" and again["note"] == "check tonight"


def test_review_overlay_on_observation(client):
    obs = next(i for i in client.get("/api/inbox").json() if i["kind"] == "observation")
    client.patch(f"/api/inbox/{obs['id']}", json={"status": "candidate_new"})
    assert client.get(f"/api/observations/{obs['id']}").json()["review"]["status"] == "candidate_new"


def test_artefact_moves_to_end(client):
    first = client.get("/api/inbox").json()[0]
    client.patch(f"/api/inbox/{first['id']}", json={"status": "artefact"})
    assert client.get("/api/inbox").json()[-1]["id"] == first["id"]


def test_inbox_validation(client):
    item = client.get("/api/inbox").json()[1]
    assert client.patch(f"/api/inbox/{item['id']}", json={"status": "bogus"}).status_code == 422
    assert client.patch(f"/api/inbox/{item['id']}", json={"note": "x" * 2001}).status_code == 422
    assert client.patch(f"/api/inbox/{item['id']}", json={}).status_code == 422
    assert client.patch("/api/inbox/nope", json={"status": "new"}).status_code == 404


def test_manual_item(client):
    ids = [x["id"] for x in client.get("/api/observations?limit=5").json()["items"]]
    r = client.post("/api/inbox", json={"title": "Odd trill", "obs_ids": ids})
    assert r.status_code == 201 and r.json()["id"].startswith("man_")
    assert client.post("/api/inbox", json={"title": "x", "obs_ids": ["obs_nope"]}).status_code == 422


def test_feedback(client):
    oid = client.get("/api/observations?limit=1").json()["items"][0]["id"]
    assert client.post("/api/feedback", json={"obs_id": oid, "action": "confirm"}).json() == {"accepted": True}
    assert client.post("/api/feedback", json={"obs_id": oid, "action": "relabel"}).status_code == 422
    assert (
        client.post("/api/feedback", json={"obs_id": oid, "action": "relabel", "species_key": "zzz"}).status_code == 422
    )
    assert client.post("/api/feedback", json={"obs_id": "obs_nope", "action": "noise"}).status_code == 404
