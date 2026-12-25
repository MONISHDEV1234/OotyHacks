"""The functions the dashboard calls while someone is using it.

One upload, one answer: the same frozen networks, heads, cuts and rules as in the tests. Changes in the Robustness Lab
are made to the photo or recording itself, which is then read again; nothing is guessed from the old answer.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from ooty_data.io import read_json, read_parquet
from ooty_models import discover
from ooty_models_stub import Detection, ModelError, ObservationResult, Perturbation, Probe, StageEvent
from ooty_models_stub.fusion import LOW_QUALITY, Opinion, Thresholds, fuse

CONFIG_ROOT = Path(__file__).resolve().parents[2]
EMB = {"audio": "audio_perch", "image": "image_bioclip"}


class Models:
    def __init__(self):
        self._ready = False

    # ------------------------------------------------------------ start
    def load(self, models_dir: str, gold_ml_dir: str, device: str = "cuda") -> None:
        import torch

        from ooty_audio.embed import Perch
        from ooty_audio.head import Head as SoundHead
        from ooty_audio.noise import FILE, NoiseKind
        from ooty_models.archive import read
        from ooty_models.export import photo_cuts, sound_cuts
        from ooty_photo.embed import Reader
        from ooty_photo.head import Head as PhotoHead

        self.root, self.ml = CONFIG_ROOT, Path(gold_ml_dir)
        cfg = read(self.root, "dashboard")
        self.p_cfg, self.a_cfg = read(self.root, "photo"), read(self.root, "audio")
        self.th, self.lam, self.seed = Thresholds(**cfg["thresholds"]), cfg["lambda"], cfg["seed"]
        self.reader, self.perch = Reader(self.p_cfg, self.root), Perch(self.a_cfg, self.root)
        self.photo = PhotoHead.load(self.root / self.p_cfg["work"] / "head.npz")
        self.sound = SoundHead.load(self.root / self.a_cfg["work"] / "head.npz")
        self.noise_kind = NoiseKind.load(self.root / self.a_cfg["work"] / FILE)
        self.cuts = {"image": photo_cuts(self.photo), "audio": sound_cuts(self.sound)}
        from ooty_taxon.place import Placer

        self.placer = Placer(self.root, "image")
        self.sound_placer = Placer(self.root, "audio")
        from ooty_wide.names import PhotoNames, SoundNames

        self.wide = PhotoNames.installed(self.root / "data/wide")
        self.wide_sound = SoundNames.installed(self.root / "data/wide")
        self.place, self.place_rules = None, {}
        rules = self.root / "data/place/rules.json"
        if rules.exists():  # place check: built by `python -m ooty_place download` and `fit`
            import json

            from ooty_place.rule import Place

            self.place = Place(read(self.root, "place"), self.root)
            self.place_rules = json.loads(rules.read_text())
        self.cuda = torch.cuda.is_available()
        self.new: dict[str, tuple[str, np.ndarray, float, float]] = {}  # classes added in the Discovery Loop
        self.bank = None
        self._archive()
        with tempfile.TemporaryDirectory() as d:  # the first call is slow: make it here
            from PIL import Image

            Image.new("RGB", (640, 480), (90, 110, 80)).save(Path(d) / "warm.jpg")
            self.reader([Path(d) / "warm.jpg"])
        self.perch(np.zeros((1, 160000), np.float32))
        self._ready = True

    def _archive(self) -> None:
        self.rows: dict[str, dict] = {}
        self.media: dict[str, dict] = {}
        self.at: dict[str, tuple[str, int]] = {}
        self.x: dict[str, np.ndarray] = {}
        self.ids: dict[str, list[str]] = {}
        if not (self.ml / "results.parquet").exists():
            return
        from ooty_data.gold.validate import plain_row

        self.rows = {r["obs_id"]: plain_row(r) for r in read_parquet(self.ml / "results.parquet")}
        silver = self.ml.parent.parent / "silver" / "media.parquet"
        self.media = {m["media_id"]: m for m in read_parquet(silver)} if silver.exists() else {}
        for kind, name in EMB.items():
            f = self.ml / "emb" / f"{name}.f16.npy"
            if not f.exists():
                continue
            self.x[kind] = discover.unit(np.load(f).astype(np.float32))
            self.ids[kind] = [r["obs_id"] for r in read_parquet(self.ml / "emb" / f"{name}.index.parquet")]
            self.at |= {o: (kind, i) for i, o in enumerate(self.ids[kind])}

    def ready(self) -> dict:
        vram = 0
        if self._ready and self.cuda:
            import torch

            vram = int(torch.cuda.memory_reserved() // 2**20)
        names = {"photo": "MegaDetector v6 + BioCLIP 2.5 + our head", "audio": "Perch 2.0 + our head"}
        return {"ok": self._ready, "vram_mb": vram, "models": names if self._ready else {}}

    # ------------------------------------------------------------ one photo or recording
    def _photo(
        self, path: Path, quality: float, size: tuple[int, int] | None = None, at: tuple = (None, None)
    ) -> tuple[dict, np.ndarray]:
        from ooty_models.opinion import answers, row
        from ooty_photo.embed import animal_features

        try:
            found, views = self.reader([path])
        except OSError as e:
            raise ModelError("The photo cannot be read.") from e
        f, x = found.iloc[0], animal_features(views)
        p = found.p_animal.to_numpy()
        a = answers(
            self.photo.decide(x, p),
            self.photo.species(self.photo.raw(x, p)),
            self.photo.classes,
            "any_animal",
            None if self.wide else self.placer,
            x,
        )[0]
        if self.wide and a.bucket in ("unfamiliar", "ambiguous"):
            a.family = self.wide(x[0], *at)
        person = f.p_person > 0.5 and f.p_person > f.p_animal
        if person:  # a person is never named, boxed or described
            raise ModelError("A person may be visible in this photo. It was not analysed.")
        r = row(a, self.cuts["image"], "image", quality, self.th, self.lam)
        r["regions"], r["boxes"] = [], []
        if size and r["bucket"] != "noise" and np.isfinite(f.x0):
            w, h = size
            r["boxes"] = [
                {"x": round(f.x0 * w, 1), "y": round(f.y0 * h, 1), "w": round((f.x1 - f.x0) * w, 1),
                 "h": round((f.y1 - f.y0) * h, 1), "label": "animal", "score": round(float(f.p_animal), 4)}
            ]  # fmt: skip
        return r, x[0]

    def _windows(self, path: Path) -> tuple[np.ndarray, np.ndarray, float]:
        from ooty_audio.embed import decode, windows

        e = self.a_cfg["encoder"]
        try:
            y = decode(path, e["rate"], e["seconds"] * e["most_windows"])
        except (ValueError, OSError, subprocess.SubprocessError) as err:
            raise ModelError("The recording cannot be read or is empty.") from err
        w, start = windows(y, e["rate"] * e["seconds"], e["most_windows"])
        return w, start / e["rate"], len(y) / e["rate"]

    def _sound(
        self, w: np.ndarray, start: np.ndarray, length: float, quality: float, at: tuple = (None, None)
    ) -> tuple[dict, np.ndarray]:
        from ooty_audio.head import Bag
        from ooty_models.export import mean_window, region
        from ooty_models.opinion import answers, row

        f = self.perch(w, labels=True)
        x = discover.unit(f["x"].astype(np.float32))
        b = Bag(x, f["own"], f["rest"], np.zeros(len(x), int), 1)
        d, s = self.sound.decide(b), self.sound.species(b)
        a = answers(d, s, self.sound.classes, "alive", self.sound_placer, [f["z"]])[0]
        if self.wide_sound and a.bucket in ("unfamiliar", "ambiguous"):
            a.family = self.wide_sound(x, f["z"], *at)
        r = row(a, self.cuts["audio"], "audio", quality, self.th, self.lam)
        r["boxes"], r["regions"] = [], []
        if r["bucket"] == "noise":
            r["noise_class"] = self.noise_kind(mean_window(b))[0] if self.noise_kind else None
        else:
            y = np.zeros(int(length * 32000) + 160000, np.float32)
            for i, s in enumerate(start):
                y[int(s * 32000) : int(s * 32000) + w.shape[1]] = w[i]
            r["regions"] = [region(self.sound, b, start, length, y, a.names[0], r["bucket"] == "known")]
        return r, mean_window(b)[0]

    def analyze(self, path: str, meta: dict) -> Iterator[StageEvent | ObservationResult]:
        p, kind = Path(path), meta["modality"]
        if not p.exists() or p.stat().st_size == 0:
            raise ModelError("The file is empty or missing.")
        t = time.perf_counter()

        def took() -> int:
            nonlocal t
            now = time.perf_counter()
            ms, t = int((now - t) * 1000), now
            return ms

        yield StageEvent("quality", "done", ms=0, detail="measured before")
        yield StageEvent("noise_gate", "started")
        q = meta["quality"]
        if kind == "audio":
            r, x = self._sound(*self._windows(p), q["q_audio"], (meta.get("lat"), meta.get("lon")))
        else:
            r, x = self._photo(p, q["q_image"], (meta["width"], meta["height"]), (meta.get("lat"), meta.get("lon")))
        yield StageEvent("noise_gate", "done", ms=0, detail=f"noise {r['p_noise']:.2f}")  # read from the same features
        yield StageEvent(
            "embeddings", "done", ms=took(), detail="Perch 2.0" if kind == "audio" else "MegaDetector v6, BioCLIP 2.5"
        )
        yield StageEvent("open_set", "done", ms=took(), detail=f"novelty {r['novelty']:.2f}")
        yield StageEvent("fusion", "done", ms=took(), detail="one kind of evidence")
        self.place_check(r, meta, (kind,))
        for key, (k, w, bias, cut) in self.new.items():
            if k == kind and r["bucket"] != "noise" and 1 / (1 + np.exp(-(x @ w + bias))) >= cut:
                r["cluster_hint"] = key
        r |= {"obs_id": meta["obs_id"], "media_ids": [meta["media_id"]], "event_id": "ev_live"}
        yield ObservationResult(meta["obs_id"], r)

    def place_check(self, r: dict, meta: dict, kinds: tuple[str, ...]) -> None:
        """A name given far from every wild record of that species is withdrawn: the answer becomes ambiguous,
        with a range_anomaly flag. Only when the uploader gave a location (rule chosen on validation files).
        A recording and a photo sent together are checked again on the name they give together."""
        lat, lon = meta.get("lat"), meta.get("lon")
        if self.place is None or r["bucket"] != "known" or lat is None or lon is None or not r["fused_top"]:
            return
        name = r["fused_top"][0]["species_key"]
        checks = [self.place.check(k, name, float(lat), float(lon), 0, self.place_rules.get(k) or {}) for k in kinds]
        km = next((c[1] for c in checks if c[0] is not None), None)
        if km is None:
            return
        r.update(
            bucket="ambiguous",
            reason="conflict",
            prediction_set=[t["species_key"] for t in r["fused_top"][:2]],
            place_flag="range_anomaly",
            place_km=round(km),
        )

    # ------------------------------------------------------------ Robustness Lab
    def _noise(self, kind: str) -> np.ndarray:
        """Rain or wind from the noise collection: test clips only, never heard in training."""
        if self.bank is None:
            from ooty_audio.embed import decode, esc50, noise_reader

            m, get = esc50(self.a_cfg, self.root), noise_reader(self.a_cfg, self.root)
            self.bank = {}
            for k in ("rain", "wind"):
                r = m[(m.species == k) & (m.split == "test")].iloc[0]
                self.bank[k] = np.resize(decode(get(r), 32000, 5), 160000)
        return self.bank[kind]

    def perturb_and_score(self, obs_id: str, p: Perturbation) -> ObservationResult:
        base = self.rows.get(obs_id)
        if base is None:
            raise ModelError(f"Unknown observation {obs_id}")
        kind = "audio" if base.get("audio_opinion") else "image"
        keep = {k: base[k] for k in ("obs_id", "media_ids", "event_id", "cluster_id")}
        if kind in p.drop:  # nothing is left to judge
            o = {**base[f"{kind}_opinion"], "present": False, "weight": 0.0}
            f = fuse({kind: Opinion(False, o["quality"])}, self.lam, self.th)
            gone = {
                f"{kind}_opinion": o,
                "bucket": f.bucket,
                "reason": f.reason,
                "fused_top": [],
                "weights": {kind: 0.0},
            }
            clear = dict.fromkeys(("closest_known_key", "closest_known_similarity", "noise_class"))
            level = {"uncertainty": round(f.uncertainty, 4), "novelty": 0.0, "conflict": 0.0, "p_noise": 0.0}
            return ObservationResult(obs_id, {**base, **gone, **clear, **level, "would_resolve": f.would_resolve})
        if not (p.snr_db is not None and kind == "audio") and not (p.blur_sigma and kind == "image"):
            return ObservationResult(obs_id, dict(base))  # a removed place changes the ecology flags only
        path = self.root / self.media[base["media_ids"][0]]["path"]
        if kind == "audio":
            from ooty_audio.embed import add_noise

            w, start, length = self._windows(path)
            w = np.stack([add_noise(v, self._noise(p.noise_kind), p.snr_db) for v in w]).astype(np.float32)
            r, _ = self._sound(w, start, length, min(1.0, max(LOW_QUALITY, p.snr_db / 20)))
        else:
            from PIL import Image, ImageFilter

            from ooty_data.silver.quality import image_quality

            with tempfile.TemporaryDirectory() as d, Image.open(path) as im:
                worse = im.convert("RGB").filter(ImageFilter.GaussianBlur(p.blur_sigma))
                worse.save(Path(d) / "blurred.jpg", quality=95)
                r, _ = self._photo(Path(d) / "blurred.jpg", image_quality(worse)["q_image"])
        return ObservationResult(obs_id, {**r, **keep})

    # ------------------------------------------------------------ Discovery Loop
    def _one_kind(self, ids: list[str]) -> tuple[str, np.ndarray]:
        missing = [o for o in ids if o not in self.at]
        if missing:
            raise ModelError(f"Unknown observations: {', '.join(missing[:5])}")
        kinds = {self.at[o][0] for o in ids}
        if len(kinds) != 1:
            raise ModelError("Pick only photos or only recordings: they are compared in different ways.")
        return kinds.pop(), np.array([self.at[o][1] for o in ids], int)

    def _fit(self, positives: list[str], negatives: list[str]):
        kind, pos = self._one_kind(positives)
        neg = np.array([self.at[o][1] for o in negatives if o in self.at and self.at[o][0] == kind], int)
        return kind, discover.probe(self.x[kind], pos, neg, self.seed)

    def discovery_train(self, name: str, positives: list[str], negatives: list[str]) -> Probe:
        _, (_, _, cut, auc) = self._fit(positives, negatives)
        key = hashlib.sha256("|".join([name, *sorted(positives), "", *sorted(negatives)]).encode()).hexdigest()[:8]
        return Probe(f"prb_{key}", name, list(positives), list(negatives), threshold=cut, val_auc=auc)

    def discovery_scan(self, probe: Probe, limit: int = 500) -> list[Detection]:
        kind, (w, bias, _, _) = self._fit(probe.positives, probe.negatives)
        s = 1 / (1 + np.exp(-(self.x[kind] @ w + bias)))
        order = [i for i in np.argsort(-s, kind="stable") if s[i] >= probe.threshold][:limit]
        return [Detection(self.ids[kind][i], round(float(s[i]), 4)) for i in order]

    def discovery_register(self, probe: Probe) -> str:
        kind, (w, bias, _, _) = self._fit(probe.positives, probe.negatives)
        key = "new_" + (re.sub(r"[^a-z0-9]+", "_", probe.name.lower()).strip("_")[:30] or "class")
        self.new[key] = kind, w, bias, probe.threshold
        return key

    def retrain_heads(self, labels: list[dict]) -> dict:
        """The heads stay as tested. A person's labels are kept by the backend for the next training round."""
        m = read_json(self.ml / "metrics.json")["known"]
        return {"macro_f1": (m["macro_f1"], m["macro_f1"]), "top1": (m["top1"], m["top1"])}
