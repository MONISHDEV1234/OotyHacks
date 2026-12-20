"""ML boundary contract check (backend/backendDocs/03 § 5). Runs against the stub or the real `ooty_models`.

ML owner, before every hand-over:   python -m ooty_models_stub check --real --gold-ml data/gold/ml
Backend, at every checkpoint:       pytest backend/tests/contract
Each check returns (name, ok, detail); `run_checks` raises ContractFailed listing every failure."""

from __future__ import annotations

import inspect
import time
from dataclasses import fields, is_dataclass
from pathlib import Path

import numpy as np

STAGE_ORDER = (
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
)
INTERFACE = {
    "load": ["models_dir", "gold_ml_dir", "device"],
    "ready": [],
    "analyze": ["path", "meta"],
    "perturb_and_score": ["obs_id", "p"],
    "discovery_train": ["name", "positives", "negatives"],
    "discovery_scan": ["probe", "limit"],
    "discovery_register": ["probe"],
    "retrain_heads": ["labels"],
}
BUDGET_S = {
    "analyze": 30,
    "perturb_and_score": 5,
    "discovery_train": 10,
    "discovery_scan": 10,
    "discovery_register": 2,
    "retrain_heads": 60,
}


class ContractFailed(AssertionError):
    pass


def make_inputs(work: Path) -> dict[str, Path]:
    """The three fixture inputs of 03 § 5: a call clip, a camera-trap image, rain only."""
    import soundfile as sf
    from PIL import Image, ImageDraw

    work.mkdir(parents=True, exist_ok=True)
    sr = 32000
    t = np.arange(sr * 6) / sr
    r = np.random.default_rng(2026)
    call = 0.3 * np.sin(2 * np.pi * 3200 * t) * ((t % 0.5) < 0.12) + 0.01 * r.standard_normal(t.size)
    sf.write(work / "call_clip.wav", call.astype(np.float32), sr)
    rain = np.diff(np.concatenate([[0], r.standard_normal(t.size)])) * 0.2
    sf.write(work / "rain_only.wav", rain.astype(np.float32), sr)
    img = Image.fromarray((r.random((60, 80, 3)) * 90 + 40).astype(np.uint8)).resize((800, 600))
    ImageDraw.Draw(img).ellipse([300, 260, 520, 420], fill=(95, 70, 45))
    img.save(work / "trap_image.jpg", quality=90)
    return {"audio": work / "call_clip.wav", "image": work / "trap_image.jpg", "rain": work / "rain_only.wav"}


def meta_for(path: Path, modality: str, n: int) -> dict:
    """The `meta` dict the API's analyze job passes (backend/api/job_handlers.py; documented in 03 § 3)."""
    from ooty_data.gold.media import load_audio
    from ooty_data.silver.quality import audio_quality, image_quality

    meta = {
        "obs_id": f"obs_live_{n}",
        "media_id": f"{'aud' if modality == 'audio' else 'img'}_up{n}",
        "modality": modality,
        "original_name": path.name,
        "work_dir": str(path.parent),
    }
    if modality == "audio":
        y = load_audio(path)
        meta["quality"] = audio_quality(y)
        meta["duration_s"] = round(len(y) / 32000, 3)
    else:
        from PIL import Image

        with Image.open(path) as im:
            im.load()
            meta["quality"] = image_quality(im)
            meta["width"], meta["height"] = im.size
    return meta


def run_checks(models, mod, models_dir: str, gold_ml: Path, work: Path, device: str = "cuda") -> list[tuple]:
    """`mod` is the module that defines the dataclasses and ModelError (ooty_models or ooty_models_stub)."""
    from ooty_data.gold.validate import ExportRejected, check_result_row, validate_export
    from ooty_data.io import read_parquet

    out: list[tuple[str, bool, str]] = []
    slow: list[str] = []

    def check(name, fn):
        t = time.perf_counter()
        try:
            detail = fn() or ""
            out.append((name, True, detail))
        except Exception as e:  # noqa: BLE001
            out.append((name, False, f"{type(e).__name__}: {e}"))
        took = time.perf_counter() - t
        for fname, budget in BUDGET_S.items():
            if name.startswith(fname) and took > budget:
                slow.append(f"{name} took {took:.1f} s (budget {budget} s)")

    def interface():
        for cls in ("StageEvent", "ObservationResult", "Perturbation", "Probe", "Detection", "ModelError"):
            assert hasattr(mod, cls), f"module lacks {cls}"
        for c in ("StageEvent", "ObservationResult", "Perturbation", "Probe", "Detection"):
            assert is_dataclass(getattr(mod, c)), f"{c} is not a dataclass"
        assert {f.name for f in fields(mod.Perturbation)} >= {
            "snr_db",
            "noise_kind",
            "blur_sigma",
            "drop",
            "remove_location",
        }
        for fn, params in INTERFACE.items():
            sig = inspect.signature(getattr(models, fn))
            names = [p for p in sig.parameters if p != "self"]
            assert names[: len(params)] == params, f"{fn}{tuple(names)} != {tuple(params)}"

    check("interface", interface)

    def load():
        models.load(models_dir, str(gold_ml), device)
        r = models.ready()
        assert r.get("ok") is True, f"ready() = {r}"
        assert isinstance(r.get("vram_mb"), int) and isinstance(r.get("models"), dict)
        return f"vram {r['vram_mb']} MB, models {sorted(r['models'])}"

    check("load+ready", load)
    if not out[-1][1]:
        raise ContractFailed(_report(out))

    inputs = make_inputs(work)
    for n, (kind, path) in enumerate(inputs.items(), start=1):
        modality = "image" if kind == "image" else "audio"

        def analyze(path=path, modality=modality, n=n):
            meta = meta_for(path, modality, n)
            evs = list(models.analyze(str(path), meta))
            results = [e for e in evs if isinstance(e, mod.ObservationResult)]
            stages = [e for e in evs if isinstance(e, mod.StageEvent)]
            assert len(results) == 1, f"{len(results)} results (want exactly 1)"
            assert isinstance(evs[-1], mod.ObservationResult), "the result must come last"
            assert len(results) + len(stages) == len(evs), "only StageEvent and ObservationResult may be yielded"
            idx = [STAGE_ORDER.index(e.stage) for e in stages]
            assert idx == sorted(idx), f"stages out of order: {[e.stage for e in stages]}"
            assert all(e.status in ("started", "done", "error") for e in stages)
            res = results[0]
            assert res.obs_id == meta["obs_id"] == res.row["obs_id"]
            assert meta["media_id"] in res.row["media_ids"]
            check_result_row(res.row)
            leaked = [
                p for p in Path(meta["work_dir"]).parent.iterdir() if p.name not in (Path(meta["work_dir"]).name,)
            ]
            assert not leaked, f"files written outside work_dir: {leaked[:3]}"
            return f"{res.row['bucket']}/{res.row['reason']}, {len(stages)} stage events"

        check(f"analyze {kind}", analyze)

    def bad_input():
        empty = work / "empty.wav"
        empty.write_bytes(b"")
        try:
            list(models.analyze(str(empty), {**meta_for(inputs["audio"], "audio", 9), "original_name": "empty.wav"}))
        except mod.ModelError:
            return "ModelError raised"
        raise AssertionError("an empty file must raise ModelError")

    check("analyze rejects bad input", bad_input)

    rows = read_parquet(gold_ml / "results.parquet")
    both = [r for r in rows if r.get("audio_opinion_json") and r.get("image_opinion_json")]
    target = (both or rows)[0]["obs_id"]
    for label, p in (
        ("snr", mod.Perturbation(snr_db=5)),
        ("blur", mod.Perturbation(blur_sigma=2)),
        ("drop image", mod.Perturbation(drop=("image",))),
        ("remove location", mod.Perturbation(remove_location=True)),
    ):

        def perturb(p=p, label=label):
            res = models.perturb_and_score(target, p)
            check_result_row(res.row)
            if label == "drop image":
                op = res.row.get("image_opinion")
                assert op is None or op.get("present") is False, "dropped image must be absent or present=False"
            return res.row["bucket"]

        check(f"perturb_and_score {label}", perturb)

    clusters = read_parquet(gold_ml / "clusters.parquet") if (gold_ml / "clusters.parquet").exists() else []
    pos = clusters[0]["obs_ids"][:4] if clusters else [r["obs_id"] for r in rows[:4]]
    neg = [r["obs_id"] for r in rows if r["obs_id"] not in pos][:10]
    probe_box: dict = {}

    def train():
        pr = models.discovery_train("contract probe", pos, neg)
        assert isinstance(pr, mod.Probe) and pr.positives == pos and isinstance(pr.threshold, float)
        assert pr.val_auc is None or 0 <= pr.val_auc <= 1
        probe_box["p"] = pr
        return f"threshold {pr.threshold:.3f}"

    check("discovery_train", train)

    def scan():
        dets = models.discovery_scan(probe_box["p"], limit=50)
        assert len(dets) <= 50 and all(isinstance(d, mod.Detection) for d in dets)
        scores = [d.score for d in dets]
        assert scores == sorted(scores, reverse=True), "detections must be sorted by score"
        known = {r["obs_id"] for r in rows}
        assert all(d.obs_id in known for d in dets), "detections must reference archive observations"
        return f"{len(dets)} detections"

    def register():
        key = models.discovery_register(probe_box["p"])
        assert isinstance(key, str) and key
        return key

    if "p" in probe_box:
        check("discovery_scan", scan)
        check("discovery_register", register)

    def retrain():
        d = models.retrain_heads([{"obs_id": target, "action": "confirm"}])
        assert isinstance(d, dict) and d
        for k, v in d.items():
            assert len(v) == 2 and all(isinstance(x, int | float) for x in v), f"{k}: want (before, after)"
        return ", ".join(d)

    check("retrain_heads", retrain)

    def export_ok():
        try:
            validate_export(gold_ml, None)
        except ExportRejected as e:
            raise AssertionError(str(e)) from e
        return f"{len(rows)} result rows"

    check("export validation", export_ok)
    out += [(s, False, "over time budget") for s in slow]
    if not all(ok for _, ok, _ in out):
        raise ContractFailed(_report(out))
    return out


def _report(out) -> str:
    return "\n".join(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}" for name, ok, detail in out)
