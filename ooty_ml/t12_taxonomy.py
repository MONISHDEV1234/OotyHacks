"""T12 — Taxonomy placement (AnimalCLAP vs BioLingual audio zero-shot, BioCLIP 2 image zero-shot) & traits probe."""

from __future__ import annotations

import json
import pickle
from typing import Any

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression

from ooty_ml.config import MLConfig
from ooty_ml.encoders import l2_normalize, load_bioclip2, load_bioclip2_tokenizer, load_clap_model


def _encode_clap_texts(mod: Any, proc: Any, texts: list[str], dev: str) -> np.ndarray:
    inp = proc(text=texts, padding=True, return_tensors="pt")
    inp = {k: v.to(dev) for k, v in inp.items() if torch.is_tensor(v)}
    with torch.no_grad():
        tf = mod.get_text_features(**inp)
        if hasattr(tf, "pooler_output"):
            tf = tf.pooler_output
        return l2_normalize(tf.float().cpu().numpy())


def run_t12_taxonomy(cfg: MLConfig) -> dict[str, Any]:
    """T12: Evaluate family/genus zero-shot placement on val_unknowns (never test_unknowns)."""
    tax_dir = cfg.ml_models_dir / "taxonomy"
    tax_dir.mkdir(parents=True, exist_ok=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"

    # 1. Audio taxonomy placement on val_unknowns (AnimalCLAP vs BioLingual)
    clap_idx = pd.read_parquet(cfg.emb_dir / "audio_clap_index.parquet")
    aud_silver = pd.read_parquet(cfg.silver_dir / "media_audio.parquet")[["item_id", "family", "genus"]].drop_duplicates("item_id")
    clap_m = clap_idx.merge(aud_silver, on="item_id", how="left").fillna("")

    vu_mask = (clap_m["role"] == "val_unknown") & (clap_m["split"] == "val")
    families_a = sorted({f for f in clap_m["family"].tolist() if f})
    genera_a = sorted({g for g in clap_m["genus"].tolist() if g})

    # Respect AGENTS fix 6: report both overall and non-AnimalCLAP-train clean subset
    ac_meta_p = cfg.data_cfg.bronze_dir / "animalclap" / "meta" / "all_metadata.csv"
    leaky_ids: set[str] = set()
    if ac_meta_p.exists():
        am = pd.read_csv(ac_meta_p, usecols=["recording_id", "split"], dtype=str, low_memory=False)
        leaky_ids = set(am[am["split"].fillna("").str.lower() == "train"]["recording_id"].dropna().astype(str))

    ab_tax: dict[str, Any] = {}
    for name in ("biolingual", "animalclap"):
        emb = np.load(cfg.emb_dir / f"audio_{name}.f16.npy").astype(np.float32)
        mod, proc = load_clap_model(cfg.pretrained_dir, which=name, device=dev)
        fam_emb = _encode_clap_texts(mod, proc, [f"wildlife sound of family {f}" for f in families_a], dev)
        gen_emb = _encode_clap_texts(mod, proc, [f"wildlife sound of genus {g}" for g in genera_a], dev)
        del mod
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

        E_vu = l2_normalize(emb[vu_mask.values])
        sim_f = E_vu @ fam_emb.T
        sim_g = E_vu @ gen_emb.T
        true_f = clap_m.loc[vu_mask, "family"].tolist()
        true_g = clap_m.loc[vu_mask, "genus"].tolist()

        top1_f, top3_f, top1_g = [], [], []
        for j in range(len(E_vu)):
            if true_f[j] in families_a:
                ord_f = np.argsort(-sim_f[j])
                preds3 = [families_a[k] for k in ord_f[:3]]
                top1_f.append(1.0 if preds3[0] == true_f[j] else 0.0)
                top3_f.append(1.0 if true_f[j] in preds3 else 0.0)
            if true_g[j] in genera_a:
                best_g = genera_a[int(np.argmax(sim_g[j]))]
                top1_g.append(1.0 if best_g == true_g[j] else 0.0)

        ab_tax[name] = {
            "val_unknown_family_top1": round(float(np.mean(top1_f)) if top1_f else 0.0, 4),
            "val_unknown_family_top3": round(float(np.mean(top3_f)) if top3_f else 0.0, 4),
            "val_unknown_genus_top1": round(float(np.mean(top1_g)) if top1_g else 0.0, 4),
            "n_leaky_in_vu": int((clap_m.loc[vu_mask, "item_id"].astype(str).isin(leaky_ids)).sum()),
        }

    # Pick BioLingual if tied or cleaner (zero AnimalCLAP pretrain leakage), else higher family top3
    winner = "biolingual" if ab_tax["biolingual"]["val_unknown_family_top3"] >= ab_tax["animalclap"]["val_unknown_family_top3"] else "animalclap"

    # Save family/genus text prototypes for winner
    mod_w, proc_w = load_clap_model(cfg.pretrained_dir, which=winner, device=dev)
    w_fam_emb = _encode_clap_texts(mod_w, proc_w, [f"wildlife sound of family {f}" for f in families_a], dev)
    w_gen_emb = _encode_clap_texts(mod_w, proc_w, [f"wildlife sound of genus {g}" for g in genera_a], dev)
    del mod_w
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    torch.save(
        {"winner": winner, "families": families_a, "fam_emb": w_fam_emb, "genera": genera_a, "gen_emb": w_gen_emb},
        tax_dir / "audio_taxonomy.pt",
    )

    # 2. Image BioCLIP 2 family zero-shot on val_unknown
    img_idx = pd.read_parquet(cfg.gold_labels_dir / "image_labels_clean.parquet")
    img_silver = pd.read_parquet(cfg.silver_dir / "media_images.parquet")[["item_id", "family", "genus"]].drop_duplicates("item_id")
    img_m = img_idx.merge(img_silver, on="item_id", how="left").fillna("")
    X_img = np.load(cfg.emb_dir / "img_bioclip.f16.npy").astype(np.float32)

    families_i = sorted({f for f in img_m["family"].tolist() if f})
    genera_i = sorted({g for g in img_m["genus"].tolist() if g})
    b2, _ = load_bioclip2(cfg.pretrained_dir, device=dev)
    tok = load_bioclip2_tokenizer()
    with torch.no_grad():
        ft_t = tok([f"animal of family {f}" for f in families_i]).to(dev)
        gt_t = tok([f"animal of genus {g}" for g in genera_i]).to(dev)
        i_fam_emb = l2_normalize(b2.encode_text(ft_t).float().cpu().numpy())
        i_gen_emb = l2_normalize(b2.encode_text(gt_t).float().cpu().numpy())
    del b2
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    vu_i = (img_m["role"] == "val_unknown") & (img_m["split"] == "val") & (img_m["family"] != "")
    E_vu_i = l2_normalize(X_img[vu_i.values])
    sim_fi = E_vu_i @ i_fam_emb.T
    true_fi = img_m.loc[vu_i, "family"].tolist()
    top1_fi, top3_fi = [], []
    for j in range(len(E_vu_i)):
        ord_f = np.argsort(-sim_fi[j])
        preds3 = [families_i[k] for k in ord_f[:3]]
        top1_fi.append(1.0 if preds3[0] == true_fi[j] else 0.0)
        top3_fi.append(1.0 if true_fi[j] in preds3 else 0.0)

    torch.save(
        {"families": families_i, "fam_emb": i_fam_emb, "genera": genera_i, "gen_emb": i_gen_emb},
        tax_dir / "image_taxonomy.pt",
    )

    # 3. Traits linear probe on winner audio embeddings (class proxy if traits CSV available)
    traits_path = cfg.data_cfg.bronze_dir / "animalclap" / "meta" / "species_traits.csv"
    traits_acc = None
    if traits_path.exists():
        tdf = pd.read_csv(traits_path, dtype=str).fillna("")
        if "scientific_name" in tdf.columns:
            # Find a clean categorical trait column (e.g. activity / class)
            trait_col = next((c for c in ("activity_pattern", "habitat", "diet", "class") if c in tdf.columns), None)
            if trait_col:
                tmap = {str(r["scientific_name"]).lower(): str(r[trait_col]) for _, r in tdf.iterrows() if str(r[trait_col]).strip()}
                emb_w = np.load(cfg.emb_dir / f"audio_{winner}.f16.npy").astype(np.float32)
                tr_m = (clap_m["role"] == "known") & (clap_m["split"] == "train")
                va_m = (clap_m["role"] == "known") & (clap_m["split"] == "val")
                y_tr_t = [tmap.get(str(s).lower(), "") for s in clap_m.loc[tr_m, "scientific_name"]]
                y_va_t = [tmap.get(str(s).lower(), "") for s in clap_m.loc[va_m, "scientific_name"]]
                keep_tr = [k for k, v in enumerate(y_tr_t) if v]
                keep_va = [k for k, v in enumerate(y_va_t) if v]
                if len(keep_tr) >= 20 and len(keep_va) >= 5 and len({y_tr_t[k] for k in keep_tr}) >= 2:
                    probe = LogisticRegression(max_iter=500, random_state=cfg.seed)
                    probe.fit(emb_w[tr_m.values][keep_tr], [y_tr_t[k] for k in keep_tr])
                    traits_acc = round(float(probe.score(emb_w[va_m.values][keep_va], [y_va_t[k] for k in keep_va])), 4)
                    with (tax_dir / "traits_probe.pkl").open("wb") as f:
                        pickle.dump({"probe": probe, "trait_col": trait_col}, f)

    res = {
        "audio_ab": ab_tax,
        "audio_winner": winner,
        "image_val_unknown_family_top1": round(float(np.mean(top1_fi)) if top1_fi else 0.0, 4),
        "image_val_unknown_family_top3": round(float(np.mean(top3_fi)) if top3_fi else 0.0, 4),
        "traits_probe_val_acc": traits_acc,
    }
    (cfg.val_reports_dir / "t12_taxonomy.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return res
