"""Unit tests for ooty_ml fusion parity, clustering accuracy, and synthetic evaluate_split."""

from __future__ import annotations

import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import yaml

from ooty_data.core.config import Config
from ooty_ml.config import MLConfig
from ooty_ml.evaluate import evaluate_split
from ooty_ml.t11_fusion import fuse_modalities
from ooty_ml.t13_t14_discovery import cluster_acc


def test_fuse_modalities_missing_and_noise_and_known() -> None:
    # Known confident audio with missing image
    res_k = fuse_modalities(
        [
            {"name": "audio", "present": True, "q_m": 0.9, "u_tilde": 0.1, "evidence": [100.0, 0.1, 0.1], "novelty": 0.0, "p_noise": 0.05},
            {"name": "image", "present": False},
        ],
        K=3,
        lam=0.5,
        tau_noise=0.5,
        tau_novel=0.5,
        tau_conflict=0.45,
        tau_uncertainty=0.7,
        tau_margin=0.05,
    )
    assert res_k["bucket"] == "known"
    assert res_k["weights"]["image"] == 0.0

    # Noise gate fires first
    res_n = fuse_modalities(
        [
            {"name": "audio", "present": True, "q_m": 0.8, "u_tilde": 0.2, "evidence": [10.0, 1.0, 1.0], "novelty": 0.0, "p_noise": 0.9},
        ],
        K=3,
        lam=0.5,
        tau_noise=0.5,
        tau_novel=0.5,
        tau_conflict=0.45,
        tau_uncertainty=0.7,
        tau_margin=0.05,
    )
    assert res_n["bucket"] == "noise"

    # Low quality -> ambiguous
    res_lq = fuse_modalities(
        [{"name": "audio", "present": True, "q_m": 0.1, "u_tilde": 0.2, "evidence": [10.0, 1.0], "novelty": 0.0, "p_noise": 0.0}],
        K=2,
        lam=0.5,
        tau_noise=0.5,
        tau_novel=0.5,
        tau_conflict=0.45,
        tau_uncertainty=0.7,
        tau_margin=0.05,
    )
    assert res_lq["bucket"] == "ambiguous"
    assert res_lq["reason"] == "low_quality"


def test_cluster_acc() -> None:
    y_true = np.array([0, 0, 1, 1, 2, 2])
    y_pred = np.array([2, 2, 0, 0, 1, 1])
    assert cluster_acc(y_true, y_pred) == 1.0


def test_evaluate_split_synthetic_fixture(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    models_dir = tmp_path / "models"
    reports_dir = tmp_path / "reports"
    cfg_data = Config(
        repo_root=tmp_path,
        data_dir=data_dir,
        models_dir=models_dir,
        seed=2026,
        user_agent="test/0.1",
        sources={},
        splits={},
    )
    cfg = MLConfig(
        data_cfg=cfg_data,
        reports_dir=reports_dir,
        val_reports_dir=reports_dir / "val",
        emb_dir=data_dir / "gold" / "emb",
        quality_dir=data_dir / "gold" / "quality",
        gold_labels_dir=data_dir / "gold" / "labels",
        gold_results_dir=data_dir / "gold" / "results",
        ml_models_dir=models_dir / "ooty_ml",
    )
    for d in (cfg.emb_dir, cfg.quality_dir, cfg.gold_labels_dir, cfg.ml_models_dir / "heads", cfg.ml_models_dir / "calib", cfg.ml_models_dir / "openset", cfg.ml_models_dir / "conformal", cfg.ml_models_dir / "noise_gate"):
        d.mkdir(parents=True, exist_ok=True)

    # Tiny synthetic audio + image fixtures
    aud_idx = pd.DataFrame([
        {"item_id": "a1", "role": "known", "split": "test", "species_key": "sp1"},
        {"item_id": "a2", "role": "known", "split": "test", "species_key": "sp2"},
        {"item_id": "u1", "role": "test_unknown", "split": "test", "species_key": "sp_u"},
    ])
    aud_idx.to_parquet(cfg.gold_labels_dir / "audio_labels_clean.parquet", index=False)
    np.save(cfg.emb_dir / "audio_perch.f16.npy", np.eye(3, 8, dtype=np.float16))
    pd.DataFrame([{"item_id": "a1", "snr_db": 10.0}]).to_parquet(cfg.quality_dir / "audio_quality.parquet", index=False)

    img_idx = pd.DataFrame([
        {"item_id": "i1", "role": "known", "split": "test", "species_key": "sp1", "reclassified_noise": False},
        {"item_id": "i2", "role": "known", "split": "test", "species_key": "sp2", "reclassified_noise": False},
        {"item_id": "iu1", "role": "test_unknown", "split": "test", "species_key": "sp_u", "reclassified_noise": False},
    ])
    img_idx.to_parquet(cfg.gold_labels_dir / "image_labels_clean.parquet", index=False)
    np.save(cfg.emb_dir / "img_bioclip.f16.npy", np.eye(3, 4, dtype=np.float16))

    lin_a = torch.nn.Linear(8, 2)
    torch.save({"state_dict": lin_a.state_dict(), "classes": ["sp1", "sp2"], "dim": 8}, cfg.ml_models_dir / "heads" / "audio_logreg.pt")
    torch.save({"prototypes": torch.ones(2, 8), "classes": ["sp1", "sp2"], "dim": 8}, cfg.ml_models_dir / "heads" / "audio_proto.pt")

    lin_i = torch.nn.Linear(4, 3)
    torch.save({"state_dict": lin_i.state_dict(), "classes": ["sp1", "sp2"], "dim": 4}, cfg.ml_models_dir / "heads" / "image_logreg.pt")
    torch.save({"prototypes": torch.ones(2, 4), "classes": ["sp1", "sp2"], "dim": 4}, cfg.ml_models_dir / "heads" / "image_proto.pt")

    (cfg.ml_models_dir / "calib" / "audio.json").write_text(json.dumps({"temperature": 1.0}))
    (cfg.ml_models_dir / "calib" / "image.json").write_text(json.dumps({"temperature": 1.0}))
    (cfg.ml_models_dir / "openset" / "thresholds.yaml").write_text(yaml.safe_dump({"audio": {"score_type": "msp"}, "image": {"score_type": "msp"}}))
    (cfg.ml_models_dir / "conformal" / "qhat.json").write_text(json.dumps({"audio": {"qhat": 0.5}, "image": {"qhat": 0.5}}))
    np.save(cfg.ml_models_dir / "openset" / "audio_train_known_bank.f16.npy", np.ones((2, 8), dtype=np.float16))
    np.save(cfg.ml_models_dir / "openset" / "image_train_known_bank.f16.npy", np.ones((2, 4), dtype=np.float16))
    with (cfg.ml_models_dir / "noise_gate" / "audio_noise_gate.pkl").open("wb") as f:
        pickle.dump({"qual_cols": ["snr_db"], "q_mean": np.zeros((1, 1)), "q_std": np.ones((1, 1)), "clf": None}, f)

    rep = evaluate_split(cfg, split="test", out_dir=tmp_path / "eval_out")
    assert rep["split"] == "test"
    assert rep["audio"]["known"]["n"] == 2
    assert rep["image"]["known"]["n"] == 2
    assert (tmp_path / "eval_out" / "metrics.json").exists()
