"""Silver step 3: de-duplication (backend/backendDocs/02 § 2.3).

Exact (sha256); image near-dup (pHash Hamming ≤ 4); audio near-dup (window fingerprints: ≥ 80 % of one clip's
windows have a counterpart within Hamming 6). Cross-split duplicates are reported, never auto-fixed."""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

PHASH_MAX = 4
AUDIO_MATCH_MIN = 0.8
WINDOW_HAMMING_MAX = 6
ROLE_ORDER = {"known": 0, "val_unknown": 1, "test_unknown": 2, "aux": 3, "noise": 4, "organiser": 5, "archive": 6}


def keep_order(m: dict):
    return (ROLE_ORDER.get(m.get("role"), 9), m["source"], m["item_id"])


def audio_fingerprint(y: np.ndarray, sr: int, win_s: float = 5.0, hop_s: float = 0.5) -> list[int]:
    """64-bit hashes of overlapping windows: 8 kHz mono, 32-band log spectrum, binarised 2-D differences."""
    g = np.gcd(int(sr), 8000)
    y = resample_poly(np.asarray(y, np.float32), 8000 // g, int(sr) // g) if sr != 8000 else np.asarray(y, np.float32)
    n_fft, hop = 512, 128
    if len(y) < n_fft:
        return []
    idx = np.arange(n_fft)[None, :] + hop * np.arange(1 + (len(y) - n_fft) // hop)[:, None]
    spec = np.abs(np.fft.rfft(y[idx] * np.hanning(n_fft), axis=1))[:, 1:257]
    bands = np.log1p(spec.reshape(spec.shape[0], 32, 8).mean(axis=2))  # [frames, 32]
    fps = 8000 / hop
    wf, hf = int(win_s * fps), max(1, int(hop_s * fps))
    out = []
    for s in range(0, max(1, bands.shape[0] - wf + 1), hf):
        w = bands[s : s + wf]
        if w.shape[0] < wf:
            break
        blocks = w[: wf // 9 * 9].reshape(9, -1, 32).mean(axis=1)  # 9 time blocks
        b8 = blocks[:, :32].reshape(9, 8, 4).mean(axis=2)  # 8 band groups
        bits = (np.diff(b8, axis=0) > 0).flatten()  # 8 × 8 = 64 bits
        out.append(int(np.packbits(bits).view(">u8")[0]))
    return out


def match_ratio(a: list[int], b: list[int]) -> float:
    """Share of the shorter clip's windows that have a window in the other within WINDOW_HAMMING_MAX bits."""
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    av, bv = np.array(a, dtype=np.uint64), np.array(b, dtype=np.uint64)
    d = np.bitwise_count(av[:, None] ^ bv[None, :]).min(axis=1)
    return float(np.mean(d <= WINDOW_HAMMING_MAX))


def _chunks(h: int) -> list[tuple[int, int]]:
    return [(k, (h >> (16 * k)) & 0xFFFF) for k in range(4)]


def dedup(media: list[dict], base: Path, workers: int = 4) -> dict:
    """Sets `dup_of` in place. Returns counts by level and the cross-split pairs."""
    by_id = {m["media_id"]: m for m in media}
    counts = {"exact": 0, "image_phash": 0, "audio_fingerprint": 0}
    cross: list[tuple[str, str]] = []

    def mark(group: list[dict], level: str):
        group = sorted(group, key=keep_order)
        keep = group[0]
        for d in group[1:]:
            if d.get("dup_of"):
                continue
            d["dup_of"] = keep["media_id"]
            counts[level] += 1
            if (
                d.get("split") not in (None, "none")
                and keep.get("split") not in (None, "none")
                and d["split"] != keep["split"]
            ):
                cross.append((keep["media_id"], d["media_id"]))

    exact = defaultdict(list)
    for m in media:
        exact[m["sha256"]].append(m)
    for g in exact.values():
        if len(g) > 1:
            mark(g, "exact")

    def path_of(m):
        p = Path(m["path"])
        return p if p.is_absolute() else base / p

    imgs = [m for m in media if m["modality"] == "image" and not m.get("dup_of")]
    if len(imgs) > 1:
        import imagehash
        from PIL import Image

        def ph(m):
            with Image.open(path_of(m)) as im:
                return int(str(imagehash.phash(im)), 16)

        with ThreadPoolExecutor(workers) as ex:
            hashes = np.array(list(ex.map(ph, imgs)), dtype=np.uint64)
        for i in range(len(imgs)):
            if imgs[i].get("dup_of"):
                continue
            d = np.bitwise_count(hashes[i + 1 :] ^ hashes[i])
            close = [
                imgs[i + 1 + j]
                for j in np.nonzero(d <= PHASH_MAX)[0]
                if not imgs[i + 1 + j].get("dup_of") and _same_label(imgs[i], imgs[i + 1 + j])
            ]
            if close:
                mark([imgs[i], *close], "image_phash")

    auds = [m for m in media if m["modality"] == "audio" and not m.get("dup_of")]
    if len(auds) > 1:
        from ooty_data.gold.media import load_audio

        def fp(m):
            return audio_fingerprint(load_audio(path_of(m), 8000), 8000)

        with ThreadPoolExecutor(workers) as ex:
            fps = list(ex.map(fp, auds))
        index = defaultdict(set)  # candidate generator: any equal 16-bit chunk
        for i, f in enumerate(fps):
            for h in f:
                for c in _chunks(h):
                    index[c].add(i)
        for i, f in enumerate(fps):
            if auds[i].get("dup_of") or not f:
                continue
            cands = {j for h in f for c in _chunks(h) for j in index[c] if j > i}
            close = [
                auds[j]
                for j in sorted(cands)
                if not auds[j].get("dup_of") and match_ratio(f, fps[j]) >= AUDIO_MATCH_MIN
            ]
            if close:
                mark([auds[i], *close], "audio_fingerprint")
    return {"counts": counts, "cross_split": cross, "kept": sum(1 for m in by_id.values() if not m.get("dup_of"))}


def _same_label(a: dict, b: dict) -> bool:
    return not a.get("species_key") or not b.get("species_key") or a["species_key"] == b["species_key"]
