"""Rehearsal export: stub ML results for the REAL silver media (backend/backendDocs/03 § 4, 10).

`python -m ooty_models_stub rehearse --data data` writes data/gold/ml/ in exactly the contract format (03 § 2)
for the media A downloaded and silver cleaned, so silver → gold → API → dashboard can be rehearsed end to end
before the real models exist. It is NOT a model: buckets come from the labels (known species in training →
Known, labelled but not trained → Unfamiliar, noise role → Noise, unlabelled → hard case), then go through the
same fusion rules as the stub. registry.json says so (`models: rehearsal-stub`), and the dashboard shows stub
mode. Deterministic per media id.
"""

from __future__ import annotations

import hashlib
import math
import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ooty_data.io import read_json, read_parquet, sha256_file, write_json, write_parquet
from ooty_models_stub.fusion import Opinion, Thresholds, fuse
from ooty_models_stub.world import obs_id_for

IST = timezone(timedelta(hours=5, minutes=30))
LAM = 0.5
FILES = (
    "results.parquet",
    "boxes.parquet",
    "regions.parquet",
    "clusters.parquet",
    "map.parquet",
    "anchors.json",
    "soundscape_detections.parquet",
    "references.parquet",
    "metrics.json",
)


def _rng(*parts) -> random.Random:
    return random.Random(int(hashlib.sha1("|".join(map(str, parts)).encode(), usedforsecurity=False).hexdigest(), 16))


def _kind(m: dict, trained: set[str]) -> str:
    if m.get("role") == "noise" or m["source"] == "esc50":
        return "noise"
    if m.get("species_key") in trained:
        return "known"
    if m.get("species_key"):
        return "unfamiliar"
    return "hard"


def _selected(m: dict, placed: set[str], include_train: bool) -> bool:
    if m.get("dup_of") or m.get("quarantined") or m.get("site_id") not in placed:
        return False
    if str(m.get("role") or "").startswith("soundscape"):
        return False
    return include_train or m.get("split") != "train"


def rehearse(data: Path, include_train: bool = False, max_obs: int | None = None) -> dict:
    silver, ml = data / "silver", data / "gold" / "ml"
    media = read_parquet(silver / "media.parquet")
    quality = {q["media_id"]: q for q in read_parquet(silver / "quality.parquet")}
    registry = {r["accepted_key"]: r for r in read_parquet(silver / "registry.parquet")}
    placed = {s["id"] for s in read_parquet(silver / "sites.parquet")}
    events = read_parquet(silver / "events.parquet") if (silver / "events.parquet").exists() else []
    trained = {k for k, r in registry.items() if r.get("in_training")}
    pool = {
        mod: sorted({m["species_key"] for m in media if m["modality"] == mod and m.get("species_key") in trained})
        or sorted(trained)
        for mod in ("audio", "image")
    }
    if not trained:
        raise ValueError("no species in training (registry.in_training): run silver on the public data first")
    by_id = {m["media_id"]: m for m in media}
    sel = {mid for mid, m in by_id.items() if _selected(m, placed, include_train)}

    # observations: inside each event, pair audio i with image sequence i; the rest stay single-modality
    groups: list[list[str]] = []
    seen: set[str] = set()
    for ev in events:
        auds = sorted(
            (x for x in ev["media_ids"] if x in sel and by_id[x]["modality"] == "audio"),
            key=lambda x: by_id[x].get("recorded_at") or "",
        )
        seqs = [[x for x in s if x in sel] for s in ev.get("image_sequences") or []]
        seqs = [s for s in seqs if s]
        for i in range(max(len(auds), len(seqs))):
            g = ([auds[i]] if i < len(auds) else []) + ([seqs[i][0]] if i < len(seqs) else [])
            groups.append(g)
            seen.update(g)
            if i < len(seqs):
                seen.update(seqs[i])  # later frames of a burst belong to the same observation
    groups += [[mid] for mid in sorted(sel - seen)]
    if max_obs:
        groups = groups[:max_obs]

    th = Thresholds()
    results, boxes, regions, truth, used = [], [], [], {}, set()
    for g in groups:
        ms = [by_id[x] for x in g]
        kinds = [_kind(m, trained) for m in ms]
        kind = "noise" if all(k == "noise" for k in kinds) else next((k for k in kinds if k != "noise"), "hard")
        true_key = next((m.get("species_key") for m in ms if m.get("species_key")), None)
        ops, noise_class = {}, None
        for m in ms:
            r = _rng("rehearse", m["media_id"])
            mod = m["modality"]
            q = quality.get(m["media_id"], {}).get("q_audio" if mod == "audio" else "q_image", 0.7)
            pl = pool[mod]
            ev: dict[str, float] = {}
            if kind == "known" and true_key in trained:
                ev[true_key] = r.uniform(18, 60)
                for o in r.sample([k for k in pl if k != true_key], min(2, len(pl) - 1)):
                    ev[o] = r.uniform(0, 4)
                nov, pn, en = r.uniform(0.02, 0.4), r.uniform(0.01, 0.2), r.uniform(0.05, 0.3)
            elif kind == "unfamiliar":
                for o in r.sample(pl, min(3, len(pl))):
                    ev[o] = r.uniform(0.5, 6)
                nov, pn, en = r.uniform(0.66, 0.95), r.uniform(0.02, 0.25), r.uniform(0.5, 0.9)
            elif kind == "noise":
                for o in r.sample(pl, min(2, len(pl))):
                    ev[o] = r.uniform(0, 2)
                nov, pn, en = r.uniform(0.2, 0.7), r.uniform(0.7, 0.98), r.uniform(0.5, 0.95)
                q = max(q, 0.5)  # a clean recording of rain is noise, not low quality (see REQUESTS.md)
                if mod == "audio":
                    qa = quality.get(m["media_id"], {})
                    noise_class = (
                        "rain"
                        if qa.get("rain_energy", 0) >= 0.5
                        else "wind"
                        if qa.get("wind_energy", 0) >= 0.4
                        else "other"
                    )
            else:
                for o in r.sample(pl, min(2, len(pl))):
                    ev[o] = r.uniform(2, 10)
                nov, pn, en = r.uniform(0.1, 0.5), r.uniform(0.05, 0.4), r.uniform(0.2, 0.7)
            ops[mod] = Opinion(True, float(q), en, ev, nov, pn)
            if mod == "audio" and kind != "noise":
                d = float(m.get("duration_s") or 5.0)
                regions.append(
                    {
                        "obs_media": m["media_id"],
                        "t0": 0.0,
                        "t1": round(min(d, 5.0), 3),
                        "f0": 1000,
                        "f1": 8000,
                        "label": true_key if kind == "known" else "unfamiliar call",
                        "score": round(r.uniform(0.6, 0.95), 3),
                    }
                )
            if mod == "image" and kind != "noise":
                boxes.append(
                    {
                        "media_id": m["media_id"],
                        "box_id": 0,
                        "x": 0.3,
                        "y": 0.3,
                        "w": 0.4,
                        "h": 0.4,
                        "label": "animal",
                        "score": round(r.uniform(0.6, 0.97), 3),
                    }
                )

        fo = fuse(ops, LAM, th)
        oid = obs_id_for(g)
        n = 2
        while oid in used:
            oid, n = f"{obs_id_for(g)}_{n}", n + 1
        used.add(oid)
        for reg in regions:
            if reg.get("obs_media") in g and "obs_id" not in reg:
                reg["obs_id"] = oid

        def mod_json(mod, ops=ops, fo=fo):
            o = ops[mod]
            s = sum(o.evidence.values()) + len(o.evidence) or 1
            top = sorted(((k, (v + 1) / s) for k, v in o.evidence.items()), key=lambda kv: -kv[1])[:3]
            return {
                "present": True,
                "quality": round(o.quality, 4),
                "energy_norm": round(o.energy_norm, 4),
                "weight": round(fo.weights[mod], 4),
                "evidence": {k: round(v, 4) for k, v in o.evidence.items()},
                "novelty": round(o.novelty, 4),
                "p_noise": round(o.p_noise, 4),
                "top": [{"species_key": k, "p": round(p, 4)} for k, p in top],
            }

        probs = sorted(fo.probs.items(), key=lambda kv: -kv[1])
        tot = sum(p for _, p in probs) or 1
        fused_top = [{"species_key": k, "p": round(p / tot, 4)} for k, p in probs[:3] if k != "_none"]
        pset = (
            [fused_top[0]["species_key"]]
            if fo.bucket == "known" and fused_top
            else [t["species_key"] for t in fused_top[:2]]
            if fo.bucket == "ambiguous"
            else []
        )
        first = ms[0]
        t = datetime.fromisoformat(first["recorded_at"]) if first.get("recorded_at") else None
        row = {
            "obs_id": oid,
            "media_ids": g,
            "event_id": f"ev_{first['site_id']}_{t:%Y%m%d%H%M}" if t else f"ev_{first['site_id']}_undated",
            "audio_opinion": mod_json("audio") if "audio" in ops else None,
            "image_opinion": mod_json("image") if "image" in ops else None,
            "tabular_opinion": None,
            "bucket": fo.bucket,
            "reason": fo.reason,
            "fused_top": fused_top,
            "prediction_set": pset,
            "conflict": round(fo.conflict, 4),
            "uncertainty": round(fo.uncertainty, 4),
            "novelty": round(fo.novelty, 4),
            "p_noise": round(fo.p_noise, 4),
            "closest_known_key": None,
            "closest_known_similarity": None,
            "would_resolve": fo.would_resolve,
            "co_occurrence_hint": fo.co_occurrence_hint,
            "taxonomy_json": None,
            "cluster_id": None,
            "novelty_rank": None,
            "cross_modal_support": 1.0 if len(ops) == 2 and kind != "hard" else 0.5,
            "weights": {k: round(v, 4) for k, v in fo.weights.items()},
            "noise_class": noise_class if fo.bucket == "noise" else None,
        }
        if fo.bucket == "unfamiliar" and fused_top:
            row["closest_known_key"] = fused_top[0]["species_key"]
            row["closest_known_similarity"] = round(_rng("sim", oid).uniform(0.3, 0.58), 3)
            reg_e = registry.get(true_key or "")
            if reg_e and reg_e.get("family"):
                row["taxonomy_json"] = {
                    "family": reg_e["family"],
                    "family_p": 0.7,
                    **({"genus": reg_e["genus"], "genus_p": 0.4} if reg_e.get("genus") else {}),
                    "source": "bioclip2" if "image" in ops else "animalclap",
                }
        results.append(row)
        truth[oid] = {"kind": kind, "true_key": true_key}

    # clusters: unfamiliar observations grouped by their (hidden) label, ≥ 3 members
    by_label = defaultdict(list)
    for row in results:
        if row["bucket"] == "unfamiliar" and truth[row["obs_id"]]["true_key"]:
            by_label[truth[row["obs_id"]]["true_key"]].append(row)
    clusters = []
    for i, (key, rows) in enumerate(sorted(by_label.items()), start=1):
        if len(rows) < 3:
            continue
        cid = f"clu_{i:03d}"
        for row in rows:
            row["cluster_id"] = cid
        reg_e = registry.get(key, {})
        clusters.append(
            {
                "cluster_id": cid,
                "obs_ids": [r["obs_id"] for r in rows],
                "size": len(rows),
                "bio_purity": 0.85,
                "artefact_p": 0.05,
                "novelty_mean": round(sum(r["novelty"] for r in rows) / len(rows), 4),
                "cross_modal_support": 0.5,
                "taxonomy_json": {"family": reg_e["family"], "family_p": 0.7, "source": "bioclip2"}
                if reg_e.get("family")
                else None,
            }
        )

    # map: anchors for trained species on a circle, observations near their top species / cluster
    keys = sorted(trained)
    anchors = [
        {
            "species_key": k,
            "x": round(6 * math.cos(2 * math.pi * i / len(keys)), 3),
            "y": round(6 * math.sin(2 * math.pi * i / len(keys)), 3),
        }
        for i, k in enumerate(keys)
    ]
    anc = {a["species_key"]: (a["x"], a["y"]) for a in anchors}
    cpos = {
        c["cluster_id"]: (_rng("c", c["cluster_id"]).uniform(-2.5, 2.5), _rng("cy", c["cluster_id"]).uniform(-2.5, 2.5))
        for c in clusters
    }
    map_points = []
    for row in results:
        r = _rng("map", row["obs_id"])
        cx, cy = cpos.get(row["cluster_id"]) or anc.get((row["fused_top"] or [{}])[0].get("species_key"), (0.0, 0.0))
        map_points.append(
            {"obs_id": row["obs_id"], "x": round(cx + r.gauss(0, 0.4), 3), "y": round(cy + r.gauss(0, 0.4), 3)}
        )

    # references: another observation of the same top species and modality
    by_top = defaultdict(list)
    for row in results:
        if row["bucket"] in ("known", "unfamiliar") and row["fused_top"]:
            mod = "audio" if row["audio_opinion"] else "image"
            by_top[(row["fused_top"][0]["species_key"], mod)].append(row["obs_id"])
    references = []
    for row in results:
        if row["bucket"] not in ("known", "unfamiliar") or not row["fused_top"]:
            continue
        mod = "audio" if row["audio_opinion"] else "image"
        key = row["fused_top"][0]["species_key"]
        others = [o for o in by_top[(key, mod)] if o != row["obs_id"]][:2]
        for j, ex in enumerate(others):
            sim = (
                row["closest_known_similarity"]
                if j == 0 and row["closest_known_similarity"]
                else round(0.9 - 0.15 * j, 3)
            )
            references.append(
                {"obs_id": row["obs_id"], "kind": mod, "ref_obs_id": ex, "species_key": key, "similarity": sim}
            )

    ml.mkdir(parents=True, exist_ok=True)
    out = []
    for r in results:
        out.append(
            {
                **{
                    k: v
                    for k, v in r.items()
                    if k not in ("audio_opinion", "image_opinion", "tabular_opinion", "fused_top", "weights")
                },
                "audio_opinion_json": r["audio_opinion"],
                "image_opinion_json": r["image_opinion"],
                "tabular_opinion_json": r["tabular_opinion"],
                "fused_top_json": r["fused_top"],
                "weights_json": r["weights"],
            }
        )
    write_parquet(ml / "results.parquet", out)
    write_parquet(ml / "boxes.parquet", boxes)
    write_parquet(ml / "regions.parquet", [{k: v for k, v in g.items() if k != "obs_media"} for g in regions])
    write_parquet(ml / "clusters.parquet", clusters)
    write_parquet(ml / "map.parquet", map_points)
    write_json(ml / "anchors.json", anchors)
    write_parquet(ml / "soundscape_detections.parquet", [])
    write_parquet(ml / "references.parquet", references)
    write_json(ml / "metrics.json", rehearsal_metrics(results, truth, th, LAM))
    split_file = data / "splits" / "split_hash.txt"
    split_hash = split_file.read_text().strip() if split_file.exists() else "rehearsal"
    write_json(
        ml / "registry.json",
        {
            "contract_version": "1.0",
            "export_id": f"rehearsal-{len(results)}",
            "seed": 2026,
            "split_hash": split_hash,
            "models": {"rehearsal-stub": "ooty_models_stub.rehearse (labels, not a model)"},
            "thresholds": th.__dict__,
            "lambda": LAM,
            "created_at": datetime.now(IST).isoformat(timespec="seconds"),
            "files": {f: sha256_file(ml / f) for f in FILES},
        },
    )
    buckets = defaultdict(int)
    for r in results:
        buckets[r["bucket"]] += 1
    return {
        "observations": len(results),
        "multimodal": sum(1 for g in groups if len(g) == 2),
        "clusters": len(clusters),
        "by_bucket": dict(buckets),
        "split_hash": split_hash,
        "out": str(ml),
        "note": read_json(ml / "registry.json")["models"],
    }


# ------------------------------------------------------------------ metrics measured on the rehearsal itself
def _auroc(pos: list[float], neg: list[float]) -> float:
    """Mann–Whitney AUROC (ties count half). 0.5 when a side is empty."""
    if not pos or not neg:
        return 0.5
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def _macro_f1(pairs: list[tuple[str, str]]) -> float:
    classes = {t for t, _ in pairs}
    if not classes:
        return 0.0
    f1s = []
    for c in classes:
        tp = sum(1 for t, p in pairs if t == c and p == c)
        fp = sum(1 for t, p in pairs if t != c and p == c)
        fn = sum(1 for t, p in pairs if t == c and p != c)
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return sum(f1s) / len(f1s)


def _entropy(counts) -> float:
    n = sum(counts)
    return -sum(c / n * math.log(c / n) for c in counts if c) if n else 0.0


def _ami(u: list[str], v: list[str]) -> float:
    """Adjusted mutual information (arithmetic-mean normalisation, as scikit-learn's default)."""
    from scipy.special import gammaln

    n = len(u)
    if n < 2:
        return 0.0
    ua, va = sorted(set(u)), sorted(set(v))
    if len(ua) == len(va) == 1 or len(ua) == len(va) == n:
        return 1.0
    cont = defaultdict(int)
    for x, y in zip(u, v, strict=True):
        cont[(x, y)] += 1
    a = {x: sum(1 for t in u if t == x) for x in ua}
    b = {y: sum(1 for t in v if t == y) for y in va}
    mi = sum(nij / n * math.log(n * nij / (a[x] * b[y])) for (x, y), nij in cont.items())
    emi = 0.0
    for ai in a.values():
        for bj in b.values():
            for nij in range(max(1, ai + bj - n), min(ai, bj) + 1):
                lg = (
                    gammaln(ai + 1)
                    + gammaln(bj + 1)
                    + gammaln(n - ai + 1)
                    + gammaln(n - bj + 1)
                    - gammaln(n + 1)
                    - gammaln(nij + 1)
                    - gammaln(ai - nij + 1)
                    - gammaln(bj - nij + 1)
                    - gammaln(n - ai - bj + nij + 1)
                )
                emi += nij / n * math.log(n * nij / (ai * bj)) * math.exp(lg)
    h = (_entropy(a.values()) + _entropy(b.values())) / 2
    return max(0.0, min(1.0, (mi - emi) / (h - emi))) if h - emi > 1e-12 else 1.0


def rehearsal_metrics(results: list[dict], truth: dict[str, dict], th: Thresholds, lam: float) -> dict:
    """Every number is computed from this export against its labels: it measures the label-stub, not a model.
    No near/far split exists in a rehearsal, so both open-set AUROCs are the same unknown-vs-known AUROC;
    there is no robustness sweep or ablation, so those lists are empty."""
    kind = {r["obs_id"]: truth[r["obs_id"]]["kind"] for r in results}
    true_key = {r["obs_id"]: truth[r["obs_id"]]["true_key"] for r in results}
    top = {r["obs_id"]: (r["fused_top"][0]["species_key"] if r["fused_top"] else None) for r in results}
    known = [r for r in results if kind[r["obs_id"]] == "known"]
    unknown = [r for r in results if kind[r["obs_id"]] == "unfamiliar"]
    k_pairs = [(true_key[r["obs_id"]], top[r["obs_id"]] or "-") for r in known]
    top1 = sum(t == p for t, p in k_pairs) / len(k_pairs) if k_pairs else 0.0

    pos, neg = [r["novelty"] for r in unknown], [r["novelty"] for r in known]
    if pos and neg:
        cut = sorted(pos)[max(0, int(0.05 * len(pos)) - 1)] if len(pos) > 1 else pos[0]  # keeps ≥ 95 % of unknowns
        fpr95 = sum(1 for x in neg if x >= cut) / len(neg)
    else:
        fpr95 = 0.0

    def open_label(r):
        return top[r["obs_id"]] if r["bucket"] == "known" and top[r["obs_id"]] else "unknown"

    o_pairs = [(true_key[r["obs_id"]], open_label(r)) for r in known] + [("unknown", open_label(r)) for r in unknown]
    fkr = sum(1 for r in unknown if r["bucket"] == "known") / len(unknown) if unknown else 0.0

    # discovery: unfamiliar items, true label vs cluster (unclustered = own singleton)
    u = [true_key[r["obs_id"]] or "?" for r in unknown]
    v = [r["cluster_id"] or f"single_{r['obs_id']}" for r in unknown]
    majority = {}
    for c in set(v):
        labels = [t for t, cc in zip(u, v, strict=True) if cc == c]
        majority[c] = max(set(labels), key=labels.count)
    new_ok = [(r["cluster_id"] is not None and majority[c] == t) for r, t, c in zip(unknown, u, v, strict=True)]
    acc_new = sum(new_ok) / len(new_ok) if new_ok else 0.0
    n_all = len(new_ok) + len(k_pairs)
    acc_all = (sum(new_ok) + top1 * len(k_pairs)) / n_all if n_all else 0.0

    bins = []
    for b in range(10):
        lo, hi = b / 10, (b + 1) / 10
        sel = [
            r
            for r in known
            if r["fused_top"] and (lo <= r["fused_top"][0]["p"] < hi or (b == 9 and r["fused_top"][0]["p"] == 1))
        ]
        if sel:
            acc = sum(top[r["obs_id"]] == true_key[r["obs_id"]] for r in sel) / len(sel)
            conf = sum(r["fused_top"][0]["p"] for r in sel) / len(sel)
            bins.append({"bin": b, "conf": round(conf, 4), "acc": round(acc, 4), "n": len(sel)})
    ece = sum(abs(b["conf"] - b["acc"]) * b["n"] for b in bins) / max(1, sum(b["n"] for b in bins))
    auroc = round(_auroc(pos, neg), 4)
    return {
        "known": {"macro_f1": round(_macro_f1(k_pairs), 4), "top1": round(top1, 4), "cmap": None},
        "open_set": {
            "auroc_near": auroc,
            "auroc_far": auroc,
            "fpr95": round(fpr95, 4),
            "oscr": None,
            "open_f1": round(_macro_f1(o_pairs), 4),
            "false_known_rate": round(fkr, 4),
        },
        "discovery": {
            "gcd_acc_all": round(acc_all, 4),
            "gcd_acc_old": round(top1, 4),
            "gcd_acc_new": round(acc_new, 4),
            "ami": round(_ami(u, v), 4) if u else 0.0,
        },
        "calibration": {"ece": round(min(1.0, ece), 4), "reliability": bins},
        "robustness": [],
        "ablations": [],
        "thresholds": th.__dict__,
        "lambda": lam,
        "item_scores": [
            {
                "id": r["obs_id"],
                "novelty": r["novelty"],
                "is_unknown": kind[r["obs_id"]] == "unfamiliar",
                "is_noise": kind[r["obs_id"]] == "noise",
                "p_noise": r["p_noise"],
                "true_bucket": {"known": "known", "unfamiliar": "unfamiliar", "noise": "noise", "hard": "ambiguous"}[
                    kind[r["obs_id"]]
                ],
            }
            for r in results
        ],
    }
