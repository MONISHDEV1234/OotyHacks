import io
import json

import numpy as np
import pytest
import soundfile as sf
from PIL import Image

from api import schemas as S
from tests.conftest import wait_job


def wav_bytes(seconds=3.0, sr=32000, freq=2500):
    t = np.arange(int(seconds * sr)) / sr
    y = 0.3 * np.sin(2 * np.pi * freq * t) * ((t % 0.5) < 0.2) + 0.01 * np.random.default_rng(0).standard_normal(t.size)
    buf = io.BytesIO()
    sf.write(buf, y.astype(np.float32), sr, format="WAV")
    return buf.getvalue()


def jpg_bytes(size=(640, 480)):
    buf = io.BytesIO()
    Image.new("RGB", size, (60, 110, 50)).save(buf, "JPEG")
    return buf.getvalue()


def sse_events(client, job, headers=None):
    events = []
    with client.stream("GET", f"/api/analyze/{job}/events", headers=headers or {}) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        cur = {}
        for line in r.iter_lines():
            if line.startswith("id: "):
                cur["id"] = int(line[4:])
            elif line.startswith("data: "):
                cur["data"] = json.loads(line[6:])
            elif line == "" and "data" in cur:
                events.append(cur)
                cur = {}
    return events


def test_analyze_audio_end_to_end(client):
    r = client.post("/api/analyze", files={"file": ("frog_call.wav", wav_bytes(), "audio/wav")})
    assert r.status_code == 202
    job = r.json()["job"]
    events = sse_events(client, job)
    stages = [e["data"]["stage"] for e in events if e["data"]["status"] == "done"]
    assert stages == list(S.STAGES)  # complete and in order
    final = events[-1]["data"]
    assert final["stage"] == "done" and final["observation_id"].startswith("obs_live_")
    obs = client.get(f"/api/observations/{final['observation_id']}").json()
    S.Observation.model_validate(obs)
    assert obs["audio"]["spec_meta"]["px_per_s"] == 100
    assert client.get(obs["audio"]["spectrogram_url"]).status_code == 200
    # replay after the fact, and resume after an event id
    assert [e["id"] for e in sse_events(client, job)] == [e["id"] for e in events]
    later = sse_events(client, job, headers={"Last-Event-ID": str(events[3]["id"])})
    assert later[0]["id"] == events[4]["id"]


def test_analyze_image_and_name_rules(client):
    job = client.post("/api/analyze", files={"file": ("blurry_trap.jpg", jpg_bytes(), "image/jpeg")}).json()["job"]
    j = wait_job(client, job)
    assert j["status"] == "done"
    obs = client.get(f"/api/observations/{j['result_ref']}").json()
    assert obs["fusion"]["bucket"] == "ambiguous" and obs["fusion"]["reason"] == "low_quality"
    rain = client.post("/api/analyze", files={"file": ("rain_only.wav", wav_bytes(), "audio/wav")}).json()["job"]
    assert client.get(f"/api/observations/{wait_job(client, rain)['result_ref']}").json()["fusion"]["bucket"] == "noise"


def test_recording_and_photo_together(client):
    files = [("file", ("trap.jpg", jpg_bytes(), "image/jpeg")), ("file", ("call.wav", wav_bytes(), "audio/wav"))]
    job = client.post("/api/analyze", files=files).json()["job"]
    events = sse_events(client, job)
    assert [e["data"]["stage"] for e in events if e["data"]["status"] == "done"] == list(S.STAGES)
    obs = client.get(f"/api/observations/{events[-1]['data']['observation_id']}").json()
    S.Observation.model_validate(obs)
    assert set(obs["fusion"]["weights"]) == {"audio", "image"}
    assert client.get(obs["audio"]["spectrogram_url"]).status_code == 200
    assert client.get(obs["image"]["url"]).status_code == 200
    two = [("file", ("a.jpg", jpg_bytes(), "image/jpeg")), ("file", ("b.jpg", jpg_bytes(), "image/jpeg"))]
    assert client.post("/api/analyze", files=two).status_code == 422
    assert client.post("/api/analyze", files=[*two, files[1]]).status_code == 422


def test_the_place_and_time_sent_are_used(client):
    site = client.get("/api/overview").json()["sites"][0]["id"]
    form = {"site_id": site, "recorded_at": "2026-03-05T06:10"}  # no zone, as a browser sends it: Indian time
    files = {"file": ("frog_call.wav", wav_bytes(), "audio/wav")}
    job = client.post("/api/analyze", files=files, data=form).json()["job"]
    obs = client.get(f"/api/observations/{wait_job(client, job)['result_ref']}").json()
    assert (obs["site_id"], obs["recorded_at"]) == (site, "2026-03-05T06:10:00+05:30")


def test_upload_rejections(client):
    assert client.post("/api/analyze", files={"file": ("x.wav", b"not audio at all", "audio/wav")}).status_code == 415
    assert client.post("/api/analyze", files={"file": ("x.exe", b"MZ\x90\x00" * 10, "audio/wav")}).status_code == 415
    long = wav_bytes(seconds=61, sr=8000)
    assert client.post("/api/analyze", files={"file": ("long.wav", long, "audio/wav")}).status_code == 422
    short = wav_bytes(seconds=0.3)
    assert client.post("/api/analyze", files={"file": ("s.wav", short, "audio/wav")}).status_code == 422
    broken = b"\xff\xd8\xff" + b"\x00" * 100
    assert client.post("/api/analyze", files={"file": ("b.jpg", broken, "image/jpeg")}).status_code == 422
    big = b"\xff\xd8\xff" + b"\x00" * (11 * 2**20)
    assert client.post("/api/analyze", files={"file": ("big.jpg", big, "image/jpeg")}).status_code == 413
    meta = client.post(
        "/api/analyze", files={"file": ("a.wav", wav_bytes(), "audio/wav")}, data={"lat": "95", "lon": "1"}
    )
    assert meta.status_code == 422
    assert (
        client.post(
            "/api/analyze", files={"file": ("a.wav", wav_bytes(), "audio/wav")}, data={"site_id": "site_nope"}
        ).status_code
        == 422
    )


@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")
def test_decompression_bomb(client):
    buf = io.BytesIO()
    Image.new("L", (9000, 5000)).save(buf, "PNG")  # 45 MP > 40 MP limit
    assert client.post("/api/analyze", files={"file": ("bomb.png", buf.getvalue(), "image/png")}).status_code == 422


def test_unknown_job(client):
    assert client.get("/api/jobs/job_nope").status_code == 404
    assert client.get("/api/analyze/job_nope/events").status_code == 404


def test_discovery_round_trip(client):
    c = client.get("/api/clusters").json()[0]
    members = client.get(f"/api/clusters/{c['id']}").json()["members"]
    pos = [m["id"] for m in members[:4]]
    r = client.post("/api/discovery/probes", json={"name": "Trill A", "positive_ids": pos})
    assert r.status_code == 202
    probe_id = r.json()["probe_id"]
    assert wait_job(client, r.json()["job"])["status"] == "done"
    d = client.get(f"/api/discovery/probes/{probe_id}").json()
    S.ProbeDetail.model_validate(d)
    assert d["status"] == "done" and len(d["detections"]) >= len(pos)
    assert {x["obs"]["id"] for x in d["detections"]} >= set(pos)
    reg = client.post(f"/api/discovery/probes/{probe_id}/register")
    j = wait_job(client, reg.json()["job"])
    assert j["status"] == "done" and j["result_ref"].startswith("new_")
    assert client.post("/api/discovery/probes", json={"name": "x", "positive_ids": pos[:2]}).status_code == 422
    assert client.post("/api/discovery/probes", json={"name": "x", "positive_ids": ["a", "b", "c"]}).status_code == 422


def test_robustness_drop_modality(client):
    both = next(
        x
        for x in client.get("/api/observations?modality=image&limit=200").json()["items"]
        if x["modalities"]["audio"]["present"]
    )
    r = client.post("/api/robustness", json={"obs_id": both["id"], "drop": ["image"]})
    assert r.status_code == 202
    j = wait_job(client, r.json()["job"])
    res = client.get(f"/api/robustness/results/{j['result_ref']}").json()
    S.RobustnessResult.model_validate(res)
    assert res["observation"]["image"]["present"] is False
    assert res["observation"]["fusion"]["weights"]["image"] == 0
    assert res["baseline"]["fusion"]["weights"]["image"] > 0
    assert client.post("/api/robustness", json={"obs_id": both["id"], "snr_db": 7}).status_code == 422


def test_media_safety(client):
    for bad in ["../state.sqlite", "..%2fstate.sqlite", "%2e%2e/state.sqlite", ".hidden", "spec/../../state.sqlite"]:
        assert client.get(f"/media/{bad}").status_code == 404, bad


def test_place_check_withdraws_name(client, monkeypatch):
    """A name given far from every wild record (ooty_place): ambiguous, range_anomaly flag, said in plain words."""
    from ooty_models_stub import ObservationResult, StubModels

    seen, run = {}, StubModels.analyze

    def far(self, path, meta):
        seen.update(lat=meta.get("lat"), lon=meta.get("lon"))
        for ev in run(self, path, meta):
            if isinstance(ev, ObservationResult) and ev.row["bucket"] == "known":
                top = ev.row["fused_top"]
                ev.row.update(
                    bucket="ambiguous",
                    reason="conflict",
                    place_flag="range_anomaly",
                    place_km=13970,
                    prediction_set=[t["species_key"] for t in top[:2]],
                )
            yield ev

    monkeypatch.setattr(StubModels, "analyze", far)
    files = {"file": ("frog_call.wav", wav_bytes(), "audio/wav")}
    job = client.post("/api/analyze", files=files, data={"lat": "-15.8", "lon": "-47.9"}).json()["job"]
    obs = client.get(f"/api/observations/{wait_job(client, job)['result_ref']}").json()
    S.Observation.model_validate(obs)
    assert seen == {"lat": -15.8, "lon": -47.9}  # the uploader's location reaches the model
    assert obs["fusion"]["bucket"] == "ambiguous" and "range_anomaly" in obs["ecology"]["flags"]
    assert "does not fit the place" in obs["explanation"]["en"] and "13970 km" in obs["explanation"]["en"]
    assert "flag only" not in obs["explanation"]["en"]  # here the check did change the answer


def test_place_check_covers_a_pair(client, monkeypatch):
    """Sound and photo sent together: the location check runs on the name they give together."""
    from ooty_models_stub import StubModels

    asked = []

    def far(self, row, meta, kinds):
        asked.append((row["bucket"], meta["lat"], meta["lon"], kinds))
        row.update(
            bucket="ambiguous",
            reason="conflict",
            place_flag="range_anomaly",
            place_km=13970,
            prediction_set=[t["species_key"] for t in row["fused_top"][:2]],
        )

    monkeypatch.setattr(StubModels, "place_check", far, raising=False)
    files = [
        ("file", ("frog_call.wav", wav_bytes(), "audio/wav")),
        ("file", ("frog.jpg", jpg_bytes(), "image/jpeg")),
    ]
    job = client.post("/api/analyze", files=files, data={"lat": "-15.8", "lon": "-47.9"}).json()["job"]
    obs = client.get(f"/api/observations/{wait_job(client, job)['result_ref']}").json()
    S.Observation.model_validate(obs)
    assert len(asked) == 1 and asked[0][1:] == (-15.8, -47.9, ("audio", "image"))
    assert obs["fusion"]["bucket"] == "ambiguous" and "range_anomaly" in obs["ecology"]["flags"]


def test_chosen_site_is_the_location_for_the_place_check(client, monkeypatch):
    from ooty_models_stub import StubModels

    seen, run = {}, StubModels.analyze

    def spy(self, path, meta):
        seen.update(lat=meta["lat"], lon=meta["lon"])
        yield from run(self, path, meta)

    monkeypatch.setattr(StubModels, "analyze", spy)
    site = client.get("/api/overview").json()["sites"][0]
    files = {"file": ("frog_call.wav", wav_bytes(), "audio/wav")}
    job = client.post("/api/analyze", files=files, data={"site_id": site["id"], "lat": "", "lon": ""}).json()["job"]
    wait_job(client, job)
    assert seen == {"lat": site["lat"], "lon": site["lon"]}
    job = client.post("/api/analyze", files=files, data={"site_id": "", "lat": "", "lon": ""}).json()["job"]
    wait_job(client, job)
    assert seen == {"lat": None, "lon": None}  # nothing given: no check


def test_a_species_missing_from_the_store_keeps_its_name(client, monkeypatch):
    """Real models on the sample data (make api-real): the sample data does not list the models' own species."""
    from ooty_models_stub import ObservationResult, StubModels

    run = StubModels.analyze

    def tahr(self, path, meta):
        for ev in run(self, path, meta):
            if isinstance(ev, ObservationResult):
                top = [{"species_key": "nilgiri_tahr", "p": 0.99}]
                ev.row.update(bucket="known", reason="confident", fused_top=top, prediction_set=["nilgiri_tahr"])
            yield ev

    monkeypatch.setattr(StubModels, "analyze", tahr)
    files = {"file": ("trap.jpg", jpg_bytes(), "image/jpeg")}
    job = client.post("/api/analyze", files=files, data={"lat": "11.4", "lon": "76.7"}).json()["job"]
    obs = client.get(f"/api/observations/{wait_job(client, job)['result_ref']}").json()
    assert obs["fusion"]["top"][0]["species"]["common"] == "Nilgiri tahr"


@pytest.mark.parametrize(("kind", "said"), [("chainsaw", "It is possibly a chainsaw."), ("other", None), (None, None)])
def test_the_kind_of_noise_is_said_with_care(client, monkeypatch, kind, said):
    from ooty_models_stub import ObservationResult, StubModels

    run = StubModels.analyze

    def noisy(self, path, meta):
        for ev in run(self, path, meta):
            if isinstance(ev, ObservationResult):
                ev.row["noise_class"] = kind
            yield ev

    monkeypatch.setattr(StubModels, "analyze", noisy)
    job = client.post("/api/analyze", files={"file": ("rain_only.wav", wav_bytes(), "audio/wav")}).json()["job"]
    obs = client.get(f"/api/observations/{wait_job(client, job)['result_ref']}").json()
    assert obs["fusion"]["bucket"] == "noise"
    text = obs["explanation"]["en"]
    assert said in text if said else "possibly" not in text
