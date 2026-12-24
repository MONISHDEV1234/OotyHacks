"""Deterministic stand-in for `ooty_models` (backend/backendDocs/03 § 3–4). No real model code.

Rules: file names containing `rain` → noise, `unknown` → unfamiliar, `blurry` → ambiguous/low_quality,
otherwise known. Stage delay from OOTY_STUB_DELAY (seconds, default 0.15).
"""

from __future__ import annotations

import copy
import hashlib
import math
import os
import random
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from ooty_models_stub.fusion import Opinion, fuse

Stage = Literal[
    "received",
    "quality",
    "noise_gate",
    "embeddings",
    "open_set",
    "fusion",
    "ecology",
    "taxonomy",
    "explanation",
    "done",
]


class ModelError(Exception):
    """User-facing model problem (bad input). The message is shown to the user."""


@dataclass
class StageEvent:
    stage: Stage
    status: Literal["started", "done", "error"]
    ms: int | None = None
    detail: str | None = None


@dataclass
class ObservationResult:
    obs_id: str
    row: dict


@dataclass
class Perturbation:
    snr_db: float | None = None
    noise_kind: Literal["rain", "wind"] = "rain"
    blur_sigma: float | None = None
    drop: tuple[str, ...] = ()
    remove_location: bool = False


@dataclass
class Probe:
    probe_id: str
    name: str
    positives: list[str]
    negatives: list[str]
    threshold: float
    val_auc: float | None


@dataclass
class Detection:
    obs_id: str
    score: float


@dataclass
class StubModels:
    world: object | None = None  # ooty_models_stub.world.World (fixtures mode)
    delay: float = field(default_factory=lambda: float(os.environ.get("OOTY_STUB_DELAY", "0.15")))
    _ready: bool = False
    _registered: dict[str, Probe] = field(default_factory=dict)

    # ------------------------------------------------------------ lifecycle
    def load(self, models_dir: str, gold_ml_dir: str, device: str = "cuda") -> None:
        if self.world is None:
            from ooty_models_stub.world import generate

            self.world = generate(
                int(os.environ.get("OOTY_STUB_SEED", "2026")), int(os.environ.get("OOTY_STUB_N", "600"))
            )
        self._rows = {r["obs_id"]: r for r in self.world.results}
        self._pos = {p["obs_id"]: (p["x"], p["y"]) for p in self.world.map_points if p["obs_id"] in self._rows}
        self._snr = {m["media_id"]: m["snr_db"] for m in self.world.media if m.get("snr_db") is not None}
        self._load_gold(Path(gold_ml_dir))
        self._ready = True

    def _load_gold(self, ml: Path) -> None:
        """Gold mode: also know the observations of the gold export (rehearsal or organiser data), so the
        Robustness Lab and the Discovery Loop work on them before the real models exist."""
        if not (ml / "results.parquet").exists():
            return
        from ooty_data.io import read_parquet

        for r in read_parquet(ml / "results.parquet"):
            row = {
                k.removesuffix("_json")
                if k.endswith("_opinion_json") or k in ("fused_top_json", "weights_json")
                else k: v
                for k, v in r.items()
            }
            self._rows.setdefault(row["obs_id"], row)
        if (ml / "map.parquet").exists():
            for m in read_parquet(ml / "map.parquet"):
                self._pos.setdefault(m["obs_id"], (m["x"], m["y"]))
        q = ml.parent.parent / "silver" / "quality.parquet"
        if q.exists():
            for x in read_parquet(q):
                if x.get("snr_db") is not None:
                    self._snr.setdefault(x["media_id"], x["snr_db"])

    def ready(self) -> dict:
        return {"ok": self._ready, "vram_mb": 0, "models": {"stub": "ooty_models_stub"}}

    def _sleep(self):
        if self.delay:
            time.sleep(self.delay)

    # ------------------------------------------------------------ analyze
    def analyze(self, path: str, meta: dict) -> Iterator[StageEvent | ObservationResult]:
        p = Path(path)
        if not p.exists() or p.stat().st_size == 0:
            raise ModelError("The file is empty or missing.")
        name = (meta.get("original_name") or p.name).lower()
        modality = meta.get("modality") or ("image" if p.suffix.lower() in (".jpg", ".jpeg", ".png") else "audio")
        r = random.Random(int(hashlib.sha1(p.read_bytes()[:65536], usedforsecurity=False).hexdigest(), 16))
        th = self.world.thresholds
        sp = [s for s in self.world.species if s["modality"] in (modality, "both")]
        kind = (
            "noise"
            if "rain" in name
            else "unfamiliar"
            if "unknown" in name
            else "low_quality"
            if "blurry" in name
            else "known"
        )
        for stage in ("quality", "noise_gate", "embeddings", "open_set", "fusion", "ecology", "taxonomy"):
            yield StageEvent(stage, "started")
            t = time.perf_counter()
            self._sleep()
            yield StageEvent(stage, "done", ms=int((time.perf_counter() - t) * 1000))
        q = meta.get("quality", {}).get("q_audio" if modality == "audio" else "q_image", 0.7)
        if kind == "low_quality":
            q = min(q, 0.1)
        elif kind == "noise":
            q = max(q, 0.5)  # documented name rule (03 § 4): "rain" → noise, not low_quality
        true = r.choice(sp)["key"]
        if kind == "known":
            ev, nov, pn, en = (
                {true: r.uniform(25, 60), r.choice(sp)["key"]: r.uniform(0, 3)},
                r.uniform(0.05, 0.3),
                0.05,
                0.15,
            )
        elif kind == "unfamiliar":
            ev, nov, pn, en = {true: r.uniform(2, 6)}, r.uniform(0.7, 0.95), 0.1, 0.8
        elif kind == "noise":
            ev, nov, pn, en = {true: r.uniform(0, 2)}, 0.4, r.uniform(0.8, 0.97), 0.8
        else:
            ev, nov, pn, en = {true: r.uniform(2, 8)}, 0.3, 0.2, 0.6
        op = Opinion(True, max(q, 0.0), en, ev, nov, pn)
        fo = fuse({modality: op}, self.world.lam, th)
        probs = sorted(fo.probs.items(), key=lambda kv: -kv[1])
        tot = sum(v for _, v in probs) or 1
        top = [{"species_key": k, "p": round(v / tot, 4)} for k, v in probs[:3]]
        s = sum(ev.values()) + len(ev)
        mtop = sorted(((k, (v + 1) / s) for k, v in ev.items()), key=lambda kv: -kv[1])[:3]
        opinion = {
            "present": True,
            "quality": round(op.quality, 4),
            "energy_norm": en,
            "weight": round(fo.weights[modality], 4),
            "evidence": {k: round(v, 4) for k, v in ev.items()},
            "novelty": round(nov, 4),
            "p_noise": round(pn, 4),
            "top": [{"species_key": k, "p": round(v, 4)} for k, v in mtop],
        }
        row = {
            "obs_id": meta["obs_id"],
            "media_ids": [meta["media_id"]],
            "event_id": "ev_live",
            "audio_opinion": opinion if modality == "audio" else None,
            "image_opinion": opinion if modality == "image" else None,
            "tabular_opinion": None,
            "bucket": fo.bucket,
            "reason": fo.reason,
            "fused_top": top,
            "prediction_set": [top[0]["species_key"]]
            if fo.bucket == "known"
            else [t["species_key"] for t in top[:2]]
            if fo.bucket == "ambiguous"
            else [],
            "conflict": round(fo.conflict, 4),
            "uncertainty": round(fo.uncertainty, 4),
            "novelty": round(fo.novelty, 4),
            "p_noise": round(fo.p_noise, 4),
            "closest_known_key": true if fo.bucket == "unfamiliar" else None,
            "closest_known_similarity": round((1 - fo.novelty) * r.uniform(0.92, 1.0), 3)
            if fo.bucket == "unfamiliar"
            else None,
            "would_resolve": fo.would_resolve,
            "co_occurrence_hint": fo.co_occurrence_hint,
            "taxonomy_json": None,
            "cluster_id": None,
            "novelty_rank": round(nov, 4),
            "cross_modal_support": 0.5,
            "weights": {k: round(v, 4) for k, v in fo.weights.items()},
            "regions": [],
            "boxes": [],
        }
        if fo.bucket == "unfamiliar":
            fam = next(x for x in self.world.species if x["key"] == true)["family"]
            row["taxonomy_json"] = {
                "family": fam,
                "family_p": round(r.uniform(0.55, 0.85), 3),
                "source": "animalclap" if modality == "audio" else "bioclip2",
            }
        if modality == "audio" and kind != "noise":
            dur = float(meta.get("duration_s", 5.0))
            t0 = round(r.uniform(0, max(0.1, dur / 3)), 2)
            row["regions"] = [
                {
                    "t0": t0,
                    "t1": round(min(dur, t0 + r.uniform(0.8, 2.5)), 2),
                    "f0": 1500.0,
                    "f1": 4200.0,
                    "label": true if fo.bucket == "known" else "unfamiliar call",
                    "score": 0.8,
                }
            ]
        if modality == "image" and kind != "noise":
            w, h = meta.get("width", 1280), meta.get("height", 720)
            row["boxes"] = [
                {
                    "x": round(w * 0.3),
                    "y": round(h * 0.4),
                    "w": round(w * 0.3),
                    "h": round(h * 0.35),
                    "label": "animal",
                    "score": 0.83,
                }
            ]
        yield ObservationResult(meta["obs_id"], row)

    # ------------------------------------------------------------ robustness
    def perturb_and_score(self, obs_id: str, p: Perturbation) -> ObservationResult:
        base = self._rows.get(obs_id)
        if base is None:
            raise ModelError(f"Unknown observation {obs_id}")
        row = copy.deepcopy(base)
        ops = {}
        for m in ("audio", "image"):
            o = row.get(f"{m}_opinion")
            if not o:
                continue
            q = o["quality"]
            en = o["energy_norm"]
            if m == "audio" and p.snr_db is not None:
                orig = next((self._snr[x] for x in row["media_ids"] if x in self._snr), 20)
                q = min(q, max(0.0, min(1.0, p.snr_db / 20.0)))
                en = min(1.0, en + max(0.0, (orig - p.snr_db) / 40.0))
            if m == "image" and p.blur_sigma:
                q = q * max(0.0, 1 - p.blur_sigma / 5)
                en = min(1.0, en + p.blur_sigma / 10)
            present = m not in p.drop
            ops[m] = Opinion(present, q, en, o["evidence"], o["novelty"], o["p_noise"])
            o.update({"present": present, "quality": round(q, 4), "energy_norm": round(en, 4)})
        fo = fuse(ops, self.world.lam, self.world.thresholds)
        for m in ops:
            row[f"{m}_opinion"]["weight"] = round(fo.weights[m], 4)
        probs = sorted(fo.probs.items(), key=lambda kv: -kv[1])
        tot = sum(v for _, v in probs) or 1
        row.update(
            {
                "bucket": fo.bucket,
                "reason": fo.reason,
                "conflict": round(fo.conflict, 4),
                "uncertainty": round(fo.uncertainty, 4),
                "novelty": round(fo.novelty, 4),
                "weights": {k: round(v, 4) for k, v in fo.weights.items()},
                "fused_top": [{"species_key": k, "p": round(v / tot, 4)} for k, v in probs[:3] if k != "_none"],
                "would_resolve": fo.would_resolve,
                "co_occurrence_hint": fo.co_occurrence_hint,
            }
        )
        if fo.bucket != "unfamiliar":
            row["closest_known_key"] = row["closest_known_similarity"] = None
        self._sleep()
        return ObservationResult(obs_id, row)

    # ------------------------------------------------------------ discovery loop
    def discovery_train(self, name: str, positives: list[str], negatives: list[str]) -> Probe:
        missing = [x for x in positives + negatives if x not in self._rows]
        if missing:
            raise ModelError(f"Unknown observations: {', '.join(missing[:5])}")
        self._sleep()
        pid = (
            "prb_" + hashlib.sha1(("|".join(sorted(positives)) + name).encode(), usedforsecurity=False).hexdigest()[:8]
        )
        return Probe(pid, name, list(positives), list(negatives), threshold=0.5, val_auc=0.91)

    def discovery_scan(self, probe: Probe, limit: int = 500) -> list[Detection]:
        pts = [self._pos[x] for x in probe.positives if x in self._pos]
        if not pts:
            return []
        cx, cy = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
        spread = max(0.4, max(math.dist((cx, cy), q) for q in pts))
        out = []
        for oid, (x, y) in self._pos.items():
            score = math.exp(-((math.dist((cx, cy), (x, y)) / (1.5 * spread)) ** 2))
            if score >= probe.threshold:
                out.append(Detection(oid, round(score, 4)))
        self._sleep()
        return sorted(out, key=lambda d: -d.score)[:limit]

    def discovery_register(self, probe: Probe) -> str:
        key = "new_" + re.sub(r"[^a-z0-9]+", "_", probe.name.lower()).strip("_")[:30]
        self._registered[key] = probe
        return key

    def retrain_heads(self, labels: list[dict]) -> dict:
        self._sleep()
        return {"macro_f1": (0.81, round(0.81 + min(0.03, 0.002 * len(labels)), 3))}


def load_models(kind: str = "stub", world=None):
    """Factory used by the API (`OOTY_MODELS=stub|real`)."""
    if kind == "real":
        import ooty_models  # the ML owner's package (backend/backendDocs/03 § 3)

        return ooty_models.Models()
    return StubModels(world=world)
