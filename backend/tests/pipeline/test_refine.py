"""Gold refinements: box coverage → q_image, embedding near-duplicates (backend/backendDocs/02 § 4)."""

import numpy as np
import pytest

from ooty_data.gold.refine import apply_box_coverage, embedding_duplicates, near_pairs
from ooty_data.io import write_parquet


def test_box_coverage_formula():
    media = {
        "a": {"modality": "image", "width": 1000, "height": 500},
        "b": {"modality": "image", "width": 1000, "height": 500},
        "c": {"modality": "audio"},
    }
    quality = {
        "a": {"blur": 0.8, "brightness": 0.5, "q_image": 0.8},
        "b": {"blur": 0.8, "brightness": 0.25, "q_image": 0.6},
        "c": {"q_audio": 0.7},
    }
    boxes = [
        {"media_id": "a", "w": 100, "h": 125, "label": "animal"},  # 12 500 px² = 2.5 % of the frame
        {"media_id": "a", "w": 900, "h": 500, "label": "person"},  # never counts
        {"media_id": "b", "w": 1000, "h": 500, "label": "animal"},
    ]
    assert apply_box_coverage(quality, media, boxes) == 2
    assert quality["a"]["box_coverage"] == 0.025
    assert quality["a"]["q_image"] == pytest.approx(0.8 * 1.0 * 0.75, abs=1e-4)
    assert quality["b"]["box_coverage"] == 1.0
    assert quality["b"]["q_image"] == pytest.approx(0.8 * 0.75 * 1.0, abs=1e-4)
    assert "box_coverage" not in quality["c"]
    # detector ran but found nothing: coverage 0 → half weight
    q = {"a": {"blur": 1.0, "brightness": 0.5}}
    apply_box_coverage(q, {"a": media["a"]}, [])
    assert q["a"]["q_image"] == 0.5 and q["a"]["box_coverage"] == 0.0


def test_near_pairs_blocks_match_bruteforce():
    rng = np.random.default_rng(0)
    x = rng.standard_normal((50, 16)).astype(np.float32)
    x[7] = x[3] + 0.01 * rng.standard_normal(16)
    x[40] = x[3] + 0.01 * rng.standard_normal(16)
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    got = {(i, j) for i, j, _ in near_pairs(x, 0.98, block=8)}
    sim = x @ x.T
    want = {(i, j) for i in range(50) for j in range(i + 1, 50) if sim[i, j] > 0.98}
    assert got == want and {(3, 7), (3, 40), (7, 40)} <= got


def test_embedding_duplicates_keep_order_and_cross_split(tmp_path):
    rng = np.random.default_rng(1)
    base = rng.standard_normal(32)
    other = rng.standard_normal(32)
    rows = np.stack(
        [base, base + 0.01 * rng.standard_normal(32), other, base + 0.02 * rng.standard_normal(32), other * 1.0]
    ).astype(np.float16)
    (tmp_path / "emb").mkdir()
    np.save(tmp_path / "emb" / "audio_perch.f16.npy", rows)
    # m1 has two windows (rows 0 and 3), m2 one, m3 one; row 4 belongs to m4, unused by results
    write_parquet(
        tmp_path / "emb" / "audio_perch.index.parquet",
        [
            {"row": 0, "media_id": "m1"},
            {"row": 3, "media_id": "m1"},
            {"row": 1, "media_id": "m2"},
            {"row": 2, "media_id": "m3"},
            {"row": 4, "media_id": "m4"},
        ],
    )
    media = {
        "m1": {"media_id": "m1", "role": "aux", "source": "a", "item_id": "1", "split": "test"},
        "m2": {"media_id": "m2", "role": "known", "source": "b", "item_id": "2", "split": "train"},
        "m3": {"media_id": "m3", "role": "known", "source": "a", "item_id": "3", "split": "test"},
        "m4": {"media_id": "m4", "role": "known", "source": "a", "item_id": "4", "split": "test"},
    }
    dups, cross = embedding_duplicates(tmp_path, media, {"m1", "m2", "m3"})
    assert set(dups) == {"m1"} and dups["m1"]["dup_of"] == "m2"  # known role is kept first
    assert dups["m1"]["cosine"] > 0.98 and dups["m1"]["source"] == "a"
    assert cross == [("m2", "m1")]  # train vs test: reported, not fixed
    assert embedding_duplicates(tmp_path / "none", media, {"m1"}) == ({}, [])
