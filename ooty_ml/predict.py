"""Inference entrypoint: python -m ooty_ml predict --input <file-or-folder> --out <preds.parquet>."""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
import yaml
from PIL import Image

from ooty_ml.config import MLConfig
from ooty_ml.encoders import (
    l2_normalize,
    load_bioclip2,
    load_megadetector,
    load_perch2_onnx,
)
from ooty_ml.t2_embed import (
    _crop_with_margin,
    _load_audio_mono,
    _slice_windows,
    compute_audio_quality,
    compute_image_quality,
)
from ooty_ml.t6_t7_noise_calib import _softmax
from ooty_ml.t11_fusion import fuse_modalities

AUDIO_EXTS = {".wav", ".ogg", ".flac", ".mp3", ".m4a"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _build_species_taxonomy_lookup(cfg: MLConfig) -> dict[str, dict[str, str]]:
    """Map species_key -> taxonomy dict from silver manifests."""
    out: dict[str, dict[str, str]] = {}
    cols = ["species_key", "scientific_name", "kingdom", "phylum", "class", "order", "family", "genus", "species"]
    for p in (cfg.silver_dir / "media_audio.parquet", cfg.silver_dir / "media_images.parquet"):
        if not p.exists():
            continue
        df = pd.read_parquet(p, columns=[c for c in cols if c != ""] )
        for _, r in df.drop_duplicates("species_key").iterrows():
            sk = str(r.get("species_key") or "")
            if sk:
                out[sk] = {c: str(r.get(c) or "") for c in cols[1:]}
    return out


def _confidence_band(p: float) -> str:
    if p >= 0.80:
        return "High"
    if p >= 0.50:
        return "Medium"
    return "Low"


def predict_path(cfg: MLConfig, input_path: Path, out_path: Path, *, meta_csv: Path | None = None) -> pd.DataFrame:
    """Run multimodal inference on a file or folder and write preds.parquet."""
    if input_path.is_file():
        files = [input_path]
    else:
        files = sorted(p for p in input_path.rglob("*") if p.is_file() and p.suffix.lower() in (AUDIO_EXTS | IMAGE_EXTS))

    aud_files = [p for p in files if p.suffix.lower() in AUDIO_EXTS]
    img_files = [p for p in files if p.suffix.lower() in IMAGE_EXTS]

    heads_dir = cfg.ml_models_dir / "heads"
    a_lr = torch.load(heads_dir / "audio_logreg.pt", map_location="cpu", weights_only=False)
    a_pr = torch.load(heads_dir / "audio_proto.pt", map_location="cpu", weights_only=False)
    i_lr = torch.load(heads_dir / "image_logreg.pt", map_location="cpu", weights_only=False)
    i_pr = torch.load(heads_dir / "image_proto.pt", map_location="cpu", weights_only=False)

    T_a = float(json.loads((cfg.ml_models_dir / "calib" / "audio.json").read_text())["temperature"])
    T_i = float(json.loads((cfg.ml_models_dir / "calib" / "image.json").read_text())["temperature"])
    thresh_cfg = yaml.safe_load((cfg.ml_models_dir / "openset" / "thresholds.yaml").read_text())
    qhat_cfg = json.loads((cfg.ml_models_dir / "conformal" / "qhat.json").read_text())
    fusion_cfg = json.loads((cfg.ml_models_dir / "fusion" / "fusion_params.json").read_text())

    with (cfg.ml_models_dir / "noise_gate" / "audio_noise_gate.pkl").open("rb") as f:
        ng_a = pickle.load(f)
    with (cfg.ml_models_dir / "noise_gate" / "image_noise_gate.pkl").open("rb") as f:
        ng_i = pickle.load(f)

    a_bank = np.load(cfg.ml_models_dir / "openset" / "audio_train_known_bank.f16.npy").astype(np.float32)
    i_bank = np.load(cfg.ml_models_dir / "openset" / "image_train_known_bank.f16.npy").astype(np.float32)
    i_tax = torch.load(cfg.ml_models_dir / "taxonomy" / "image_taxonomy.pt", map_location="cpu", weights_only=False)

    union_classes = fusion_cfg["union_classes"]
    u2i = {c: idx for idx, c in enumerate(union_classes)}
    a_to_u = [u2i[c] for c in a_lr["classes"]]
    i_to_u = [u2i[c] for c in i_lr["classes"]]
    K_u = len(union_classes)

    lin_a = torch.nn.Linear(a_lr["dim"], len(a_lr["classes"]))
    lin_a.load_state_dict(a_lr["state_dict"])
    lin_a.eval()

    lin_i = torch.nn.Linear(i_lr["dim"], len(i_lr["classes"]) + 1)
    lin_i.load_state_dict(i_lr["state_dict"])
    lin_i.eval()

    sp_tax = _build_species_taxonomy_lookup(cfg)
    rows: list[dict[str, Any]] = []

    # Process audio files
    if aud_files:
        p2 = load_perch2_onnx()
        for ap in aud_files:
            y32 = _load_audio_mono(ap, 32000)
            q = compute_audio_quality(y32, 32000)
            wins = _slice_windows(y32, 32000, win_s=5.0, hop_s=2.5, max_windows=12)
            batch_x = np.stack([w[1] for w in wins]).astype(np.float32)
            emb, _ = p2.ort_session.run(["embedding", "label"], {"inputs": batch_x})
            emb = l2_normalize(emb)
            with torch.no_grad():
                lg = lin_a(torch.tensor(emb, dtype=torch.float32)).numpy()
            pr = (emb @ a_pr["prototypes"].numpy().T) * 10.0
            win_ens = 0.5 * lg + 0.5 * pr
            best_w = int(np.argmax(win_ens.max(axis=1)))
            t_range = f"{wins[best_w][0]:.1f}-{wins[best_w][0] + 5.0:.1f}s"

            clip_emb = l2_normalize(emb.mean(axis=0, keepdims=True))[0]
            clip_lg = win_ens.max(axis=0)
            probs = _softmax((clip_lg / T_a)[None, :])[0]

            # Noise gate
            xq = np.array([[q[c] for c in ng_a["qual_cols"]]], dtype=np.float32)
            x_ng = np.concatenate([clip_emb[None, :], (xq - ng_a["q_mean"]) / ng_a["q_std"]], axis=1)
            p_noise = float(ng_a["clf"].predict_proba(x_ng)[0, 0])

            # Novelty (1 - similarity/score)
            sim_knn = float(np.sort(clip_emb @ a_bank.T)[-min(10, len(a_bank)) :].mean())
            os_type = thresh_cfg["audio"]["score_type"]
            os_score = float(probs.max()) if os_type == "msp" else sim_knn
            tau_k = float(thresh_cfg["audio"]["tau_known"])
            novelty = float(np.clip(1.0 - (os_score - tau_k) - 0.5, 0.0, 1.0)) if os_score < tau_k else 0.0

            ev_u = np.zeros(K_u, dtype=np.float64)
            ev_u[a_to_u] = np.exp(np.clip(clip_lg / T_a, -10.0, 10.0))
            E_val = -float(np.log(np.exp(np.clip(clip_lg, -20, 20)).sum()))
            u_tilde = float(np.clip((E_val - fusion_cfg["E_a_lo"]) / max(fusion_cfg["E_a_hi"] - fusion_cfg["E_a_lo"], 1e-6), 0.0, 1.0))
            q_m = float(np.clip((q["snr_db"] + 5.0) / 30.0, 0.15, 1.0))

            fused = fuse_modalities(
                [
                    {"name": "audio", "present": True, "q_m": q_m, "u_tilde": u_tilde, "evidence": ev_u, "novelty": novelty, "p_noise": p_noise},
                    {"name": "image", "present": False},
                ],
                K=K_u,
                lam=float(fusion_cfg["lambda"]),
                tau_noise=float(ng_a.get("tau_noise", 0.5)),
                tau_novel=0.5,
                tau_conflict=float(fusion_cfg["tau_conflict"]),
                tau_uncertainty=float(fusion_cfg["tau_uncertainty"]),
                tau_margin=float(fusion_cfg["tau_margin"]),
            )
            top_i = int(np.argmax(probs))
            closest_sp = a_lr["classes"][top_i]
            proto_sim = float((clip_emb @ a_pr["prototypes"].numpy()[top_i]))
            qhat_a = float(qhat_cfg["audio"]["qhat"])
            cset = [a_lr["classes"][j] for j in range(len(probs)) if probs[j] >= (1.0 - qhat_a)]

            bucket = fused["bucket"]
            tax = sp_tax.get(closest_sp, {})
            is_known = bucket == "known"
            is_unk = bucket == "unfamiliar_biological"
            rows.append(
                {
                    "observation_id": ap.stem,
                    "file_path": str(ap),
                    "modality": "audio",
                    "bucket": bucket,
                    "reason": fused["reason"],
                    "species": closest_sp if is_known else "",
                    "closest_known": closest_sp,
                    "closest_similarity": round(proto_sim, 4),
                    "threshold": round(tau_k, 4),
                    "calibrated_prob": round(float(probs[top_i]), 4),
                    "confidence_band": _confidence_band(float(probs[top_i])),
                    "conformal_set": json.dumps(cset),
                    "audio_weight": fused["weights"]["audio"],
                    "image_weight": 0.0,
                    "conflict_mass": fused["conflict"],
                    "ecology_flag": "none",
                    "audio_time_range": t_range,
                    "image_box": "",
                    "kingdom": tax.get("kingdom", "Animalia") if (is_known or is_unk) else "",
                    "phylum": tax.get("phylum", "Chordata") if (is_known or is_unk) else "",
                    "class": tax.get("class", "") if (is_known or is_unk) else "",
                    "order": tax.get("order", "") if (is_known or is_unk) else "",
                    "family": tax.get("family", "") if (is_known or is_unk) else "",
                    "genus": tax.get("genus", "") if is_known else "",
                    "predicted_species": tax.get("species", "") if is_known else "",
                }
            )
        del p2

    # Process image files
    if img_files:
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        md = load_megadetector(device=dev)
        b2, preprocess = load_bioclip2(cfg.pretrained_dir, device=dev)
        for ip in img_files:
            with Image.open(ip) as raw:
                pil = raw.convert("RGB")
                arr = np.asarray(pil)
            det = md.single_image_detection(arr)
            dets = det.get("detections")
            box = [0.0, 0.0, float(pil.width), float(pil.height)]
            conf = 0.0
            no_det = True
            if dets is not None and len(dets.xyxy) > 0:
                cls_ids = dets.class_id if dets.class_id is not None else np.zeros(len(dets.xyxy), dtype=int)
                confs = dets.confidence if dets.confidence is not None else np.ones(len(dets.xyxy))
                ani = [j for j, c in enumerate(cls_ids) if int(c) == 0 and float(confs[j]) >= 0.20]
                if ani:
                    bj = max(ani, key=lambda j: float(confs[j]))
                    box = [float(v) for v in dets.xyxy[bj]]
                    conf = float(confs[bj])
                    no_det = False
            crop = pil if no_det else _crop_with_margin(pil, box, margin=0.10)
            barea = ((box[2] - box[0]) * (box[3] - box[1])) / max(1.0, float(pil.width * pil.height))
            iq = compute_image_quality(crop, conf, 0.0 if no_det else barea)

            t_img = preprocess(crop).unsqueeze(0).to(dev)
            if dev == "cuda":
                t_img = t_img.half()
            with torch.no_grad():
                emb = l2_normalize(b2.encode_image(t_img).float().cpu().numpy())[0]
                lg = lin_i(torch.tensor(emb[None, :], dtype=torch.float32)).numpy()[0, : len(i_lr["classes"])]
            pr = (emb @ i_pr["prototypes"].numpy().T) * 15.0
            ens = 0.5 * lg + 0.5 * pr
            probs = _softmax((ens / T_i)[None, :])[0]

            xiq = np.array([[iq[c] for c in ng_i["qual_cols"]]], dtype=np.float32)
            p_noise = float(ng_i["clf"].predict_proba((xiq - ng_i["q_mean"]) / ng_i["q_std"])[0, 0])

            sim_knn = float(np.sort(emb @ i_bank.T)[-min(10, len(i_bank)) :].mean())
            os_type = thresh_cfg["image"]["score_type"]
            os_score = float(probs.max()) if os_type == "msp" else sim_knn
            tau_k = float(thresh_cfg["image"]["tau_known"])
            novelty = float(np.clip(1.0 - (os_score - tau_k) - 0.5, 0.0, 1.0)) if os_score < tau_k else 0.0

            ev_u = np.zeros(K_u, dtype=np.float64)
            ev_u[i_to_u] = np.exp(np.clip(ens / T_i, -10.0, 10.0))
            E_val = -float(np.log(np.exp(np.clip(ens, -20, 20)).sum()))
            u_tilde = float(np.clip((E_val - fusion_cfg["E_i_lo"]) / max(fusion_cfg["E_i_hi"] - fusion_cfg["E_i_lo"], 1e-6), 0.0, 1.0))
            q_m = float(np.clip(0.3 + 0.7 * conf, 0.2, 1.0)) if not no_det else 0.25

            fused = fuse_modalities(
                [
                    {"name": "audio", "present": False},
                    {"name": "image", "present": True, "q_m": q_m, "u_tilde": u_tilde, "evidence": ev_u, "novelty": novelty, "p_noise": p_noise},
                ],
                K=K_u,
                lam=float(fusion_cfg["lambda"]),
                tau_noise=0.5,
                tau_novel=0.5,
                tau_conflict=float(fusion_cfg["tau_conflict"]),
                tau_uncertainty=float(fusion_cfg["tau_uncertainty"]),
                tau_margin=float(fusion_cfg["tau_margin"]),
            )
            top_i = int(np.argmax(probs))
            closest_sp = i_lr["classes"][top_i]
            proto_sim = float(emb @ i_pr["prototypes"].numpy()[top_i])
            qhat_i = float(qhat_cfg["image"]["qhat"])
            cset = [i_lr["classes"][j] for j in range(len(probs)) if probs[j] >= (1.0 - qhat_i)]

            bucket = fused["bucket"]
            is_known = bucket == "known"
            is_unk = bucket == "unfamiliar_biological"
            tax = sp_tax.get(closest_sp, {})
            # For unfamiliar biological images, predict family zero-shot via BioCLIP 2 (never species!)
            pred_fam = tax.get("family", "")
            if is_unk and i_tax.get("families"):
                f_idx = int(np.argmax(emb @ i_tax["fam_emb"].T))
                pred_fam = str(i_tax["families"][f_idx])

            rows.append(
                {
                    "observation_id": ip.stem,
                    "file_path": str(ip),
                    "modality": "image",
                    "bucket": bucket,
                    "reason": fused["reason"],
                    "species": closest_sp if is_known else "",
                    "closest_known": closest_sp,
                    "closest_similarity": round(proto_sim, 4),
                    "threshold": round(tau_k, 4),
                    "calibrated_prob": round(float(probs[top_i]), 4),
                    "confidence_band": _confidence_band(float(probs[top_i])),
                    "conformal_set": json.dumps(cset),
                    "audio_weight": 0.0,
                    "image_weight": fused["weights"]["image"],
                    "conflict_mass": fused["conflict"],
                    "ecology_flag": "none",
                    "audio_time_range": "",
                    "image_box": json.dumps([round(v, 1) for v in box]) if not no_det else "",
                    "kingdom": tax.get("kingdom", "Animalia") if (is_known or is_unk) else "",
                    "phylum": tax.get("phylum", "Chordata") if (is_known or is_unk) else "",
                    "class": tax.get("class", "") if (is_known or is_unk) else "",
                    "order": tax.get("order", "") if (is_known or is_unk) else "",
                    "family": pred_fam if (is_known or is_unk) else "",
                    "genus": tax.get("genus", "") if is_known else "",
                    "predicted_species": tax.get("species", "") if is_known else "",
                }
            )
        del md, b2

    df = pd.DataFrame(rows)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)
    return df
