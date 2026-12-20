import numpy as np
import pytest
import soundfile as sf
from PIL import Image, ImageDraw

from ooty_data.io import read_parquet, sha256_file, write_parquet
from ooty_data.silver.events import build_events
from ooty_data.silver.run import run_silver

SR = 32000


def call(seed, shift=0.0, seconds=8.0):
    r = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    y = np.zeros_like(t)
    for k, t0 in enumerate(np.arange(0.3, seconds - 0.5, 0.7)):
        f = 1500 + 900 * ((seed * 7 + k * 3) % 5)
        m = (t >= t0 + shift) & (t < t0 + shift + 0.25)
        y[m] += 0.4 * np.sin(2 * np.pi * f * t[m])
    return (y + 0.01 * r.standard_normal(t.size)).astype(np.float32)


def picture(seed):
    r = np.random.default_rng(seed)
    img = Image.fromarray((r.random((48, 64, 3)) * 255).astype(np.uint8)).resize((640, 480))
    d = ImageDraw.Draw(img)
    d.ellipse([100 + seed * 20, 150, 400, 380], fill=(110, 80, 40))
    return img


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    repo = tmp_path_factory.mktemp("repo")
    data = repo / "data"
    b = data / "bronze" / "t"
    b.mkdir(parents=True)
    files = {}

    def wav(name, y):
        sf.write(b / name, y, SR, subtype="PCM_16")
        files[name] = b / name

    def jpg(name, img, q=90):
        img.save(b / name, "JPEG", quality=q)
        files[name] = b / name

    wav("a1.wav", call(1))
    (b / "a1_copy.wav").write_bytes((b / "a1.wav").read_bytes())
    files["a1_copy.wav"] = b / "a1_copy.wav"
    wav("a2_shift.wav", call(1, shift=0.0) * 0.9 + 0.005)
    wav("a3.wav", call(3))
    jpg("i1.jpg", picture(1))
    jpg("i1_reenc.jpg", picture(1), q=60)
    jpg("i2.jpg", picture(9))
    (b / "corrupt.wav").write_bytes(b"RIFF\x00\x00\x00\x00WAVEjunkjunkjunk")
    files["corrupt.wav"] = b / "corrupt.wav"
    jpg("nolic.jpg", picture(4))

    def row(name, item, ct, label=None, ts="2026-12-01T21:00:00+05:30", device=None, **kw):
        p = files.get(name)
        r = {
            "source": "t",
            "item_id": item,
            "role": "known",
            "split": "train",
            "species_raw": label,
            "species_key": None,
            "url": "x",
            "local_path": f"data/bronze/t/{name}",
            "bytes": p.stat().st_size if p else 0,
            "sha256": sha256_file(p) if p else "0" * 64,
            "content_type": ct,
            "licence": "CC-BY-4.0",
            "attribution": "test",
            "recorded_at": ts,
            "lat": 11.4,
            "lon": 76.7,
            "location_id": "S1",
            "group_id": "g",
            "device_id": device,
            "retrieved_at": "x",
            "status": "ok",
            "extractor_version": "t",
        }
        r.update(kw)
        return r

    rows = [
        row("a1.wav", "a1", "audio/wav", "Raorchestes tinniens"),
        row("a1_copy.wav", "a1c", "audio/wav", "Raorchestes tinniens", split="test"),
        row("a2_shift.wav", "a2", "audio/wav", "Raorchestes tinniens"),
        row("a3.wav", "a3", "audio/wav", "Duttaphrynus melanosticus"),
        row("i1.jpg", "i1", "image/jpeg", "Sambar", ts="2026-12-01T21:00:00+05:30", device="cam1"),
        row("i1_reenc.jpg", "i1r", "image/jpeg", "Sambar", ts="2026-12-01T21:00:05+05:30", device="cam1"),
        row("i2.jpg", "i2", "image/jpeg", None, ts="2026-12-01T21:00:20+05:30", device="cam1"),
        row("corrupt.wav", "bad", "audio/wav"),
        row("nolic.jpg", "nl", "image/jpeg", licence=None),
        row("missing.wav", "miss", "audio/wav"),
        row("a1.wav", "failed", "audio/wav", status="failed", error="HTTP 503"),
        row("a1.wav", "csv", "text/csv"),
    ]
    write_parquet(data / "manifests" / "t.parquet", rows)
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
    report = run_silver(data, workers=2)
    return data, report


def test_validate_and_quarantine(data):
    d, rep = data
    v = rep["validate"]
    assert v["manifest_rows"] == 12 and v["media"] + v["quarantined"] == 11  # csv row ignored
    assert v["by_rule"] == {
        "audio_not_decodable": 1,
        "licence_or_attribution_missing": 1,
        "file_missing": 1,
        "download_failed": 1,
    }
    media = read_parquet(d / "silver/media.parquet")
    assert all(m["recorded_at"].endswith("+05:30") for m in media)


def test_names(data):
    d, rep = data
    x = {r["source_name"]: r for r in read_parquet(d / "silver/name_xwalk.parquet")}
    assert x["Raorchestes tinniens"]["match_type"] == "EXACT_LOCAL"
    assert x["Sambar"]["match_type"] == "COMMON_NAME" and x["Sambar"]["accepted_key"] == "sam_uni"
    typo = x["Duttaphrynus melanosticus"]
    assert typo["match_type"] == "FUZZY_LOCAL" and typo["flagged"]
    media = {m["item_id"]: m for m in read_parquet(d / "silver/media.parquet")}
    assert media["a3"]["species_key"] is None  # flagged names are never auto-accepted
    assert (d / "review/names_flagged.csv").read_text().count("melanosticus") == 1


def test_dedup(data):
    d, rep = data
    media = {m["item_id"]: m for m in read_parquet(d / "silver/media.parquet")}
    assert media["a1c"]["dup_of"] == media["a1"]["media_id"]  # exact
    assert media["i1r"]["dup_of"] == media["i1"]["media_id"]  # pHash
    assert media["a2"]["dup_of"] == media["a1"]["media_id"]  # audio fingerprint
    assert media["a3"]["dup_of"] is None and media["i2"]["dup_of"] is None
    assert rep["dedup"]["cross_split"] == 1  # a1 (train) vs a1c (test)


def test_quality_and_events(data):
    d, rep = data
    assert rep["quality"]["rows"] == 4  # a1, a3, i1, i2
    ev = read_parquet(d / "silver/events.parquet")
    assert len(ev) == 1 and ev[0]["event_id"] == "ev_S1_202612012100"
    assert ev[0]["image_sequences"] == [[m for m in ev[0]["image_sequences"][0]], *ev[0]["image_sequences"][1:]]
    assert len(ev[0]["image_sequences"]) == 2  # 15 s gap > 10 s splits the burst


def test_event_windows_and_burst_gap():
    base = {"source": "s", "modality": "image", "site_id": "S", "device_id": "c"}
    m = [
        {**base, "media_id": "a", "recorded_at": "2026-12-01T21:09:59+05:30"},
        {**base, "media_id": "b", "recorded_at": "2026-12-01T21:10:00+05:30"},
        {**base, "media_id": "c", "recorded_at": None},
    ]
    ev = build_events(m, burst_gap_s=10)
    assert [e["event_id"] for e in ev] == ["ev_S_202612012100", "ev_S_202612012110", "ev_S_undated"]
    seq = build_events(
        [
            {**base, "media_id": "x", "recorded_at": "2026-12-01T21:00:00+05:30"},
            {**base, "media_id": "y", "recorded_at": "2026-12-01T21:00:09+05:30"},
            {**base, "media_id": "z", "recorded_at": "2026-12-01T21:00:20+05:30"},
        ],
        burst_gap_s=10,
    )
    assert seq[0]["image_sequences"] == [["x", "y"], ["z"]]
