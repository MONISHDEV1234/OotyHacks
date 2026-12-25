"""Every model's results on the archive → data/gold/ml, and the test scores for the
Trust page. The networks' features were saved when the models were tested, so this runs in seconds on the CPU."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ooty_audio import run as sound
from ooty_audio.head import Bag, is_group
from ooty_audio.head import Head as SoundHead
from ooty_audio.noise import FILE as NOISE_FILE
from ooty_audio.noise import NoiseKind
from ooty_data.core.runrecord import git_state
from ooty_data.gold.media import F_MAX, F_MIN, N_MELS, hz_to_mel, load_audio, mel_db, mel_to_hz
from ooty_data.io import read_json, read_parquet, sha256_file, write_json, write_parquet
from ooty_models.archive import read
from ooty_models.discover import agreement, choose, flat_map, groups, matched, unit
from ooty_models.opinion import Answer, Cuts, answers, row
from ooty_models_stub.fusion import Thresholds
from ooty_models_stub.rehearse import FILES
from ooty_models_stub.world import IST, obs_id_for
from ooty_photo import run as photo
from ooty_photo.head import Head as PhotoHead
from ooty_taxon.place import Placer
from ooty_wide.names import PhotoNames

EMB = {"audio": "audio_perch", "image": "image_bioclip"}
FAR_PHOTOS = {"dhole", "striped_rabbit", "chevrotain"}  # their family is not among the photo model's species


@dataclass
class Side:
    """One model with every item it was tested on. `known`, `unknown`, `empty` select the final test."""

    kind: str
    ids: np.ndarray
    truth: np.ndarray
    answers: list[Answer]
    cuts: Cuts
    x: np.ndarray  # one feature row per item
    classes: list[str]
    centre: np.ndarray
    known: np.ndarray
    unknown: np.ndarray
    empty: np.ndarray
    far: np.ndarray
    train_x: np.ndarray
    val_x: np.ndarray  # validation unknowns
    val_truth: np.ndarray


def photo_cuts(h: PhotoHead) -> Cuts:
    return Cuts(h.name_at, h.animal_at, h.familiar_at)


def sound_cuts(h: SoundHead) -> Cuts:
    return Cuts(h.name_at, h.bio_at, h.familiar_at)


def photos(root: Path) -> tuple[Side, pd.DataFrame]:
    cfg = read(root, "photo")
    m, x, _ = photo.load(cfg, root)
    h = PhotoHead.load(root / cfg["work"] / "head.npz")
    train_x = x[((m.split == "train") & (m.role == "known")).to_numpy()]
    val = ((m.split == "val") & (m.role == "unknown") & ~m.extra).to_numpy()
    use = ((m.split == "final") & m.role.isin(["known", "unknown", "empty"]) & ~m.extra).to_numpy()
    t, tx = m[use].reset_index(drop=True), x[use]
    p = t.p_animal.to_numpy()
    d, shares = h.decide(tx, p), h.species(h.raw(tx, p))
    wide = PhotoNames.installed(root / "data/wide")
    said = answers(d, shares, h.classes, "any_animal", None if wide else Placer(root, "image"), tx)
    if wide:
        for a, v, r in zip(said, tx, t.itertuples(), strict=True):
            if a.bucket in ("unfamiliar", "ambiguous"):
                a.family = wide(v, getattr(r, "lat", None), getattr(r, "lon", None))
    side = Side(
        "image",
        t.id.to_numpy(str),
        t.species.fillna("").to_numpy(str),
        said,
        photo_cuts(h),
        tx,
        h.classes,
        h.centre,
        *((t.role == r).to_numpy() for r in ("known", "unknown", "empty")),
        t.species.isin(FAR_PHOTOS).to_numpy(),
        train_x,
        x[val],
        m.species[val].to_numpy(str),
    )
    return side, t.set_index("id")


def mean_window(b: Bag) -> np.ndarray:
    return unit(np.stack([np.bincount(b.rec, c, b.n) for c in b.x.T], 1) / np.bincount(b.rec, minlength=b.n)[:, None])


def sounds(root: Path) -> tuple[Side, pd.DataFrame, Bag, SoundHead]:
    cfg = read(root, "audio")
    m, b = sound.load(cfg, root)
    h = SoundHead.load(root / cfg["work"] / "head.npz")
    pick = lambda *g, s: np.flatnonzero(is_group(m, s, *g))  # noqa: E731
    tr, va = pick("known", s="train"), pick("val_unknown", s="val")
    te = pick("known", "test_unknown", "noise", "other", "birds", s="test")
    t, tb = m.iloc[te].reset_index(drop=True), b.take(te)
    d, shares = h.decide(tb), h.species(tb)
    side = Side(
        "audio",
        t.id.to_numpy(str),
        t.species.fillna("").to_numpy(str),
        answers(d, shares, h.classes, "alive"),
        sound_cuts(h),
        mean_window(tb),
        h.classes,
        h.centre,
        *((t.group == g).to_numpy() for g in ("known", "test_unknown", "noise")),
        t.far.fillna(False).to_numpy(bool),
        mean_window(b.take(tr)),
        mean_window(b.take(va)),
        m.species.to_numpy(str)[va],
    )
    return side, t, tb, h


def loudest_band(y: np.ndarray, drop_db: float = 12.0) -> tuple[float, float]:
    """The band around the strongest pitch of a window, compared with that pitch's usual level in the window."""
    db = mel_db(y)
    rise = np.percentile(db, 95, axis=1) - np.percentile(db, 20, axis=1)
    level = np.percentile(db, 95, axis=1) + 0.5 * rise
    hz = mel_to_hz(np.linspace(hz_to_mel(F_MIN), hz_to_mel(F_MAX), N_MELS + 2))
    level[hz[1:-1] < 150] = -np.inf  # handling noise and wind
    top = lo = hi = int(level.argmax())
    while lo > 0 and level[lo - 1] > level[top] - drop_db:
        lo -= 1
    while hi < N_MELS - 1 and level[hi + 1] > level[top] - drop_db:
        hi += 1
    return round(float(hz[lo]), 0), round(float(hz[hi + 2]), 0)


def region(h: SoundHead, b: Bag, start: np.ndarray, length: float, y: np.ndarray, best: str, named: bool) -> dict:
    """The 5-second window in which the model hears its best guess most clearly."""
    from scipy.special import softmax

    p = softmax(b.x @ h.weight + h.bias, axis=1)[:, h.classes.index(best)]
    i = int(p.argmax())
    t0, t1 = float(start[i]), min(float(start[i]) + 5.0, length)
    f0, f1 = loudest_band(y[int(t0 * 32000) : max(int(t1 * 32000), int(t0 * 32000) + 3200)])
    label = best if named else "unfamiliar call"
    return {"t0": round(t0, 2), "t1": round(t1, 2), "f0": f0, "f1": f1, "label": label, "score": round(float(p[i]), 4)}


# ------------------------------------------------------------------ scores on the final tests
def auroc(low: np.ndarray, high: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score(np.r_[np.zeros(len(low)), np.ones(len(high))], np.r_[low, high]))


def noisy_sounds(root: Path, th: Thresholds, lam: float, h: SoundHead) -> list[dict]:
    """Known and hidden species of the sound test again, with noise added that training never heard."""
    from sklearn.metrics import f1_score

    cfg, out = read(root, "audio"), []
    m, _ = sound.load(cfg, root)
    for db in cfg["stress_snr_db"]:
        if not (root / cfg["work"] / f"windows_unknownstress{db}.npz").exists():
            continue
        k, u = (m[is_group(m, "test", g)].reset_index(drop=True) for g in ("known", "test_unknown"))
        bk, bu = sound.bag(cfg, root, f"stress{db}", k), sound.bag(cfg, root, f"unknownstress{db}", u)
        dk, du = h.decide(bk), h.decide(bu)
        caught, wrong = (du.bucket == "unfamiliar").sum(), (dk.bucket == "unfamiliar").sum()
        out.append(
            {
                "snr_db": float(db),
                "open_f1": round(float(2 * caught / (caught + wrong + len(u))), 4),
                "known_f1": round(float(f1_score(k.species, dk.closest, average="macro", zero_division=0)), 4),
            }
        )
    return out


def made_by(record: dict | None) -> dict | None:
    """The run that wrote a model's numbers, from the `record` in its own metrics file.

    Older Ghost results call the dirty flag `uncommitted_changes`; records written before the flag existed give None."""
    if not record:
        return None
    dirty = record.get("git_dirty", record.get("uncommitted_changes"))
    keep = ("at", "git_commit", "config_sha256", "seed")
    return {**{k: record.get(k) for k in keep}, "git_dirty": dirty}


def cards(root: Path) -> list[dict]:
    """What each model scored in its own final test, copied from its own file, with the run that produced it."""

    def one(key, v, n, ci=None):
        return {"key": key, "value": v, "n": n, **({"low": ci[0], "high": ci[1]} if ci else {})}

    out, data = [], root / "data"
    p = read_json(data / "photo" / "metrics.json")
    a = read_json(data / "audio" / "metrics.json")
    c, n, s = p["final"]["camera_traps"], p["final"]["nilgiri_photos"], a["test"]
    for name, k, u, rest, rec in (
        (
            "photo",
            c["known"],
            c["unknown"],
            [
                one(
                    "best_guess_nilgiri",
                    n["known"]["best_guess_right"],
                    n["known"]["photos"],
                    n["known"]["best_guess_right_95ci"],
                ),
                one("noise_rejected", c["empty"]["rejected"], c["empty"]["photos"]),
            ],
            p.get("record"),
        ),
        (
            "audio",
            s["known"],
            s["unknown"],
            [one("noise_rejected", s["noise"]["rejected"], s["noise"]["recordings"])],
            a.get("record"),
        ),
    ):
        size = k.get("photos") or k["recordings"]
        out.append(
            {
                "id": name,
                "scores": [
                    one("best_guess", k["best_guess_right"], size, k["best_guess_right_95ci"]),
                    one(
                        "right_when_named",
                        k["right_when_named"],
                        round(k["buckets"]["known"] * size),
                        k["right_when_named_95ci"],
                    ),
                    one("named", k["buckets"]["known"], size),
                    one("unknown_named", u["wrongly_named"], u.get("photos") or u["recordings"]),
                    *rest,
                ],
                "made_by": made_by(rec),
            }
        )
    f = data / "gold" / "ghost" / "metrics.json"
    if f.exists():
        g = read_json(f)
        r = g["model"]
        tests = read_json(f.parent / "cleaning_report.json")["reference_occupancy"][
            "rows_out"
        ]  # site × species × period
        out.append(
            {
                "id": "ghost",
                "scores": [
                    one("presence_right", r["presence"]["accuracy"], tests, r["accuracy_95ci"]),
                    one("simple_rule", max(x["presence"]["accuracy"] for x in g["simple_rules"].values()), tests),
                    one("loss_found", r["loss_first_to_last"]["recall"], round(r["loss_first_to_last"]["real_losses"])),
                    one(
                        "loss_correct", r["loss_first_to_last"]["precision"], round(r["loss_first_to_last"]["flagged"])
                    ),
                ],
                "made_by": made_by(g.get("record")),
            }
        )
    return out


def ablations(root: Path) -> list[dict]:
    data, out = root / "data", []
    a, p = read_json(data / "audio" / "metrics.json"), read_json(data / "photo" / "metrics.json")
    add = lambda n, v, m, x: out.append({"name": n, "variant": v, "metric": m, "value": round(float(x), 4)})  # noqa: E731
    right = "best guess right (test)"
    add("Sound model", "trained", right, a["test"]["known"]["best_guess_right"])
    add("Sound model", "frozen network alone", right, max(v["best_guess_right"] for v in a["untrained"].values()))
    add("Photo model", "trained", right, p["final"]["camera_traps"]["known"]["best_guess_right"])
    add("Photo model", "frozen network alone", right, p["untrained"]["camera_traps"]["best_guess_right"])
    for k, v in read_json(data / "audio" / "ablation.json")["variants"].items():
        add("Sound training", k.replace("_", " "), "named and right (validation)", v["named_and_right"])
    pairs = data / "gold" / "ml" / "pairs_test.json"  # python -m ooty_models pairs
    if pairs.exists():
        r = read_json(pairs)["cases"]["same_species"]
        named = "named right (test, simulated pairs)"
        for k, v in (("sound", "sound alone"), ("photo", "photo alone"), ("both", "sound + photo")):
            add("Sound + photo", v, named, r[k].get("named_right", 0))
        for s, x in r["species"].items():  # the gain is not the same for every species: show each
            label = f"{read(root, 'dashboard')['species'][s][0]} ({x['recordings']} recordings)"
            add(label, "photo alone", named, x["photo"])
            add(label, "sound + photo", named, x["both"])
    return out


def scores(sides: list[Side], rows: dict[str, list[dict]], cfg: dict, th: Thresholds) -> tuple[dict, dict]:
    """Pooled over both final tests. Groups of unknowns are scored within each model: they are never mixed."""
    from sklearn.metrics import f1_score

    truth, guess, right, novelty, bucket, kn, un, em, far, items = ([] for _ in range(10))
    new_n = new_right = old_right = 0
    ami, settings = [], {}
    for s in sides:
        r = rows[s.kind]
        test = s.known | s.unknown | s.empty
        at = np.flatnonzero(test)
        truth += list(s.truth[at])
        guess += [s.answers[i].names[0] for i in at]
        right += [s.answers[i].right for i in at]
        novelty += [r[i]["novelty"] for i in at]
        bucket += [r[i]["bucket"] for i in at]
        for box, flag in ((kn, s.known), (un, s.unknown), (em, s.empty), (far, s.far)):
            box += list(flag[at])
        for i in at:
            items.append(
                {
                    "id": f"{s.kind}_{s.ids[i]}",
                    "novelty": r[i]["novelty"],
                    "is_unknown": bool(s.unknown[i]),
                    "is_noise": bool(s.empty[i]),
                    "p_noise": r[i]["p_noise"],
                    "sure": s.answers[i].right >= s.cuts.name_at,
                    "true_bucket": "unfamiliar" if s.unknown[i] else "noise" if s.empty[i] else "known",
                }
            )
        space, chosen = choose(s.train_x, s.val_x, s.val_truth, cfg, cfg["seed"])
        settings[s.kind] = (space, chosen)
        g = groups(space(s.x[s.unknown]), chosen["distance"], cfg["clusters"]["smallest"])
        t = s.truth[s.unknown]
        ami.append((agreement(t, g), len(t)))
        new_right += matched(t, g) * len(t)
        new_n += len(t)
        old_right += sum(s.answers[i].names[0] == s.truth[i] for i in np.flatnonzero(s.known))
    truth, guess, bucket = np.array(truth), np.array(guess), np.array(bucket)
    right, novelty = np.array(right), np.array(novelty)
    kn, un, em, far = (np.array(v, bool) for v in (kn, un, em, far))
    ok = kn & (guess == truth)
    caught, wrong = (bucket[un] == "unfamiliar").sum(), (bucket[kn | em] == "unfamiliar").sum()
    cut = np.quantile(novelty[un], 0.05, method="lower")
    b = np.clip((right[~em] * 10).astype(int), 0, 9)
    bins = [
        {
            "bin": int(i),
            "conf": round(float(right[~em][b == i].mean()), 4),
            "acc": round(float(ok[~em][b == i].mean()), 4),
            "n": int((b == i).sum()),
        }
        for i in np.unique(b)
    ]
    n = sum(x["n"] for x in bins)
    return {
        "known": {
            "macro_f1": round(
                float(f1_score(truth[kn], guess[kn], average="macro", labels=np.unique(truth[kn]), zero_division=0)), 4
            ),
            "top1": round(float(ok[kn].mean()), 4),
        },
        "open_set": {
            "auroc_near": round(auroc(novelty[kn], novelty[un & ~far]), 4),
            "auroc_far": round(auroc(novelty[kn], novelty[un & far]), 4),
            "fpr95": round(float((novelty[kn] >= cut).mean()), 4),
            "open_f1": round(float(2 * caught / (caught + wrong + un.sum())), 4),
            "false_known_rate": round(float((bucket[un] == "known").mean()), 4),
        },
        "discovery": {
            "gcd_acc_all": round(float((new_right + old_right) / (new_n + kn.sum())), 4),
            "gcd_acc_old": round(float(old_right / kn.sum()), 4),
            "gcd_acc_new": round(float(new_right / new_n), 4),
            "ami": round(float(sum(a * k for a, k in ami) / sum(k for _, k in ami)), 4),
        },
        "calibration": {
            "ece": round(sum(abs(x["conf"] - x["acc"]) * x["n"] for x in bins) / n, 4),
            "reliability": bins,
        },
        "item_scores": items,
    }, settings


# ------------------------------------------------------------------ the archive
def near_examples(s: Side, at: np.ndarray, ids: list[str], rows: list[dict]) -> list[dict]:
    """For each named or unfamiliar item, the most similar items of the archive that were given a name."""
    named = [i for i, r in enumerate(rows) if r["bucket"] == "known"]
    if not named:
        return []
    sim, out = s.x[at] @ s.x[at][named].T, []
    for i, r in enumerate(rows):
        if r["bucket"] not in ("known", "unfamiliar"):
            continue
        order = [j for j in np.argsort(-sim[i]) if named[j] != i][:3]
        out += [
            {
                "obs_id": ids[i],
                "kind": s.kind,
                "ref_obs_id": ids[named[j]],
                "species_key": rows[named[j]]["fused_top"][0]["species_key"],
                "similarity": round(float(np.clip(sim[i, j], 0, 1)), 4),
            }
            for j in order
        ]
    return out


def build(cfg: dict, root: Path) -> dict:
    data, ml = root / "data", root / "data" / "gold" / "ml"
    th, lam = Thresholds(**cfg["thresholds"]), cfg["lambda"]
    media = {(m["modality"], m["item_id"]): m for m in read_parquet(data / "silver" / "media.parquet")}
    quality = {q["media_id"]: q for q in read_parquet(data / "silver" / "quality.parquet")}
    ps, found = photos(root)
    au, table, bag, head = sounds(root)
    kind_of = NoiseKind.load(root / read(root, "audio")["work"] / NOISE_FILE)
    windows = np.load(root / read(root, "audio")["work"] / "windows_clean.npz")
    where = pd.Series(np.arange(len(windows["id"])), index=windows["id"].astype(str)).groupby(level=0).agg(list)

    # every tested item goes through the dashboard's rules; the archive ones also get their media
    results, boxes, regions, maps, refs, clusters, used = [], [], [], [], [], [], set()
    rows: dict[str, list[dict]] = {}
    shown: dict[str, tuple[np.ndarray, list[str]]] = {}
    for s in (au, ps):
        q_name = "q_audio" if s.kind == "audio" else "q_image"
        rows[s.kind] = []
        at, ids = [], []
        for i, a in enumerate(s.answers):
            m = media.get((s.kind, s.ids[i]))
            here = m is not None and not m.get("dup_of") and not m.get("quarantined")
            r = row(a, s.cuts, s.kind, quality[m["media_id"]][q_name] if here else 1.0, th, lam)
            rows[s.kind].append(r)
            if not here:
                continue
            oid, n = obs_id_for([m["media_id"]]), 2
            while oid in used:
                oid, n = f"{obs_id_for([m['media_id']])}_{n}", n + 1
            used.add(oid)
            at.append(i)
            ids.append(oid)
            t = datetime.fromisoformat(m["recorded_at"])
            r |= {"obs_id": oid, "media_ids": [m["media_id"]], "event_id": f"ev_{m['site_id']}_{t:%Y%m%d%H%M}"}
            results.append(r)
            if s.kind == "image":
                f = found.loc[s.ids[i]]
                if r["bucket"] != "noise" and np.isfinite(f.x0):
                    w, h = m["width"], m["height"]
                    boxes.append(
                        {
                            "media_id": m["media_id"],
                            "box_id": 0,
                            "x": round(f.x0 * w, 1),
                            "y": round(f.y0 * h, 1),
                            "w": round((f.x1 - f.x0) * w, 1),
                            "h": round((f.y1 - f.y0) * h, 1),
                            "label": "animal",
                            "score": round(float(f.p_animal), 4),
                        }
                    )
            elif r["bucket"] == "noise":
                r["noise_class"] = kind_of(s.x[i])[0] if kind_of else None
            else:
                y = load_audio(root / m["path"])
                g = region(
                    head,
                    bag.take(np.array([i])),
                    windows["start"][where[s.ids[i]]],
                    len(y) / 32000,
                    y,
                    a.names[0],
                    r["bucket"] == "known",
                )
                regions.append({"obs_id": oid, **g})
        shown[s.kind] = np.array(at), ids

    pooled, settings = scores([au, ps], rows, cfg, th)
    anchors, emb = [], ml / "emb"
    emb.mkdir(parents=True, exist_ok=True)
    for s, shift in ((ps, -7.0), (au, 7.0)):
        at, ids = shown[s.kind]
        mine = [rows[s.kind][i] for i in at]
        space, chosen = settings[s.kind]
        odd = np.array([i for i, r in enumerate(mine) if r["bucket"] == "unfamiliar"])
        g = groups(space(s.x[at][odd]), chosen["distance"], cfg["clusters"]["smallest"]) if len(odd) else np.array([])
        for c in range(int(g.max(initial=-1)) + 1):
            who = odd[g == c]
            cid = f"clu_{len(clusters) + 1:03d}"
            for i in who:
                mine[i]["cluster_id"] = cid
            noise = float(np.mean([mine[i]["p_noise"] for i in who]))
            clusters.append(
                {
                    "cluster_id": cid,
                    "obs_ids": [ids[i] for i in who],
                    "size": len(who),
                    "bio_purity": round(1 - noise, 4),
                    "artefact_p": round(noise, 4),
                    "novelty_mean": round(float(np.mean([mine[i]["novelty"] for i in who])), 4),
                    "cross_modal_support": 0.5,
                    "taxonomy_json": None,
                    "modality": s.kind,
                }
            )
        y = flat_map(np.concatenate([s.x[at], s.centre]), cfg["seed"], shift)
        maps += [
            {"obs_id": o, "x": round(float(a), 3), "y": round(float(b), 3)} for o, (a, b) in zip(ids, y, strict=False)
        ]
        top = Counter(r["fused_top"][0]["species_key"] for r in mine if r["bucket"] == "known")
        anchors += [
            {"species_key": c, "x": round(float(a), 3), "y": round(float(b), 3)}
            for c, (a, b) in zip(s.classes, y[len(ids) :], strict=True)
            if top[c]
        ]
        refs += near_examples(s, at, ids, mine)
        np.save(emb / f"{EMB[s.kind]}.f16.npy", s.x[at].astype(np.float16))
        write_parquet(
            emb / f"{EMB[s.kind]}.index.parquet",
            [
                {"row": i, "media_id": r["media_ids"][0], "obs_id": r["obs_id"], "t0": None, "t1": None, "box_id": 0}
                for i, r in enumerate(mine)
            ],
        )

    metrics = {
        **pooled,
        "robustness": noisy_sounds(root, th, lam, head),
        "ablations": ablations(root),
        "thresholds": th.__dict__,
        "lambda": lam,
        "models": cards(root),
    }
    as_json = ("audio_opinion", "image_opinion", "tabular_opinion", "fused_top", "weights")
    write_parquet(
        ml / "results.parquet", [{(f"{k}_json" if k in as_json else k): v for k, v in r.items()} for r in results]
    )
    write_parquet(ml / "boxes.parquet", boxes)
    write_parquet(ml / "regions.parquet", regions)
    write_parquet(ml / "clusters.parquet", clusters)
    write_parquet(ml / "map.parquet", maps)
    write_json(ml / "anchors.json", anchors)
    write_parquet(ml / "soundscape_detections.parquet", [])
    write_parquet(ml / "references.parquet", refs)
    write_json(ml / "metrics.json", metrics)
    git = git_state(root)
    files = [*FILES, *(f"emb/{n}{e}" for n in EMB.values() for e in (".f16.npy", ".index.parquet"))]
    split = sha256_file(data / "photo" / "photos.parquet")[:16] + sha256_file(data / "audio" / "manifest.parquet")[:16]
    write_json(
        ml / "registry.json",
        {
            "contract_version": "1.1",
            "export_id": f"models-{len(results)}",
            "created_at": datetime.now(IST).isoformat(timespec="seconds"),
            "git_commit": git["git_commit"],
            "git_dirty": git["git_dirty"],
            "seed": cfg["seed"],
            "split_hash": split,
            "models": {
                "photo": f"head {sha256_file(data / 'photo' / 'head.npz')[:12]} on MegaDetector v6 and BioCLIP 2.5",
                "audio": f"head {sha256_file(data / 'audio' / 'head.npz')[:12]} on Perch 2.0",
            },
            "thresholds": th.__dict__,
            "lambda": lam,
            "clusters": {k: v[1] for k, v in settings.items()},
            "files": {f: sha256_file(ml / f) for f in files},
        },
    )
    count = lambda k: dict(Counter(r["bucket"] for r in (rows[k][i] for i in shown[k][0])))  # noqa: E731
    return {
        "observations": len(results),
        "sounds": count("audio"),
        "photos": count("image"),
        "clusters": len(clusters),
        "cluster_settings": {k: v[1] for k, v in settings.items()},
        "metrics": {
            k: v for k, v in metrics.items() if k in ("known", "open_set", "discovery", "robustness", "models")
        },
    }
