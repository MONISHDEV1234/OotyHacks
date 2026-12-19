"""Tests for Phase 3 silver layer (pandera validation, SHA-256 & pHash dedup, group leak resolution)."""

from __future__ import annotations

import pandas as pd

from ooty_data.build.silver import deduplicate_phash, deduplicate_sha256, resolve_group_leaks


def test_deduplicate_sha256_quarantines_cross_split() -> None:
    df = pd.DataFrame([
        {"item_id": "1", "species_key": "sp_a", "split": "train", "sha256": "aaa"},
        {"item_id": "2", "species_key": "sp_b", "split": "test", "sha256": "aaa"},
        {"item_id": "3", "species_key": "sp_a", "split": "train", "sha256": "bbb"},
        {"item_id": "4", "species_key": "sp_a", "split": "train", "sha256": "bbb"},
        {"item_id": "5", "species_key": "sp_c", "split": "val", "sha256": "ccc"},
    ])
    clean, quar = deduplicate_sha256(df)
    assert set(clean["item_id"]) == {"3", "5"}
    assert set(quar["item_id"]) == {"1", "2", "4"}


def test_deduplicate_phash_preserves_test_over_train() -> None:
    df = pd.DataFrame([
        {"item_id": "tr1", "split": "train"},
        {"item_id": "te1", "split": "test"},
        {"item_id": "tr2", "split": "train"},
    ])
    # tr1 and te1 differ by 2 bits (<= 4); tr2 differs by 32 bits
    phash_ints = {0: 0b0000, 1: 0b0011, 2: 0xFFFFFFFF}
    clean, quar = deduplicate_phash(df, phash_ints, max_dist=4)
    assert set(clean["item_id"]) == {"te1", "tr2"}
    assert list(quar["item_id"]) == ["tr1"]
    assert quar.iloc[0]["quarantine_reason"] == "near_duplicate_phash_cross_split"


def test_resolve_group_leaks_quarantines_minority_split() -> None:
    df = pd.DataFrame([
        {"item_id": "1", "species_key": "cicada_orni", "group_id": "roby", "split": "train"},
        {"item_id": "2", "species_key": "cicada_orni", "group_id": "roby", "split": "train"},
        {"item_id": "3", "species_key": "cicada_orni", "group_id": "roby", "split": "val"},
    ])
    clean, quar = resolve_group_leaks(df)
    assert set(clean["item_id"]) == {"1", "2"}
    assert list(quar["item_id"]) == ["3"]
