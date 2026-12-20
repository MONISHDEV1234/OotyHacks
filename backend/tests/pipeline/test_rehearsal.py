"""End to end on real-shaped data: bronze manifests + GBIF/DEM/IUCN → silver → rehearsal export → gold → API."""

import csv

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from api import schemas as S
from api.main import create_app
from ooty_data.gold.build import build_gold
from ooty_data.io import read_json, read_parquet, sha256_file, write_parquet
from ooty_data.silver.run import run_silver
from ooty_models_stub.rehearse import rehearse
from tests.conftest import make_settings, wait_job, wait_ready

SR = 32000
S1 = (11.4100, 76.7000)  # Ooty
S2 = (11.3500, 76.8000)
GRID = (11.4520, 76.6510)  # coordinates but no site id → grid site


def tone_clip(seed: int, seconds=3.0):
    r = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    f = 900 + 431 * seed
    y = 0.3 * np.sin(2 * np.pi * f * t) * ((t * (2 + seed % 5)) % 1 < 0.3) + 0.01 * r.standard_normal(t.size)
    return y.astype(np.float32)


def rain_clip(seed: int, seconds=3.0):
    r = np.random.default_rng(100 + seed)
    return (0.2 * np.diff(np.concatenate([[0], r.standard_normal(int(seconds * SR))]))).astype(np.float32)


def frame(seed: int, empty=False):
    r = np.random.default_rng(seed)
    img = Image.fromarray((r.random((30, 40, 3)) * 200).astype(np.uint8)).resize((640, 480))
    if not empty:
        ImageDraw.Draw(img).ellipse([200 + 9 * seed % 100, 180, 420, 360], fill=(90 + seed % 50, 60, 40))
    return img


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    repo = tmp_path_factory.mktemp("repo")
    data = repo / "data"
    b = data / "bronze" / "field"
    b.mkdir(parents=True)
    rows = []
    n = 0

    def add(
        kind,
        name,
        payload,
        species=None,
        key=None,
        gbif=None,
        role="known",
        split="train",
        site="S1",
        where=S1,
        ts="2026-12-01T21:00:00+05:30",
        device=None,
        source="field",
    ):
        nonlocal n
        n += 1
        p = b / name
        if kind == "audio":
            sf.write(p, payload, SR, subtype="PCM_16")
        else:
            payload.save(p, "JPEG", quality=90)
        rows.append(
            {
                "source": source,
                "item_id": name,
                "role": role,
                "split": split,
                "species_raw": species,
                "species_key": key,
                "scientific_name": species,
                "gbif_key": gbif,
                "url": "x",
                "local_path": f"data/bronze/field/{name}",
                "bytes": p.stat().st_size,
                "sha256": sha256_file(p),
                "content_type": "audio/wav" if kind == "audio" else "image/jpeg",
                "licence": "CC-BY-4.0",
                "attribution": "test recordist",
                "recorded_at": ts,
                "lat": where[0] if where else None,
                "lon": where[1] if where else None,
                "location_id": site,
                "device_id": device,
                "group_id": site,
                "retrieved_at": "x",
                "status": "ok",
                "extractor_version": "t",
            }
        )

    sp_a = ("Raorchestes tinniens", "rao_tin", 101)
    sp_b = ("Duttaphrynus melanostictus", "dut_mel", 102)
    sp_c = ("Nyctibatrachus major", "nyc_maj", 103)  # labelled, never trained → unfamiliar
    sp_d = ("Rusa unicolor", "rus_uni", 104)
    sp_e = ("Paradoxurus jerdoni", "par_jer", 105)  # image unknown
    seed = 0
    for sp in (sp_a, sp_b):
        for i in range(3):
            seed += 1
            add("audio", f"{sp[1]}_train{i}.wav", tone_clip(seed), *sp, site="S2", where=S2)
        for i in range(2):
            seed += 1
            add(
                "audio",
                f"{sp[1]}_test{i}.wav",
                tone_clip(seed),
                *sp,
                split="test",
                ts=f"2026-12-0{i + 2}T21:0{i}:00+05:30",
            )
    for i in range(3):
        seed += 1
        add(
            "audio",
            f"{sp_c[1]}_{i}.wav",
            tone_clip(seed),
            *sp_c,
            role="val_unknown",
            split="val",
            ts=f"2026-12-0{i + 1}T22:00:00+05:30",
        )
    for i in range(2):
        add("audio", f"rain{i}.wav", rain_clip(i), role="noise", split="test", ts=f"2026-12-03T23:0{i}:00+05:30")
    seed += 1
    add("audio", "unlabelled.wav", tone_clip(seed), role="aux", split="test", site=None, where=GRID)
    seed += 1
    add("audio", "nowhere.wav", tone_clip(seed), role="aux", split="test", site=None, where=None)
    for i in range(2):
        add("image", f"{sp_d[1]}_train{i}.jpg", frame(10 + i), *sp_d, site="S2", where=S2)
    # a camera burst at S1 at the same time as rao_tin_test0 → one paired audio + image observation
    add("image", "burst0.jpg", frame(20), *sp_d, split="test", ts="2026-12-02T21:00:02+05:30", device="cam1")
    add("image", "burst1.jpg", frame(21), *sp_d, split="test", ts="2026-12-02T21:00:06+05:30", device="cam1")
    for i in range(3):
        add(
            "image",
            f"{sp_e[1]}_{i}.jpg",
            frame(30 + i),
            *sp_e,
            role="test_unknown",
            split="test",
            ts=f"2026-12-0{i + 1}T03:00:00+05:30",
        )
    add("image", "empty.jpg", frame(40, empty=True), role="noise", split="test", ts="2026-12-04T02:00:00+05:30")
    write_parquet(data / "manifests" / "field.parquet", rows)

    # GBIF (D3): tab-separated, text, messy on purpose
    g = data / "bronze" / "gbif" / "0001" / "0001.csv"
    g.parent.mkdir(parents=True)
    cols = [
        "gbifID",
        "kingdom",
        "class",
        "family",
        "genus",
        "species",
        "speciesKey",
        "decimalLatitude",
        "decimalLongitude",
        "coordinateUncertaintyInMeters",
        "eventDate",
        "month",
        "recordedBy",
    ]
    grows = []
    rng = np.random.default_rng(7)
    for i in range(60):  # rao_tin around Ooty, elevations from the DEM below
        grows.append(
            [
                i,
                "Animalia",
                "Amphibia",
                "Rhacophoridae",
                "Raorchestes",
                sp_a[0],
                101,
                f"{S1[0] + rng.uniform(-0.02, 0.02):.4f}",
                f"{S1[1] + rng.uniform(-0.02, 0.02):.4f}",
                "100" if i % 4 else "",
                f"2025-{1 + i % 6:02d}-01",
                str(1 + i % 6),
                f"obs{i % 5}",
            ]
        )
    for i in range(8):  # a regional species we have no media for
        grows.append(
            [
                100 + i,
                "Animalia",
                "Mammalia",
                "Bovidae",
                "Nilgiritragus",
                "Nilgiritragus hylocrius",
                200,
                f"{S2[0]:.4f}",
                f"{S2[1]:.4f}",
                "50",
                f"2025-03-{i + 1:02d}",
                "3",
                "x",
            ]
        )
    grows.append([900, "Animalia", "Amphibia", "Bufonidae", "Duttaphrynus", "", "", "11.4", "76.7", "", "", "", ""])
    grows.append(
        [901, "Animalia", "Amphibia", "Bufonidae", "Duttaphrynus", sp_b[0], 102, "abc", "76.7", "", "", "", ""]
    )
    grows.append(grows[1][:])  # exact duplicate record
    grows[-1][0] = 902
    with g.open("w", newline="") as f:
        w = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NONE, escapechar="\\")
        w.writerow(cols)
        w.writerows(grows)
    # DEM (D7): 0.001° grid around both sites + the grid site
    dem = []
    for (la, lo), base in ((S1, 2236.0), (S2, 1100.0), (GRID, 2100.0)):
        for i in range(-25, 26):
            for j in range(-25, 26):
                dem.append(
                    {"lat_r": round(la + i / 1000, 3), "lon_r": round(lo + j / 1000, 3), "elevation_m": base + 2 * i}
                )
    write_parquet(data / "bronze" / "dem" / "elevation.parquet", dem)
    write_parquet(
        data / "bronze" / "iucn" / "categories.parquet",
        [
            {"gbif_key": 101, "scientific_name": sp_a[0], "code": "EN", "category": "ENDANGERED"},
            {"gbif_key": 200, "scientific_name": "Nilgiritragus hylocrius", "code": "EN", "category": "x"},
        ],
    )
    (repo / "backend" / "config").mkdir(parents=True)
    (repo / "backend" / "config" / "splits.yaml").write_text("endemics:\n  - Raorchestes tinniens\n")

    silver_report = run_silver(data, workers=2)
    rh = rehearse(data)
    man = build_gold(data, render=True, workers=2)
    return data, silver_report, rh, man, len(grows)


def test_registry_sites_nearby_from_real_inputs(pipeline):
    data, rep, *_ = pipeline
    reg = {r["accepted_key"]: r for r in read_parquet(data / "silver/registry.parquet")}
    a = reg["rao_tin"]
    assert a["gbif_records_box"] == 61 and a["iucn_code"] == "EN" and a["endemic_wg"] and a["in_training"]
    assert a["elev_n"] == 46 and 2180 <= a["elev_min_m"] < a["elev_max_m"] <= 2290  # uncertainty ≤ 1 km only
    assert a["month_records"][:6] == [10, 11, 10, 10, 10, 10] and a["month_records"][6:] == [0] * 6
    assert not reg["nyc_maj"]["in_training"] and reg["nyc_maj"]["iucn_code"] == "NE"
    tahr = reg["gbif_200"]
    assert tahr["source"] == "gbif" and not tahr["in_training"] and tahr["class"] == "Mammalia"
    sites = {s["id"]: s for s in read_parquet(data / "silver/sites.parquet")}
    assert sites["S1"]["elevation_m"] == 2236.0 and sites["S2"]["elevation_m"] == 1100.0
    grid = [s for s in sites if s.startswith("grid_")]
    assert len(grid) == 1 and rep["context"]["sites"]["unplaceable_media"] == 1
    near = {(r["species_key"], r["site_id"]): r["records"] for r in read_parquet(data / "silver/nearby.parquet")}
    assert near[("rao_tin", "S1")] >= 55 and ("rao_tin", "S2") not in near
    g = rep["context"]["gbif"]
    assert g["rows"] == pipeline[4] and g["bad_coordinates"] == 1 and g["missing_species_key"] == 1
    assert g["exact_duplicates"] == 1


def test_rehearsal_export_is_valid_and_honest(pipeline):
    data, _, rh, man, _ = pipeline
    reg = read_json(data / "gold/ml/registry.json")
    assert "labels, not a model" in next(iter(reg["models"].values()))
    m = read_json(data / "gold/ml/metrics.json")  # measured on this export (RULES § 1.8), never the stub's constants
    assert m["robustness"] == [] and m["ablations"] == [] and m["known"]["macro_f1"] != 0.81
    assert m["open_set"]["auroc_near"] == m["open_set"]["auroc_far"] and 0 <= m["discovery"]["ami"] <= 1
    assert rh["multimodal"] == 1 and {"known", "unfamiliar", "noise"} <= set(rh["by_bucket"])
    assert man["data_health"] == "pipeline" and man["dropped_unplaceable"] == 0
    results = read_parquet(data / "gold/ml/results.parquet")
    assert not any(r["obs_id"] for r in results if any("train" in m for m in r["media_ids"]))
    media = {m["media_id"]: m for m in read_parquet(data / "silver/media.parquet")}
    names = {media[mid]["item_id"] for r in results for mid in r["media_ids"]}
    assert "nowhere.wav" not in names and "burst1.jpg" not in names  # unplaceable; second frame of the burst


def test_api_on_rehearsed_gold(pipeline, tmp_path):
    data, rep, *_ = pipeline
    s = make_settings(tmp_path, api_mode="gold")
    s.paths.gold_app, s.paths.gold_ml, s.paths.media = data / "gold/app", data / "gold/ml", data / "media"
    with TestClient(create_app(s)) as c:
        wait_ready(c)
        for path, model in [
            ("/api/overview", S.Overview),
            ("/api/data-health", S.DataHealth),
            ("/api/trends", S.Trends),
            ("/api/metrics", S.Metrics),
            ("/api/map", S.MapPoints),
        ]:
            model.model_validate(c.get(path).json())
        dh = {x["id"]: x for x in c.get("/api/data-health").json()["sources"]}
        q = read_parquet(data / "silver/quarantine.parquet")
        assert dh["field"]["quarantined"] == len(q) == 0
        assert dh["field"]["files"] == 25 and dh["field"]["licence"] == "CC-BY-4.0"
        assert dh["gbif"]["rows"] == rep["context"]["gbif"]["rows"] and dh["gbif"]["quarantined"] == 1
        assert dh["dem"]["missing_pct"] == 0.0 and dh["iucn"]["rows"] >= 5
        items = c.get("/api/observations?limit=200").json()["items"]
        paired = [x for x in items if x["modalities"]["audio"]["present"] and x["modalities"]["image"]["present"]]
        assert len(paired) == 1
        for x in items:
            obs = c.get(f"/api/observations/{x['id']}").json()
            S.Observation.model_validate(obs)
            assert obs["ecology"]["elevation_m"] in (2236.0, 1100.0) or obs["site_id"].startswith("grid_")
        # the ecology record comes from the real GBIF/DEM tables: rao_tin at S1 (Ooty, 2236 m, inside its range)
        known = [
            x
            for x in items
            if x["bucket"] == "known"
            and (x.get("headline_species") or {}).get("key") == "rao_tin"
            and x["site_id"] == "S1"
        ]
        assert known, "the rao_tin test clips at S1 should come out Known"
        eco = c.get(f"/api/observations/{known[0]['id']}").json()["ecology"]
        assert eco["nearby_records"] >= 55 and eco["elevation_m"] == 2236.0
        lo, hi = eco["species_elev_range_m"]
        assert lo <= 2236.0 <= hi and "range_anomaly" not in eco["flags"]
        assert c.get("/api/pulse?site=S1").json()[0]["richness_known"] >= 1
        assert c.get(f"/api/dossier/observation/{items[0]['id']}").status_code == 200
        # Robustness Lab on rehearsed gold: drowning the call in rain must not make it more confident
        r = c.post("/api/robustness", json={"obs_id": known[0]["id"], "snr_db": 0})
        assert r.status_code == 202, r.text
        j = wait_job(c, r.json()["job"])
        assert j["status"] == "done"
        res = S.RobustnessResult.model_validate(c.get(f"/api/robustness/results/{j['result_ref']}").json())
        assert res.baseline.id == res.observation.id == known[0]["id"]
        assert res.observation.audio.quality <= res.baseline.audio.quality
