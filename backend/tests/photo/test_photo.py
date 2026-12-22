import json
import zipfile

import numpy as np
import pandas as pd
import pytest
import yaml
from PIL import Image

from api.settings import ROOT
from ooty_photo import data, inat
from ooty_photo.embed import crop
from ooty_photo.head import ANIMAL_SIGNS, FAMILIAR_SIGNS, KNOWN_SIGNS, Head, auroc, drop_repeats, lowest_cut, train

CFG = yaml.safe_load((ROOT / "backend" / "config" / "photo.yaml").read_text())


def boxes_zip(path, rows):
    cats = sorted({c for r in rows for c in r["labels"]})
    img = [
        {k: r[k] for k in ("id", "file_name", "country_code", "location")}
        | {"seq_id": r["id"], "corrupt": False, "width": 9, "height": 9}
        for r in rows
    ]
    ann = [{"image_id": r["id"], "category_id": cats.index(c)} for r in rows for c in r["labels"]]
    with zipfile.ZipFile(path, "w") as z:
        cat = [{"id": i, "name": c} for i, c in enumerate(cats)]
        z.writestr("x.json", json.dumps({"images": img, "annotations": ann, "categories": cat}))
    return path


def test_people_and_mixed_photos_are_left_out(tmp_path):
    def row(i, name, *labels):
        return {"id": str(i), "file_name": name, "country_code": "idn", "location": "7", "labels": labels}

    rows = [
        row(1, "animals/1.jpg", "panthera tigris"),
        row(2, "humans/2.jpg", "panthera tigris"),
        row(3, "animals/3.jpg", "human"),
        row(4, "animals/4.jpg", "panthera tigris", "sus scrofa"),
        row(5, "private/5.jpg", "sus scrofa"),
    ]
    got = data.read_boxes(boxes_zip(tmp_path / "b.zip", rows), "wcs")
    assert list(got.id) == ["1"] and got.camera.iloc[0] == "wcs:idn:7"


@pytest.fixture(scope="module")
def made_up():
    """A made-up catalogue, to test the choosing rules only."""
    rng, rows = np.random.default_rng(0), []
    labels = {lab: "idn" for r in ("known", "val_unknown", "test_unknown") for v in CFG[r].values() for lab in v}
    labels |= {
        "empty": "lao",
        "tayassu pecari": "idn",
        "puma concolor": "bol",
        "panthera onca": "bol",
        "felis sp": "ken",
    }
    for lab, country in labels.items():
        for n in range(400):
            i = len(rows)
            if n % 2 == 0:  # bursts of two photos from one camera
                cam = f"wcs:{country}:{rng.integers(900)}"
            rows.append((str(i), "wcs", cam, lab, f"a/{i}.jpg", f"s{i // 2}", country, cam, 9, 9))
    return pd.DataFrame(rows, columns=["id", "source", "camera", "label", *data.COLUMNS])


@pytest.fixture(scope="module")
def plan(made_up):
    return data.choose(made_up, CFG)


@pytest.fixture(scope="module")
def more(made_up, plan):
    return data.extend(made_up, plan, CFG)


def test_second_round_keeps_cameras_apart_and_reuses_no_visit(plan, more):
    both = pd.concat([plan, more])
    place = both.split.replace({"final": "test"})  # a camera kept for testing may serve both test sets
    assert (place.groupby(both.camera).nunique() == 1).all()
    assert not set(plan.seq_id) & set(more.seq_id)
    assert not both.id.duplicated().any()
    assert {"train", "val", "final"} == set(more.split)


def test_sealed_species_reach_only_the_final_set(plan, more):
    sealed = {lab for v in CFG["test_unknown"].values() for lab in v}
    assert set(more[more.label.isin(sealed)].split) == {"final"}
    assert not set(more[more.split == "train"].label) & (
        sealed | {lab for v in CFG["val_unknown"].values() for lab in v}
    )


def test_lookalikes_are_on_no_other_list():
    taken = {lab for r in ("known", "val_unknown", "test_unknown") for v in CFG[r].values() for lab in v}
    look = [lab for v in CFG["more"]["lookalikes"]["labels"].values() for lab in v]
    assert not set(look) & (taken | set(CFG["broken_labels"]) | {"empty"}) and len(look) == len(set(look))
    hidden = {*CFG["other_animals"]["never_genera"], "muntiacus", "melogale", "arctonyx"}
    assert not {lab.split()[0] for lab in look} & hidden


def test_other_photos_of_a_visit_follow_its_split(made_up, plan):
    chosen = plan[(plan.split == "val") & (plan.role == "known")]
    extra = data.other_frames(made_up, chosen, 2)
    assert len(extra) and not set(extra.id) & set(chosen.id)
    home = chosen.set_index("id")
    assert (extra.camera.to_numpy() == home.camera[extra.visit].to_numpy()).all()
    assert set(extra.split) == {"val"} and extra.groupby("visit").size().max() <= 2


def record(
    key, name="Bos gaurus C.H.Smith", licence="http://creativecommons.org/licenses/by-nc/4.0/", by="a", day="2025-01-02"
):
    url = f"https://inaturalist-open-data.s3.amazonaws.com/photos/{key}/original.jpg"
    media = [{"type": "StillImage", "identifier": url, "license": licence, "rightsHolder": by}]
    place = {"decimalLatitude": 11.4, "decimalLongitude": 76.7}
    return {"key": key, "verbatimScientificName": name, "recordedBy": by, "eventDate": day, "media": media, **place}


def test_nilgiri_photos_need_the_right_name_and_an_open_licence():
    assert inat.usable(record(1), ["bos gaurus"])["url"].endswith("/photos/1/large.jpg")
    assert inat.usable(record(2, name="Bos frontalis Lambert"), ["bos gaurus"]) is None
    assert inat.usable(record(3, licence="All rights reserved"), ["bos gaurus"]) is None
    assert inat.usable(record(4, licence="http://creativecommons.org/licenses/by-nd/4.0/"), ["bos gaurus"]) is None


def test_nilgiri_split_is_by_photographer_and_final_photos_are_newer_than_the_network():
    days = ["2020-01-01", "2024-05-01", "2025-03-01"]
    recs = [record(i, by=f"p{i % 60}", day=days[i % 7 % 3]) for i in range(900)]
    rows = pd.DataFrame([inat.usable(r, ["bos gaurus"]) for r in recs])
    got = inat.pick(rows, {"train": 100, "val": 30, "final": 50}, CFG, np.random.default_rng(0))
    assert (got.groupby("camera").split.nunique() == 1).all() and set(got.split) == {"train", "val", "final"}
    assert (got[got.split == "final"].date > "2024-05-01").all()
    assert got.groupby(["camera", "split"]).size().max() <= 10


def test_no_camera_is_in_two_splits(plan):
    assert (plan.groupby("camera").split.nunique() == 1).all()


def test_sealed_species_and_broken_labels_never_reach_training(plan):
    unknown = {lab for r in ("val_unknown", "test_unknown") for v in CFG[r].values() for lab in v}
    tr = plan[plan.split == "train"]
    assert not set(tr.label) & (unknown | set(CFG["broken_labels"]) | {"panthera onca", "felis sp", "empty"})
    assert not set(plan[plan.role == "unknown"].species) & set(CFG["known"])
    assert not set(CFG["val_unknown"]) & set(CFG["test_unknown"])


def test_one_photo_per_burst_and_few_per_camera(plan):
    assert not plan.duplicated(["source", "seq_id", "species"]).any()
    assert plan.groupby(["species", "camera"]).size().max() <= CFG["per_camera"]


def test_camera_split_is_repeatable():
    cams = [f"wcs:idn:{i}" for i in range(500)]
    a = data.split_cameras(cams, CFG["split"], 2026)
    assert a == data.split_cameras(cams[::-1], CFG["split"], 2026)
    assert 0.5 < sum(v == "train" for v in a.values()) / 500 < 0.7


def test_crop_is_square_and_stays_inside():
    img = Image.new("RGB", (400, 300))
    assert crop(img, [0.4, 0.4, 0.5, 0.6], 0.1).size == (72, 72)
    w, h = crop(img, [0.0, 0.0, 1.0, 1.0], 0.1).size
    assert w <= 400 and h <= 300
    assert crop(img, [np.nan] * 4, 0.1).size == (400, 300)
    assert crop(img, [0.4, 0.4, 0.5, 0.6], 0.4).size == (108, 108)


def make_head(**kw):
    """Known species a and b along the first two axes; the third axis is some other animal."""
    axes = np.eye(3)
    weight = 9 * np.c_[axes[:, :2], axes[:, 2], np.zeros(3)]

    def only(signs, name, k):  # a check that listens to one signal
        n = len(signs)
        return np.array([[0.0] * n, [1.0] * n, [k * (s == name) for s in signs], [0.0] * n])

    checks = {
        "is_right": only(KNOWN_SIGNS, "lead", 1.0),
        "is_animal": only(ANIMAL_SIGNS, "animal", 1.0),
        "is_familiar": only(FAMILIAR_SIGNS, "gap", 1.0),
    }
    return Head(["a", "b"], weight, np.zeros(4), axes[:2], axes[:2], axes[2:], **{**checks, **kw})


def test_unfamiliar_unsure_and_empty_photos_never_get_a_name():
    h, axes = make_head(name_at=0.99), np.eye(3)
    halfway = np.array([1.0, 1.0, 0.0]) / np.sqrt(2)
    d = h.decide(np.stack([axes[0], halfway, axes[2], axes[0]]), np.array([0.9, 0.9, 0.9, 0.05]))
    assert list(d.bucket) == ["known", "ambiguous", "unfamiliar", "noise"]
    assert d.closest[0] == "a"


def test_a_visit_uses_all_its_photos():
    h, axes = make_head(name_at=0.99), np.eye(3)
    halfway = np.array([1.0, 1.0, 0.0]) / np.sqrt(2)
    x, p = np.stack([halfway, axes[0], axes[1]]), np.array([0.1, 0.9, 0.9])
    d = h.decide(x, p, np.array(["v1", "v1", "v2"]))
    assert list(d.bucket) == ["known", "known"] and list(d.closest) == ["a", "b"]
    one = h.decide(x, p, np.array(["x", "y", "z"]))
    pd.testing.assert_frame_equal(one, h.decide(x, p))  # visits of one photo: same answer as the photo


def test_saved_head_gives_the_same_answers(tmp_path):
    h = make_head(blend=0.1, name_at=0.6, temperature=0.7, animal_at=0.4)
    h.save(tmp_path / "h.npz")
    x, p = np.random.default_rng(0).normal(size=(9, 3)), np.linspace(0, 1, 9)
    pd.testing.assert_frame_equal(h.decide(x, p), Head.load(tmp_path / "h.npz").decide(x, p))


def test_name_threshold_reaches_the_wanted_share():
    rng = np.random.default_rng(0)
    score = rng.random(2000)
    right = rng.random(2000) < score
    cut = lowest_cut(score, right, 0.9)
    assert right[score >= cut].mean() >= 0.9 and (score >= cut).sum() > 100
    assert lowest_cut(score, np.zeros(2000, bool), 0.9) > 1  # never good enough: name nothing


def test_training_ignores_the_held_out_photos():
    """Scramble every test and final row: the trained head must come out identical."""
    pytest.importorskip("sklearn")
    rng, axes = np.random.default_rng(1), np.eye(4)
    kinds = [("known", "a", 0), ("known", "b", 1), ("unknown", "c", 2), ("other", "o", 2), ("empty", "empty", 3)]
    skip = {("unknown", "train"), ("other", "val"), ("other", "test"), ("other", "final")}
    rows = [
        (r, s, sp, i)
        for sp in ("train", "val", "test", "final")
        for r, s, i in kinds
        if (r, sp) not in skip
        for _ in range(40)
    ]
    m = pd.DataFrame(rows, columns=["role", "species", "split", "axis"]).assign(extra=False)
    m["camera"], m["visit"] = m.split + (np.arange(len(m)) % 20).astype(str), np.arange(len(m)).astype(str)
    x = axes[m.axis] + rng.normal(0, 0.4, (len(m), 4))
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    m["p_animal"] = np.where(m.role == "empty", 0.1, 0.8) + rng.normal(0, 0.1, len(m)).clip(-0.09, 0.19)
    a, _ = train(m, x, ["a", "b"], axes[:2], axes[2:3], CFG)
    out = m.split.isin(["test", "final"]).to_numpy()
    x[out], m.loc[out, "p_animal"], m.loc[out, "species"] = rng.normal(size=(out.sum(), 4)), 0.5, "a"
    b, _ = train(m, x, ["a", "b"], axes[:2], axes[2:3], CFG)
    for f in ("weight", "is_right", "is_animal", "is_familiar", "name_at", "animal_at", "familiar_at"):
        assert np.array_equal(getattr(a, f), getattr(b, f)), f


def test_copies_of_held_out_photos_leave_training():
    m = pd.DataFrame({"split": ["train", "train", "test", "train"]})
    x = np.array([[1.0, 0], [0, 1.0], [1.0, 0], [0, 1.0]])
    assert list(drop_repeats(m, x)) == [True, False, False, True]


def test_hidden_species_are_not_on_the_name_list(tmp_path):
    from ooty_photo.run import other_names

    path = tmp_path / CFG["data"] / "meta" / CFG["names"]["list"].rsplit("/", 1)[1]
    path.parent.mkdir(parents=True)
    names = ["panthera pardus", "panthera leo", "homo sapiens", "rusa unicolor", "gallus gallus", "gallus sonneratii"]
    table = pd.DataFrame({"species": names, "common_name": "x", "class": ["mammalia"] * 4 + ["aves"] * 2})
    table.to_csv(path, index=False)
    assert other_names(CFG, tmp_path) == ["a photo of gallus sonneratii, x."]


def test_auroc_by_hand():
    assert auroc(np.array([3.0, 2.0]), np.array([1.0, 2.0])) == pytest.approx(0.875)


@pytest.mark.parametrize("order", [["--one-visit", "x.jpg", "y.jpg"], ["x.jpg", "y.jpg", "--one-visit"]])
def test_command_prints_only_json(monkeypatch, capsys, order):
    from ooty_photo import __main__ as cli
    from ooty_photo import run

    def noisy(cfg, root, photos, one_visit):
        print("a library notice")
        return [{"photos": [p.name for p in photos], "one_visit": one_visit}]

    monkeypatch.setattr(run, "predict", noisy)
    assert cli.main(["predict", *order, "--config", str(ROOT / "backend" / "config" / "photo.yaml")]) == 0
    assert json.loads(capsys.readouterr().out) == [{"photos": ["x.jpg", "y.jpg"], "one_visit": True}]
