"""Gold refinements that need the ML export (backend/backendDocs/02 § 4).

apply_box_coverage   q_image = blur·brightness_ok·(0.5 + 0.5·min(coverage/0.05, 1)) with coverage = Σ animal box
                     area / frame area (boxes in pixels, 03 § 2), capped 0–1. Only when boxes.parquet exists: then
                     every image went through the detector, so an image without animal boxes has coverage 0.
                     Display and priority only: the ML fusion weights are not recomputed.
embedding_duplicates cosine > 0.98 between media embeddings (mean over windows/boxes, L2-normalised), same
                     modality. Keep order and the cross-split rule are silver's (02 § 2.3): the kept item is the
                     first by keep_order; a pair spanning splits is reported, never auto-fixed.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import numpy as np

from ooty_data.io import read_parquet
from ooty_data.silver.dedup import keep_order

EMB_COSINE = 0.98
COVERAGE_FULL = 0.05
EMB_FILES = {"audio": "audio_perch", "image": "image_bioclip"}


def apply_box_coverage(quality: dict[str, dict], media: dict[str, dict], boxes: list[dict]) -> int:
    """Updates quality rows of images in place. Returns how many images were updated."""
    area = defaultdict(float)
    for b in boxes:
        if b.get("label") == "animal":
            area[b["media_id"]] += max(0.0, float(b["w"])) * max(0.0, float(b["h"]))
    n = 0
    for mid, m in media.items():
        q = quality.get(mid)
        if m["modality"] != "image" or not q or q.get("blur") is None:
            continue
        frame = float(m.get("width") or 0) * float(m.get("height") or 0)
        cov = min(1.0, area[mid] / frame) if frame > 0 else 0.0
        brightness_ok = 1.0 - abs(float(q.get("brightness") or 0.0) - 0.5)
        q["box_coverage"] = round(cov, 5)
        q["q_image"] = round(float(q["blur"]) * brightness_ok * (0.5 + 0.5 * min(cov / COVERAGE_FULL, 1.0)), 4)
        n += 1
    return n


def media_embeddings(ml: Path, modality: str, keep: set[str] | None = None) -> tuple[list[str], np.ndarray]:
    """Mean embedding per media id, L2-normalised. Empty when the export has none."""
    name = EMB_FILES[modality]
    npy, idx = ml / "emb" / f"{name}.f16.npy", ml / "emb" / f"{name}.index.parquet"
    if not npy.exists() or not idx.exists():
        return [], np.zeros((0, 0), np.float32)
    emb = np.load(npy, mmap_mode="r")
    rows = defaultdict(list)
    for r in read_parquet(idx):
        if keep is None or r["media_id"] in keep:
            rows[r["media_id"]].append(int(r["row"]))
    ids = sorted(rows)
    if not ids:
        return [], np.zeros((0, emb.shape[1]), np.float32)
    x = np.stack([np.asarray(emb[rows[i]], dtype=np.float32).mean(axis=0) for i in ids])
    x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    return ids, x


def near_pairs(x: np.ndarray, threshold: float = EMB_COSINE, block: int = 2048) -> list[tuple[int, int, float]]:
    """All (i, j, cosine) with i < j and cosine > threshold, in blocks so 20k × 1536 fits in memory."""
    out = []
    for s in range(0, len(x), block):
        sim = x[s : s + block] @ x.T
        ii, jj = np.nonzero(sim > threshold)
        for i, j in zip(ii.tolist(), jj.tolist(), strict=True):
            if s + i < j:
                out.append((s + i, j, float(sim[i, j])))
    return out


def embedding_duplicates(
    ml: Path, media: dict[str, dict], used: set[str], threshold: float = EMB_COSINE
) -> tuple[dict[str, dict], list[tuple[str, str]]]:
    """Returns ({dup media_id: {dup_of, cosine, source}}, cross-split pairs). Groups by union-find."""
    dups: dict[str, dict] = {}
    cross: list[tuple[str, str]] = []
    for modality in EMB_FILES:
        ids, x = media_embeddings(ml, modality, used)
        if len(ids) < 2:
            continue
        parent = list(range(len(ids)))

        def find(a, parent=parent):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        best: dict[int, float] = {}
        for i, j, c in near_pairs(x, threshold):
            parent[find(i)] = find(j)
            best[i], best[j] = max(best.get(i, 0.0), c), max(best.get(j, 0.0), c)
        groups = defaultdict(list)
        for i in best:
            groups[find(i)].append(i)
        for g in groups.values():
            g = sorted(g, key=lambda i: keep_order(media[ids[i]]))
            keep = media[ids[g[0]]]
            for i in g[1:]:
                d = media[ids[i]]
                dups[d["media_id"]] = {
                    "dup_of": keep["media_id"],
                    "cosine": round(best[i], 4),
                    "source": d["source"],
                    "modality": modality,
                }
                if (
                    d.get("split") not in (None, "none")
                    and keep.get("split") not in (None, "none")
                    and d["split"] != keep["split"]
                ):
                    cross.append((keep["media_id"], d["media_id"]))
    return dups, cross
