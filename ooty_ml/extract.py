"""Feature extraction for predict: encoders run once per file content, results are cached.

Audio: Perch 2 window embeddings + Perch's own top-20 labels per window + audio quality.
Image: MegaDetector box, BioCLIP 2 crop embedding + image quality.
The cache is keyed by the SHA-1 of the file bytes and an encoder tag, so renamed or copied files
reuse it and a change of encoder settings never reads stale features.

Speed-ups (step 1 of the tree + loop design):
  * cache        — a second run over the same files skips every encoder;
  * image batch  — files are loaded / cropped / quality-scored in a thread pool and BioCLIP runs
                   on batches of crops;
  * early stop   — optional: long audio is encoded in chunks of windows and stops once the
                   decision callback says the clip is settled.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import torch
from PIL import Image

from ooty_ml.encoders import l2_normalize
from ooty_ml.t2_embed import (
    _crop_with_margin,
    _load_audio_mono,
    _slice_windows,
    compute_audio_quality,
    compute_image_quality,
)

AUDIO_TAG = "perch2|w5.0|h2.5|max12|top20|v1"
IMAGE_TAG = "mdv6|ani>=0.20|crop0.10|bioclip2|v1"
PERCH_TOP = 20
MD_MIN_CONF = 0.20
CHUNK = 4  # windows per Perch call when early stop is on


def file_sha1(p: Path) -> str:
    h = hashlib.sha1()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class FeatureCache:
    """One .npz per (kind, file content). `root=None` disables caching."""

    def __init__(self, root: Path | None):
        self.root = root

    def _path(self, kind: str, tag: str, sha: str) -> Path:
        t = hashlib.sha1(tag.encode()).hexdigest()[:8]
        return self.root / kind / t / sha[:2] / f"{sha}.npz"  # type: ignore[operator]

    def get(self, kind: str, tag: str, sha: str) -> dict[str, Any] | None:
        if self.root is None:
            return None
        p = self._path(kind, tag, sha)
        if not p.exists():
            return None
        try:
            with np.load(p, allow_pickle=False) as z:
                return {k: z[k] for k in z.files}
        except Exception:  # noqa: BLE001 — a corrupt cache entry is just a miss
            return None

    def put(self, kind: str, tag: str, sha: str, feat: dict[str, Any]) -> None:
        if self.root is None:
            return
        p = self._path(kind, tag, sha)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.stem + ".tmp.npz")
        np.savez(tmp, **{k: np.asarray(v) for k, v in feat.items()})
        tmp.replace(p)


def default_cache(cfg) -> FeatureCache:
    return FeatureCache(cfg.gold_dir.parent / "feature_cache")


# ----------------------------------------------------------------------------- audio


def _audio_quality_vec(q: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    keys = sorted(k for k, v in q.items() if isinstance(v, (int, float, bool, np.floating, np.integer)))
    return np.array(keys), np.array([float(q[k]) for k in keys], dtype=np.float64)


def extract_audio(
    paths: list[Path],
    cache: FeatureCache,
    *,
    early_stop: Callable[[np.ndarray, np.ndarray], bool] | None = None,
    workers: int = 4,
    log: Callable[[str], None] | None = None,
) -> list[dict[str, Any]]:
    """Return one feature dict per path (same order).

    keys: emb [W,1536] (L2-normalised), perch_idx [W,20], perch_val [W,20], win_start [W],
          q_keys / q_vals (audio quality), n_windows_total, early_stopped.
    """
    from ooty_ml.encoders import load_perch2_onnx

    tag = AUDIO_TAG + ("|es" if early_stop else "")
    out: list[dict[str, Any] | None] = [None] * len(paths)
    shas = _hash_all(paths, workers)
    todo = []
    for i, (p, sha) in enumerate(zip(paths, shas)):
        hit = cache.get("audio", tag, sha)
        if hit is None and early_stop is not None:
            hit = cache.get("audio", AUDIO_TAG, sha)  # a full extraction is always a valid answer
        if hit is not None:
            out[i] = hit
        else:
            todo.append(i)
    if log:
        log(f"audio: {len(paths) - len(todo)} cached, {len(todo)} to encode")
    if todo:
        p2 = load_perch2_onnx()

        def _load(i: int):
            y = _load_audio_mono(paths[i], 32000)
            return i, y, compute_audio_quality(y, 32000), _slice_windows(y, 32000, win_s=5.0, hop_s=2.5, max_windows=12)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            for i, _y, q, wins in ex.map(_load, todo):
                x = np.stack([w[1] for w in wins]).astype(np.float32)
                step = CHUNK if early_stop is not None else len(x)
                embs, idxs, vals = [], [], []
                stopped = False
                for s in range(0, len(x), step):
                    e, lab = p2.ort_session.run(["embedding", "label"], {"inputs": x[s : s + step]})
                    top = np.argsort(-lab, axis=1)[:, :PERCH_TOP]
                    embs.append(l2_normalize(e))
                    idxs.append(top.astype(np.int32))
                    vals.append(np.take_along_axis(lab, top, axis=1).astype(np.float32))
                    if early_stop is not None and s + step < len(x) and early_stop(np.concatenate(embs), np.concatenate(idxs)):
                        stopped = True
                        break
                emb = np.concatenate(embs).astype(np.float32)
                qk, qv = _audio_quality_vec(q)
                feat = {
                    "emb": emb,
                    "perch_idx": np.concatenate(idxs),
                    "perch_val": np.concatenate(vals),
                    "win_start": np.array([w[0] for w in wins[: len(emb)]], dtype=np.float32),
                    "q_keys": qk,
                    "q_vals": qv,
                    "n_windows_total": np.int32(len(x)),
                    "early_stopped": np.bool_(stopped),
                }
                cache.put("audio", AUDIO_TAG if not stopped else tag, shas[i], feat)
                out[i] = feat
        del p2
    return out  # type: ignore[return-value]


def audio_quality(feat: dict[str, Any]) -> dict[str, float]:
    return {str(k): float(v) for k, v in zip(feat["q_keys"], feat["q_vals"])}


# ----------------------------------------------------------------------------- images


def _hash_all(paths: list[Path], workers: int) -> list[str]:
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        return list(ex.map(file_sha1, paths))


def _batches(xs: list[int], n: int) -> Iterable[list[int]]:
    for s in range(0, len(xs), n):
        yield xs[s : s + n]


def extract_image(
    paths: list[Path],
    cache: FeatureCache,
    *,
    device: str,
    batch_size: int = 32,
    workers: int = 8,
    log: Callable[[str], None] | None = None,
    cfg=None,
) -> list[dict[str, Any]]:
    """Return one feature dict per path (same order).

    keys: emb [768] (L2-normalised), box [4], md_conf, no_det, width, height, q_keys / q_vals.
    """
    from ooty_ml.encoders import load_bioclip2, load_megadetector

    out: list[dict[str, Any] | None] = [None] * len(paths)
    shas = _hash_all(paths, workers)
    todo = []
    for i, sha in enumerate(shas):
        hit = cache.get("image", IMAGE_TAG, sha)
        if hit is not None:
            out[i] = hit
        else:
            todo.append(i)
    if log:
        log(f"image: {len(paths) - len(todo)} cached, {len(todo)} to encode")
    if not todo:
        return out  # type: ignore[return-value]

    md = load_megadetector(device=device)
    b2, preprocess = load_bioclip2(cfg.pretrained_dir, device=device)

    def _load(i: int):
        with Image.open(paths[i]) as raw:
            pil = raw.convert("RGB")
        return pil, np.asarray(pil)

    def _prep(args):
        pil, box, conf, no_det = args
        crop = pil if no_det else _crop_with_margin(pil, box, margin=0.10)
        barea = ((box[2] - box[0]) * (box[3] - box[1])) / max(1.0, float(pil.width * pil.height))
        q = compute_image_quality(crop, conf, 0.0 if no_det else barea)
        return q, preprocess(crop)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        nxt = ex.map(_load, todo[:batch_size])
        for bstart in range(0, len(todo), batch_size):
            ids = todo[bstart : bstart + batch_size]
            loaded = list(nxt)
            if bstart + batch_size < len(todo):  # prefetch the next batch while the GPU works
                nxt = ex.map(_load, todo[bstart + batch_size : bstart + 2 * batch_size])
            dets = []
            for pil, arr in loaded:
                det = md.single_image_detection(arr)
                d = det.get("detections")
                box = [0.0, 0.0, float(pil.width), float(pil.height)]
                conf, no_det = 0.0, True
                if d is not None and len(d.xyxy) > 0:
                    cls_ids = d.class_id if d.class_id is not None else np.zeros(len(d.xyxy), dtype=int)
                    confs = d.confidence if d.confidence is not None else np.ones(len(d.xyxy))
                    ani = [j for j, c in enumerate(cls_ids) if int(c) == 0 and float(confs[j]) >= MD_MIN_CONF]
                    if ani:
                        bj = max(ani, key=lambda j: float(confs[j]))
                        box = [float(v) for v in d.xyxy[bj]]
                        conf, no_det = float(confs[bj]), False
                dets.append((pil, box, conf, no_det))
            prepped = list(ex.map(_prep, dets))
            x = torch.stack([t for _, t in prepped]).to(device)
            if device == "cuda":
                x = x.half()
            with torch.no_grad():
                embs = l2_normalize(b2.encode_image(x).float().cpu().numpy())
            for k, i in enumerate(ids):
                pil, box, conf, no_det = dets[k]
                qk, qv = _audio_quality_vec(prepped[k][0])
                feat = {
                    "emb": embs[k].astype(np.float32),
                    "box": np.array(box, dtype=np.float32),
                    "md_conf": np.float32(conf),
                    "no_det": np.bool_(no_det),
                    "width": np.int32(pil.width),
                    "height": np.int32(pil.height),
                    "q_keys": qk,
                    "q_vals": qv,
                }
                cache.put("image", IMAGE_TAG, shas[i], feat)
                out[i] = feat
    del md, b2
    return out  # type: ignore[return-value]


def image_quality(feat: dict[str, Any]) -> dict[str, float]:
    return audio_quality(feat)
