import csv
import shutil
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from PIL import Image

from ooty_data.gold.organiser import Intake
from ooty_data.io import read_json, read_parquet, write_parquet
from ooty_data.silver.run import run_silver


def wav(path, f, seed):
    path.parent.mkdir(parents=True, exist_ok=True)
    t = np.arange(32000 * 3) / 32000
    y = 0.3 * np.sin(2 * np.pi * f * t) * ((t % 0.6) < 0.2) + 0.01 * np.random.default_rng(seed).standard_normal(t.size)
    sf.write(path, y.astype(np.float32), 32000)


def write_csv(path, rows):
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


@pytest.fixture
def org(tmp_path):
    src = tmp_path / "usb"
    meta = []
    for i, (sp, f) in enumerate(
        [
            ("Raorchestes tinniens", 2500),
            ("Raorchestes tinniens", 2600),
            ("Duttaphrynus melanostictus", 1400),
            ("Mystery frog", 3900),
        ]
        * 2
    ):
        name = f"wildlife_audio/{sp}/r{i}.wav"
        wav(src / name, f + i * 37, i)
        meta.append({"file": name, "site": f"S{i % 4}", "timestamp": f"2026-12-1{i % 3}T2{i % 4}:00:00"})
    wav(src / "environmental_noise/rain1.wav", 9000, 99)
    (src / "camera_traps").mkdir()
    labels = []
    for i in range(3):
        Image.new("RGB", (320, 240), (40 + 30 * i, 90, 50)).save(src / f"camera_traps/c{i}.jpg")
        labels.append({"image": f"camera_traps/c{i}.jpg", "species": "Sambar", "camera": f"cam{i % 2}"})
    write_csv(src / "metadata.csv", meta)
    write_csv(src / "labels.csv", labels)
    write_csv(
        src / "species_reference.csv",
        [
            {"scientific_name": "Rusa unicolor", "common_name": "Sambar"},
            {"scientific_name": "Raorchestes tinniens", "common_name": "Tinkling bush frog"},
        ],
    )
    write_csv(src / "acoustic_features.csv", [{"recording_id": "r0", "peak_hz": "2500"}])
    data = tmp_path / "data"
    write_parquet(
        data / "silver" / "registry.parquet",
        [
            {
                "accepted_key": "rao_tin",
                "display_name": "Tinkling bush frog",
                "scientific": "Raorchestes tinniens",
                "gbif_key": 1,
            },
            {
                "accepted_key": "dut_mel",
                "display_name": "Common Asian toad",
                "scientific": "Duttaphrynus melanostictus",
                "gbif_key": 2,
            },
            {"accepted_key": "sam_uni", "display_name": "Sambar", "scientific": "Rusa unicolor", "gbif_key": 3},
        ],
    )
    shutil.copy(Path(__file__).parents[2] / "config" / "organiser_map.example.yaml", tmp_path / "map.yaml")
    return src, data, tmp_path / "map.yaml"


def test_intake_end_to_end(org):
    src, data, mapping = org
    it = Intake(data)
    assert it.copy(src)["files"] == 16
    inv = it.inventory()
    assert inv["wildlife_audio"]["files"]["audio"] == 8 and inv["camera_traps"]["files"]["image"] == 3
    prof = it.profile()
    meta = prof["tables"]["metadata.csv"]
    assert meta["rows"] == 8 and "file" in meta["candidate_keys"]
    assert {c["name"]: c["role"] for c in meta["columns"]}["site"] == "site"
    m = it.map(mapping)
    assert m["manifest_rows"] == 12
    assert m["tables"] == {"species_reference": 2, "acoustic_features": 1, "acoustic_features_joined": 1}
    feats = read_parquet(data / "silver/organiser_acoustic_features.parquet")
    assert feats[0]["media_id"].startswith("aud_")
    rows = {r["item_id"]: r for r in read_parquet(data / "manifests/organiser.parquet")}
    assert rows["wildlife_audio/Mystery frog/r3.wav"]["species_raw"] == "Mystery frog"
    assert rows["environmental_noise/rain1.wav"]["role"] == "noise"
    assert rows["camera_traps/c1.jpg"]["location_id"] == "cam1"

    z = it.split("zero_shot")
    assert z["counts"] == {"organiser_test": 12}
    a = it.split("adapt", frac=0.5, sealed=["Mystery frog"])
    assert a["groups_in_both"] == 0
    rows = read_parquet(data / "manifests/organiser.parquet")
    assert all(r["split"] == "organiser_test" for r in rows if r["species_raw"] == "Mystery frog")
    assert {r["split"] for r in rows} == {"organiser_adapt", "organiser_test"}

    st = read_json(data / "review/intake_stages.json")
    assert st["status"] == "done" and [s["stage"] for s in st["stages"]] == [
        "copy",
        "inventory",
        "profile",
        "map",
        "split",
    ]
    assert it.verify_unchanged()

    rep = run_silver(data, workers=2, verify_hash=True)
    assert rep["validate"]["media"] == 12 and rep["validate"]["quarantined"] == 0
    media = {m["item_id"]: m for m in read_parquet(data / "silver/media.parquet")}
    assert media["camera_traps/c0.jpg"]["species_key"] == "sam_uni"  # via common name
    assert media["wildlife_audio/Mystery frog/r3.wav"]["species_key"] is None


def test_failed_stage_is_reported(tmp_path):
    it = Intake(tmp_path / "data")
    with pytest.raises(NotADirectoryError):
        it.copy(tmp_path / "nope")
    st = read_json(tmp_path / "data/review/intake_stages.json")
    assert st["status"] == "failed" and st["stages"][0]["status"] == "failed"
