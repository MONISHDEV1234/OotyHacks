"""Train, score and use the photo model."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import softmax

from ooty_data.io import write_json
from ooty_photo import embed
from ooty_photo.data import fetch
from ooty_photo.head import Head, auroc, drop_repeats, measure, rows, train

NAMES = {  # text given to the untrained model: scientific and common name
    "sambar": "Rusa unicolor, sambar deer",
    "wild_boar": "Sus scrofa, wild boar",
    "muntiacus": "Muntiacus, muntjac barking deer",
    "asian_elephant": "Elephas maximus, asian elephant",
    "tiger": "Panthera tigris, tiger",
    "asian_palm_civet": "Paradoxurus hermaphroditus, common palm civet",
    "pig_tailed_macaque": "Macaca nemestrina, pig-tailed macaque",
    "stump_tailed_macaque": "Macaca arctoides, stump-tailed macaque",
    "masked_palm_civet": "Paguma larvata, masked palm civet",
    "crab_eating_mongoose": "Herpestes urva, crab-eating mongoose",
    "ferret_badger": "Melogale, ferret-badger",
    "hog_badger": "Arctonyx collaris, hog badger",
    "silver_pheasant": "Lophura nycthemera, silver pheasant",
    "red_junglefowl": "Gallus gallus, red junglefowl",
    "great_argus": "Argusianus argus, great argus",
    "sun_bear": "Helarctos malayanus, sun bear",
    "brush_tailed_porcupine": "Atherurus macrourus, asiatic brush-tailed porcupine",
    "red_cheeked_squirrel": "Dremomys rufigenis, red-cheeked squirrel",
    "malayan_tapir": "Tapirus indicus, malayan tapir",
    "asiatic_golden_cat": "Catopuma temminckii, asiatic golden cat",
    "nilgiri_tahr": "Nilgiritragus hylocrius, Nilgiri tahr",
    "nilgiri_langur": "Semnopithecus johnii, Nilgiri langur",
    "gaur": "Bos gaurus, gaur",
    "bonnet_macaque": "Macaca radiata, bonnet macaque",
    "indian_giant_squirrel": "Ratufa indica, Indian giant squirrel",
}


def classes(cfg: dict) -> list[str]:
    return [*cfg["known"], *cfg["inat"]["known"]]


def load(cfg: dict, root: Path) -> tuple[pd.DataFrame, np.ndarray, dict]:
    """The usable photos and their features: no likely person, no copy of a held-out photo in training."""
    m = pd.read_parquet(root / cfg["work"] / "photos.parquet")
    x = embed.animal_features(np.load(root / cfg["work"] / "embeddings.npz")["views"])
    person = (m.p_person > 0.5).to_numpy() & (m.p_person > m.p_animal).to_numpy()
    same = m.sort_values("split", key=lambda s: s == "train", kind="stable").sha256.duplicated().sort_index().to_numpy()
    # a photo-app picture without a visible animal is a track, a nest or a dropping
    no_animal = ((m.source == "inat") & (m.p_animal < cfg["detector"]["train_floor"])).to_numpy()
    repeat = drop_repeats(m, x)
    wrong = (m.local.isin(cfg["not_for_training"]) & (m.split == "train")).to_numpy()
    counts = {
        "wrong_label_in_training": int(wrong.sum()),
        "possible_person": int(person.sum()),
        "identical_file": int(same.sum()),
        "near_copy": int(repeat.sum()),
        "nilgiri_photo_without_animal": int(no_animal.sum()),
    }
    left_out = (m.manifest.isin(cfg.get("leave_out_rounds") or []) & (m.split == "train")).to_numpy()  # a tried round
    use = ~(person | same | repeat | no_animal | wrong | left_out)
    use &= m.visit.isin(set(m.visit[use & ~m.extra])).to_numpy()  # without its main photo a visit is not used
    return m[use].reset_index(drop=True), x[use], counts


def other_names(cfg: dict, root: Path) -> list[str]:
    """Animals of the world from the LILA list, without anything the evaluation keeps hidden."""
    n = cfg["names"]
    path = root / cfg["data"] / "meta" / n["list"].rsplit("/", 1)[1]
    if err := fetch(n["list"], path, cfg["user_agent"]):
        raise RuntimeError(f"{n['list']}: {err}")
    t = pd.read_csv(path, dtype=str).fillna("")
    t = t[(t.species != "") & t["class"].isin(n["classes"])].drop_duplicates("species")
    genus = t.species.str.split().str[0]
    t = t[
        ~genus.isin([*cfg["other_animals"]["never_genera"], *n["same_as_known"]]) & ~t.species.isin(n["same_species"])
    ]
    return [f"a photo of {s}, {c}." for s, c in zip(t.species, t.common_name, strict=True)]


def name_features(cfg: dict, root: Path) -> tuple[np.ndarray, np.ndarray]:
    path = root / cfg["work"] / "names.npz"
    want = [f"a photo of {NAMES[c]}." for c in classes(cfg)], other_names(cfg, root)
    key = hashlib.sha256(json.dumps(want).encode()).hexdigest()
    if path.exists() and str((z := np.load(path))["key"]) == key:
        return z["known"], z["others"]
    enc = embed.Encoder(cfg, root)
    known, others = (
        enc.texts(want[0]),
        np.concatenate([enc.texts(want[1][i : i + 256]) for i in range(0, len(want[1]), 256)]),
    )
    np.savez(path, known=known, others=others, key=key)
    return known, others


def untrained(m: pd.DataFrame, x: np.ndarray, names: list[str], text: np.ndarray, split: str) -> dict:
    """The starting point: the same frozen network choosing among the same names, with no training."""
    p = softmax(100 * x @ text.T, axis=1)
    kn, un = rows(m, "known", split), rows(m, "unknown", split)
    right = np.array(names)[p.argmax(1)] == m.species.to_numpy()
    return {"best_guess_right": float(right[kn].mean()), "unknown_auroc": auroc(p[kn].max(1), p[un].max(1))}


def record(cfg: dict, root: Path) -> dict:
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=False)
    manifest = b"".join(p.read_bytes() for n in embed.MANIFESTS if (p := root / cfg["work"] / n).exists())
    return {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": r.stdout.strip() or None,
        "config_sha256": hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest(),
        "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
        "seed": cfg["seed"],
    }


def report(m: pd.DataFrame, x: np.ndarray, h: Head, split: str) -> dict:
    """Camera traps and Nilgiri photos are kept apart: they are different tests."""
    trap = (m.source != "inat").to_numpy()
    out = {}
    for name, k in (("camera_traps", trap), ("nilgiri_photos", ~trap)):
        if (k & (m.split == split).to_numpy()).any():
            mm, xx = m[k].reset_index(drop=True), x[k]
            out[name] = measure(mm, xx, h, split)
            if (mm.extra & (mm.split == split)).any():
                out[name + "_whole_visit"] = measure(mm, xx, h, split, visits=True)
    return out


def fit(cfg: dict, root: Path) -> dict:
    """Choices are made on val only; the test and final photos are not looked at here."""
    m, x, removed = load(cfg, root)
    h, info = train(m, x, classes(cfg), *name_features(cfg, root), cfg)
    h.save(root / cfg["work"] / "head.npz")
    chosen = {k: getattr(h, k) for k in ("blend", "temperature", "animal_at", "familiar_at", "name_at")}
    out = {"removed": removed, "val": report(m, x, h, "val"), "chosen": chosen, **info, "record": record(cfg, root)}
    write_json(root / cfg["work"] / "training.json", out)
    return out


def evaluate(cfg: dict, root: Path) -> dict:
    """The final photos: scored once, after every choice. The first round's test photos are a second look."""
    m, x, removed = load(cfg, root)
    h = Head.load(root / cfg["work"] / "head.npz")
    trap = (m.source != "inat").to_numpy()
    seen = set(m.camera[m.split == "train"])
    out = {
        "final": report(m, x, h, "final"),
        "first_test_second_look": report(m, x, h, "test"),
        "untrained": {
            "camera_traps": untrained(m[trap], x[trap], h.classes, h.names, "final"),
            "nilgiri_photos": untrained(m[~trap], x[~trap], h.classes, h.names, "final"),
        },
        "cameras_shared_with_training": len(set(m.camera[m.split.isin(["final", "test"])]) & seen),
        "removed": removed,
        "record": record(cfg, root),
    }
    write_json(root / cfg["work"] / "metrics.json", out)
    return out


def learning_curve(cfg: dict, root: Path) -> dict:
    """Would more photos help? Scored on val, so the final photos stay unused."""
    m, x, _ = load(cfg, root)
    names, out = name_features(cfg, root), {}
    for n in (10, 20, 40, 80, 160):
        got = []
        for s in range(3):
            order = pd.Series(np.random.default_rng(s).permutation(len(m)), index=m.index)
            rank = order.groupby([m.species, m.split]).rank()
            keep = ((m.split != "train") | (m.role != "known") | (rank <= n)).to_numpy()
            mm, xx = m[keep].reset_index(drop=True), x[keep]
            r = report(mm, xx, train(mm, xx, classes(cfg), *names, cfg)[0], "val")["camera_traps"]
            got.append((r["known"]["best_guess_right"], r["unknown"]["auroc"]))
        a, u = np.mean(got, axis=0)
        out[n] = {"val_best_guess_right": float(a), "val_unknown_auroc": float(u)}
    write_json(root / cfg["work"] / "learning_curve.json", out)
    return out


def predict(cfg: dict, root: Path, photos: list[Path], one_visit: bool = False) -> list[dict]:
    """One answer per photo, or one for all of them together when they are one visit of an animal."""
    h = Head.load(root / cfg["work"] / "head.npz")
    found, views = embed.Reader(cfg, root)(photos)
    x, p_animal = embed.animal_features(views), found.p_animal.to_numpy()
    visit = np.array(["visit"] * len(photos)) if one_visit else None
    d, p = h.decide(x, p_animal, visit), h.species(h.raw(x, p_animal, visit))
    out = []
    for i, r in enumerate(d.itertuples()):
        mine = found if one_visit else found.iloc[[i]]
        person = bool(((mine.p_person > 0.5) & (mine.p_person > mine.p_animal)).any())
        bucket = "noise" if person else r.bucket  # a person is never named, boxed or shown
        best = mine.loc[mine.p_animal.idxmax()]
        top = np.argsort(-p[i])[:3]
        out.append(
            {
                "photos": [f.name for f in photos] if one_visit else [photos[i].name],
                "bucket": bucket,
                "reason": "person" if person else None,
                "species": r.closest if bucket == "known" else None,  # never a name for anything else
                "chance_name_is_right": r.right if bucket == "known" else None,
                "candidates": [{"species": h.classes[j], "share": float(p[i, j])} for j in top]
                if bucket in ("known", "ambiguous")
                else [],
                "chance_of_animal": r.any_animal,
                "box": None
                if bucket == "noise" or not np.isfinite(best.x0)
                else [float(best[c]) for c in ("x0", "y0", "x1", "y1")],
                "box_photo": photos[int(best.name)].name,
            }
        )
    return out
