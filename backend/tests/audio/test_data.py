"""Choosing and downloading recordings, without the network."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from ooty_audio import data

CFG = yaml.safe_load((Path(__file__).parents[2] / "config" / "audio.yaml").read_text())
CC = "http://creativecommons.org/licenses/by-nc/4.0/"


def record(**more):
    sound = {"type": "Sound", "identifier": "https://static.inaturalist.org/sounds/7.m4a?1", "license": CC}
    return {
        "key": 7,
        "scientificName": "Rusa unicolor (Kerr, 1792)",
        "species": "Rusa unicolor",
        "recordedBy": "a",
        "eventDate": "2025-10-02T10:00",
        "media": [{"type": "StillImage", "identifier": "x"}, sound],
    } | more


def found(n=60, people=30):
    rows = [
        {"group": g, "species": s, "id": f"{s}{i}", "recordist": f"p{(i * 7 + j) % people}", "label": s}
        for j, (g, s) in enumerate(
            [("known", "sambar"), ("known", "muntiacus"), ("val_unknown", "red_fox"), ("test_unknown", "night_frog")]
        )
        for i in range(n if g == "known" else 5)
    ]
    x = pd.DataFrame(rows)
    return x.assign(date=np.where(x.index % 3 == 0, "2025-11-01", "2024-01-01"), url="u")


def test_a_record_needs_name_licence_sound_and_recordist():
    row = data.usable(record(), ["rusa unicolor"])
    assert row["local"] == "7.m4a" and row["date"] == "2025-10-02" and row["licence"] == CC
    assert data.usable(record(), ["sus scrofa"]) is None
    assert data.usable(record(recordedBy=None), ["rusa"]) is None
    assert data.usable(record(media=[]), ["rusa"]) is None


@pytest.mark.parametrize("bad", ["http://creativecommons.org/licenses/by-nc-nd/4.0/", None, "all rights reserved"])
def test_closed_licences_are_refused(bad):
    r = record()
    r["media"][1]["license"] = bad
    assert data.usable(r, ["rusa"]) is None


@pytest.mark.parametrize("url", ["https://example.org/7.m4a", "https://static.inaturalist.org/sounds/../../x"])
def test_only_plain_files_from_the_expected_host(url):
    r = record()
    r["media"][1]["identifier"] = url
    assert data.usable(r, ["rusa"]) is None


def test_no_recordist_is_on_two_sides_and_sealed_species_stay_in_the_test():
    got = data.choose(found(), CFG)
    assert (got.groupby("recordist").split.nunique() == 1).all()
    assert set(got[got.group == "test_unknown"].split) == {"test"}
    assert set(got[got.group == "val_unknown"].split) <= {"val"}
    assert (got.species == "night_frog").sum() == 5  # none is thrown away


def test_caps_hold_and_the_choice_repeats():
    a, b = data.choose(found(400), CFG), data.choose(found(400).sample(frac=1, random_state=1), CFG)
    pd.testing.assert_frame_equal(a, b)
    known = a[a.group == "known"]
    for side, most in CFG["per_recordist"].items():
        assert known[known.split == side].groupby(["species", "recordist"]).size().max() <= most
        assert known[known.split == side].groupby("species").size().max() <= CFG["count"]["known"][side]


def test_roles_do_not_overlap_in_the_config():
    keys = [v[0] for g in data.GROUPS for v in CFG[g].values()]
    names = [n for g in data.GROUPS for v in CFG[g].values() for n in v[1:]]
    assert len(keys) == len(set(keys)) and len(names) == len(set(names))
    genus = {g: {n.split()[0] for v in CFG[g].values() for n in v[1:]} for g in data.GROUPS}
    for g in ("known", "val_unknown", "other"):
        assert not genus["test_unknown"] & genus[g]
    assert set(CFG["far"]) <= set(CFG["test_unknown"])


def test_download_keeps_to_the_limit_marks_copies_and_can_resume(tmp_path, monkeypatch):
    cfg = CFG | {"workers": 1, "limits": {"file_mb": 1, "total_gb": 25e-9}}
    (tmp_path / cfg["work"]).mkdir(parents=True)
    pd.DataFrame(
        {
            "id": ["1", "2", "3", "4"],
            "split": ["train", "test", "val", "train"],
            "local": ["1.wav", "2.wav", "3.wav", "4.wav"],
            "url": ["same", "same", "other", "late"],
            "bytes": [10, 10, 5, 10],
            "skipped": "",
        }
    ).to_parquet(tmp_path / cfg["work"] / "plan.parquet")
    calls = []

    def fake(self, url, agent, most):
        calls.append(url)
        return {"same": b"0123456789", "other": b"abcde"}[url]

    monkeypatch.setattr(data.Line, "get", fake)
    m = data.download(cfg, tmp_path).set_index("id")
    assert m.error["4"] == "size limit reached" and "late" not in calls
    assert m["copy"].to_dict() == {"1": True, "2": False, "3": False, "4": False}  # the sealed copy is the one kept
    assert not list((tmp_path / cfg["data"]).glob("*.part"))
    n = len(calls)
    data.download(cfg, tmp_path)
    assert len(calls) == n


def test_one_connection_serves_many_files_and_a_closed_one_is_reopened(monkeypatch):
    opened, asked = [], []

    class Conn:
        def __init__(self, host, timeout):
            opened.append(host)
            self.left = 2  # this server hangs up after two files

        def request(self, method, path, headers):
            asked.append(path)
            if not self.left:
                raise ConnectionResetError
            self.left -= 1

        def getresponse(self):
            r = io.BytesIO(b"sound")
            return type("R", (), {"status": 200, "read": lambda _, n: r.read(n), "isclosed": lambda _: True})()

        def close(self):
            pass

    monkeypatch.setattr(data.http.client, "HTTPSConnection", Conn)
    line = data.Line()
    assert [line.get(f"https://h/{i}.wav?7", "me", 99) for i in range(4)] == [b"sound"] * 4
    assert len(opened) == 2 and asked[0] == "/0.wav?7"


def test_a_missing_file_is_reported_not_saved(tmp_path, monkeypatch):
    def gone(*_):
        raise data.urllib.error.HTTPError("u", 404, "gone", {}, None)

    monkeypatch.setattr(data.Line, "get", gone)
    row = type("Row", (), {"local": "a.wav", "url": "u", "bytes": 3})
    assert data.get_one(row, tmp_path, CFG, data.Budget(99), data.Line()) == (None, 0, "HTTP 404")
    assert not list(tmp_path.iterdir())
