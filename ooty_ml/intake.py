"""T16 — adapt the platform to a new dataset (organiser data, a new site, a new region).

    python -m ooty_ml intake --input <folder> [--out reports/intake] [--adapt-frac 0.25]

The folder holds audio/image files and a labels CSV (file_name, species_key, optional group_id,
e.g. site or recordist). Steps:

1. Overlap check: SHA-256 of every file against our training media.
2. Grouped, per-species split: ~adapt_frac of each species' groups adapt, the rest are held out,
   so the same site/recordist never sits on both sides.
3. B1 zero-shot: the shipped `predict`, unchanged, on all files.
4. B2 adapted: warm-start the heads from the shipped ones and fine-tune on our training features
   plus the adapt files (weighted up as the new domain); new species become new classes. Prototypes,
   the image open-set feature model and kNN banks are rebuilt too. Encoders stay frozen, so this is
   minutes on a CPU. Saved as a separate model folder; the shipped model is never modified.
5. B1 vs B2 on the same held-out files, both through `predict`. The report recommends the adapted
   model only if it is better end to end (keep-if-better).
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import shutil
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import f1_score

from ooty_ml.config import MLConfig
from ooty_ml.encoders import l2_normalize
from ooty_ml.predict import predict_path
from ooty_ml.scoring import fit_feature_model, load_feature_model, save_feature_model, set_feature_z

AUDIO_EXTS = {".wav", ".ogg", ".flac", ".mp3", ".m4a"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MODEL_SUBDIRS = ("heads", "calib", "openset", "conformal", "noise_gate", "taxonomy", "fusion", "groups", "context")
DOMAIN_WEIGHT = 3.0  # each new-domain example counts this many times in prototypes and fine-tuning


# ---------------------------------------------------------------- labels and split
def read_labels(input_dir: Path) -> pd.DataFrame:
    csvs = sorted(input_dir.glob("*.csv"))
    pick = next((p for p in csvs if p.name.lower() in ("labels.csv", "metadata.csv")), csvs[0] if csvs else None)
    if pick is None:
        return pd.DataFrame(columns=["file_name", "species_key", "group_id"])
    df = pd.read_csv(pick, dtype=str).fillna("")
    fn = next((c for c in ("file_name", "filename", "file", "path") if c in df.columns), df.columns[0])
    sp = next((c for c in ("species_key", "species", "label", "scientific_name") if c in df.columns), None)
    if sp is None:
        return pd.DataFrame(columns=["file_name", "species_key", "group_id"])
    out = pd.DataFrame({"file_name": df[fn].map(lambda p: Path(p).name),
                        "species_key": df[sp].str.strip().str.lower().str.replace(" ", "_")})
    out["group_id"] = df["group_id"].astype(str).str.strip() if "group_id" in df.columns else out.file_name
    out.loc[out.group_id == "", "group_id"] = out.file_name
    return out[out.species_key != ""].drop_duplicates("file_name").reset_index(drop=True)


def grouped_species_split(labels: pd.DataFrame, frac: float, seed: int) -> pd.Series:
    """'adapt' / 'heldout' per file: per species, ceil(frac * groups) groups adapt, >= 1 group held out."""
    rng = np.random.default_rng(seed)
    role = pd.Series("heldout", index=labels.index)
    taken: set[str] = set()
    for _, g in labels.groupby("species_key"):
        groups = [x for x in g.group_id.unique() if x not in taken]
        if len(groups) < 2:
            continue
        rng.shuffle(groups)
        n = min(len(groups) - 1, max(1, int(np.ceil(frac * len(groups)))))
        chosen = set(groups[:n])
        taken |= chosen
    role[labels.group_id.isin(taken)] = "adapt"
    return role


# ---------------------------------------------------------------- adaptation
def _finetune_head(W0, b0, X, y, w, n_out, *, epochs=30, lr=2e-3, seed=0):
    torch.manual_seed(seed)
    head = torch.nn.Linear(X.shape[1], n_out)
    with torch.no_grad():
        head.weight.copy_(torch.tensor(W0, dtype=torch.float32))
        head.bias.copy_(torch.tensor(b0, dtype=torch.float32))
    counts = np.bincount(y, weights=w, minlength=n_out)
    cw = torch.tensor(np.where(counts > 0, counts.sum() / (n_out * np.maximum(counts, 1e-9)), 0.0), dtype=torch.float32)
    Xt, yt, wt = torch.tensor(X), torch.tensor(y), torch.tensor(w, dtype=torch.float32)
    opt = torch.optim.AdamW(head.parameters(), lr=lr, weight_decay=1e-4)
    gen = torch.Generator().manual_seed(seed)
    for _ in range(epochs):
        for idx in torch.randperm(len(Xt), generator=gen).split(512):
            loss = torch.nn.functional.cross_entropy(head(Xt[idx]), yt[idx], weight=cw, reduction="none")
            loss = (loss * wt[idx]).sum() / wt[idx].sum()
            opt.zero_grad()
            loss.backward()
            opt.step()
    return head.state_dict()


def _adapt_modality(base_dir, out_dir, modality, X_base, y_base, X_new, y_new, *, extra_class=False, X_oe=None,
                    proto_scale, seed):
    """Warm-start head + prototypes for one modality. Returns the new class list."""
    lr_b = torch.load(base_dir / "heads" / f"{modality}_logreg.pt", map_location="cpu", weights_only=False)
    pr_b = torch.load(base_dir / "heads" / f"{modality}_proto.pt", map_location="cpu", weights_only=False)
    base_cls = list(lr_b["classes"])
    new_cls = sorted(set(y_new) - set(base_cls))
    classes = base_cls + new_cls
    c2i = {c: i for i, c in enumerate(classes)}
    K = len(classes)
    # prototypes: weighted mean of our training features and the new-domain features
    P = []
    for c in classes:
        parts, wts = [], []
        if c in base_cls:
            mb = y_base == c
            parts.append(X_base[mb].sum(axis=0) if mb.any() else pr_b["prototypes"][base_cls.index(c)].numpy())
            wts.append(max(int(mb.sum()), 1))
        mn = y_new == c
        if mn.any():
            parts.append(DOMAIN_WEIGHT * X_new[mn].sum(axis=0))
            wts.append(DOMAIN_WEIGHT * int(mn.sum()))
        P.append(np.sum(parts, axis=0) / np.sum(wts))
    P = l2_normalize(np.stack(P)).astype(np.float32)
    # warm start: old rows copied, new rows from the scaled prototype, background (OE) row kept last
    sd = lr_b["state_dict"]
    Wb, bb = sd["weight"].numpy(), sd["bias"].numpy()
    n_out = K + (1 if extra_class else 0)
    W0 = np.zeros((n_out, X_base.shape[1]), dtype=np.float32)
    b0 = np.full(n_out, float(np.median(bb[: len(base_cls)])), dtype=np.float32)
    W0[: len(base_cls)], b0[: len(base_cls)] = Wb[: len(base_cls)], bb[: len(base_cls)]
    for i, c in enumerate(new_cls):
        W0[len(base_cls) + i] = proto_scale * P[c2i[c]]
    if extra_class:
        W0[-1], b0[-1] = Wb[-1], bb[-1]
    Xs = [X_base, X_new]
    ys = [np.array([c2i[c] for c in y_base]), np.array([c2i[c] for c in y_new])]
    ws = [np.ones(len(X_base)), np.full(len(X_new), DOMAIN_WEIGHT)]
    if extra_class and X_oe is not None and len(X_oe):
        Xs.append(X_oe)
        ys.append(np.full(len(X_oe), K))
        ws.append(np.ones(len(X_oe)))
    X = np.concatenate(Xs).astype(np.float32)
    y = np.concatenate(ys).astype(np.int64)
    w = np.concatenate(ws)
    state = _finetune_head(W0, b0, X, y, w, n_out, seed=seed)
    torch.save({"state_dict": state, "classes": classes, "dim": X.shape[1]}, out_dir / "heads" / f"{modality}_logreg.pt")
    torch.save({"prototypes": torch.tensor(P), "classes": classes, "dim": X.shape[1]},
               out_dir / "heads" / f"{modality}_proto.pt")
    return classes, new_cls


def build_adapted_model(cfg: MLConfig, out_dir: Path, new_audio: tuple, new_image: tuple) -> dict[str, Any]:
    """new_*: (X, y) features of the adapt files in deployment preprocessing. Returns a summary."""
    base = cfg.ml_models_dir
    if out_dir.exists():
        shutil.rmtree(out_dir)
    for sub in MODEL_SUBDIRS:
        if (base / sub).exists():
            shutil.copytree(base / sub, out_dir / sub)
    summary: dict[str, Any] = {}
    if len(new_audio[0]):
        idx = pd.read_parquet(cfg.gold_labels_dir / "audio_labels_clean.parquet")
        Xa = np.load(cfg.emb_dir / "audio_perch.f16.npy").astype(np.float32)
        m = ((idx.role == "known") & (idx.split == "train") & idx.keep_chunk).to_numpy()
        Xb, yb = l2_normalize(Xa[m]), idx.loc[m, "species_key"].astype(str).to_numpy()
        cls, new = _adapt_modality(base, out_dir, "audio", Xb, yb, *new_audio, proto_scale=10.0, seed=cfg.seed)
        bank = np.concatenate([Xb, new_audio[0]])
        np.save(out_dir / "openset" / "audio_train_known_bank.f16.npy", l2_normalize(bank).astype(np.float16))
        summary["audio"] = {"classes": len(cls), "new_species": new, "adapt_windows": int(len(new_audio[0]))}
    if len(new_image[0]):
        idx = pd.read_parquet(cfg.gold_labels_dir / "image_labels_clean.parquet")
        Xi = np.load(cfg.emb_dir / "img_bioclip.f16.npy").astype(np.float32)
        m = ((idx.role == "known") & (idx.split == "train") & ~idx.reclassified_noise).to_numpy()
        moe = ((idx.role == "outlier_exposure") & (idx.split == "train")).to_numpy()
        Xb, yb = l2_normalize(Xi[m]), idx.loc[m, "species_key"].astype(str).to_numpy()
        cls, new = _adapt_modality(base, out_dir, "image", Xb, yb, *new_image, extra_class=True,
                                   X_oe=l2_normalize(Xi[moe]), proto_scale=15.0, seed=cfg.seed)
        Xn, yn = new_image
        bank_X, bank_y = np.concatenate([Xb, Xn]), np.concatenate([yb, yn])
        np.save(out_dir / "openset" / "image_train_known_bank.f16.npy", l2_normalize(bank_X).astype(np.float16))
        fm_p = base / "openset" / "image_feat_model.npz"
        if fm_p.exists():
            k = int(load_feature_model(fm_p)["k"])
            vk = ((idx.role == "known") & (idx.split == "val")).to_numpy()
            fm = set_feature_z(fit_feature_model(bank_X, bank_y, k=k), np.concatenate([l2_normalize(Xi[vk]), Xn]))
            save_feature_model(out_dir / "openset" / "image_feat_model.npz", fm)
        summary["image"] = {"classes": len(cls), "new_species": new, "adapt_images": int(len(Xn))}
    gp = out_dir / "groups" / "params.json"
    if gp.exists():  # new species have no animal-group label yet: the group step could block them
        gparams = json.loads(gp.read_text())
        for mod, info in summary.items():
            if info.get("new_species") and mod in gparams:
                gparams[mod]["enabled"] = False
                info["group_step"] = "off (new species have no group label)"
        gp.write_text(json.dumps(gparams, indent=1) + "\n")
    (out_dir / "ADAPTED_FROM.json").write_text(json.dumps({"base": str(base), **summary}, indent=2) + "\n")
    return summary


# ---------------------------------------------------------------- scoring
TOLERANCE = 0.01  # adapted may cost at most 1 pt on base species


def score_heldout(m: pd.DataFrame, base_classes: set[str]) -> dict[str, Any]:
    """One modality. Base species: right and labelled known. New species: right and labelled known
    (what the user wants once labels exist) and, for reference, flagged unfamiliar."""
    known = m[m.species_key.isin(base_classes)]
    new = m[~m.species_key.isin(base_classes)]
    r: dict[str, Any] = {"n_base_species_files": int(len(known)), "n_new_species_files": int(len(new))}
    if len(known):
        top1 = known.closest_known == known.species_key
        present = sorted(known.species_key.unique())
        r["base_top1"] = round(float(top1.mean()), 4)
        r["base_macro_f1"] = round(float(f1_score(known.species_key, known.closest_known, labels=present,
                                                  average="macro", zero_division=0)), 4)
        r["base_labelled_known"] = round(float((known.bucket == "known").mean()), 4)
        r["base_correct_and_known"] = round(float(((known.bucket == "known") & top1).mean()), 4)
    if len(new):
        r["new_flagged_unfamiliar"] = round(float((new.bucket == "unfamiliar_biological").mean()), 4)
        r["new_top1"] = round(float((new.closest_known == new.species_key).mean()), 4)
        r["new_correct_and_known"] = round(float(((new.bucket == "known") &
                                                  (new.closest_known == new.species_key)).mean()), 4)
        r["new_sent_to_noise"] = round(float((new.bucket == "noise").mean()), 4)
    return r


def adapted_is_better(b1: dict, b2: dict) -> tuple[bool, str]:
    base_drop = b1.get("base_correct_and_known", 0) - b2.get("base_correct_and_known", 0)
    new_gain = b2.get("new_correct_and_known", 0) - b1.get("new_correct_and_known", 0)
    if base_drop > TOLERANCE:
        return False, f"base species drop {base_drop:.3f} > {TOLERANCE}"
    if b1.get("n_new_species_files", 0) and new_gain <= 0:
        return False, "new species not learnt"
    if not b1.get("n_new_species_files", 0) and base_drop >= 0:
        return False, "no gain on base species"
    return True, f"base {-base_drop:+.3f}, new species {new_gain:+.3f}"


def revert_modality(cfg: MLConfig, model_dir: Path, modality: str) -> None:
    base = cfg.ml_models_dir
    names = [f"heads/{modality}_logreg.pt", f"heads/{modality}_proto.pt", f"openset/{modality}_train_known_bank.f16.npy"]
    if modality == "image":
        names.append("openset/image_feat_model.npz")
    for n in names:
        if (base / n).exists():
            shutil.copyfile(base / n, model_dir / n)


# ---------------------------------------------------------------- main
def run_intake(cfg: MLConfig, input_dir: Path, *, out_dir: Path | None = None, adapt_frac: float = 0.25,
               device: str = "auto") -> dict[str, Any]:
    t0 = time.time()
    input_dir = Path(input_dir)
    out_dir = Path(out_dir or cfg.reports_dir / "intake")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in input_dir.rglob("*") if p.is_file() and p.suffix.lower() in (AUDIO_EXTS | IMAGE_EXTS))
    labels = read_labels(input_dir)
    res: dict[str, Any] = {"input_dir": str(input_dir), "n_files": len(files),
                           "n_audio": sum(p.suffix.lower() in AUDIO_EXTS for p in files),
                           "n_images": sum(p.suffix.lower() in IMAGE_EXTS for p in files),
                           "n_labelled": int(len(labels))}

    train_shas: set[str] = set()
    for p in (cfg.silver_dir / "media_audio.parquet", cfg.silver_dir / "media_images.parquet"):
        if p.exists():
            train_shas.update(pd.read_parquet(p, columns=["sha256"]).sha256.dropna().astype(str))
    res["sha256_overlap_with_train"] = sum(hashlib.sha256(f.read_bytes()).hexdigest() in train_shas for f in files)

    # B1: shipped model on everything (also gives the features for adaptation)
    b1 = predict_path(cfg, input_dir, out_dir / "b1_zero_shot.parquet", device=device, keep_embeddings=True)
    embs = b1.attrs.get("embeddings", {})
    b1 = b1.assign(file_name=b1.file_path.map(lambda p: Path(p).name))
    if labels.empty:
        res["note"] = "no labels CSV: zero-shot predictions only (b1_zero_shot.parquet)"
        res["b1_buckets"] = b1.bucket.value_counts().to_dict()
        (out_dir / "intake_report.json").write_text(json.dumps(res, indent=2) + "\n")
        return res

    labels["role"] = grouped_species_split(labels, adapt_frac, cfg.seed)
    lab = labels.merge(b1[["file_name", "file_path", "modality"]], on="file_name", how="inner")
    res["split"] = lab.groupby(["modality", "role"]).size().unstack(fill_value=0).to_dict(orient="index")

    def feats(mod):
        a = lab[(lab.role == "adapt") & (lab.modality == mod)]
        X, y = [], []
        for _, r in a.iterrows():
            e = embs.get(r.file_path)
            if e is not None:
                X.append(e)
                y += [r.species_key] * len(e)
        return (np.concatenate(X), np.array(y)) if X else (np.zeros((0, 1)), np.array([]))

    model_dir = out_dir / "adapted_model"
    res["adapted_model"] = build_adapted_model(cfg, model_dir, feats("audio"), feats("image"))
    res["adapted_model_dir"] = str(model_dir)

    # B1 vs B2 on the same held-out files, both through predict
    held = lab[lab.role == "heldout"]
    hdir = out_dir / "_heldout"
    if hdir.exists():
        shutil.rmtree(hdir)
    hdir.mkdir()
    for fp in held.file_path:
        shutil.copyfile(fp, hdir / Path(fp).name)
    acfg = dataclasses.replace(cfg, ml_models_dir=model_dir)
    b2 = predict_path(acfg, hdir, out_dir / "b2_adapted_heldout.parquet", device=device)
    b2 = b2.assign(file_name=b2.file_path.map(lambda p: Path(p).name))
    shutil.rmtree(hdir)
    cols = ["file_name", "bucket", "closest_known", "calibrated_prob"]
    m1 = held.merge(b1[cols], on="file_name")
    m2 = held.merge(b2[cols], on="file_name")
    res["heldout"] = {}
    kept = []
    for mod in ("audio", "image"):
        g1, g2 = m1[m1.modality == mod], m2[m2.modality == mod]
        if g1.empty:
            continue
        p = cfg.ml_models_dir / "heads" / f"{mod}_logreg.pt"
        base_cls = set(torch.load(p, map_location="cpu", weights_only=False)["classes"])
        r1, r2 = score_heldout(g1, base_cls), score_heldout(g2, base_cls)
        ok, why = adapted_is_better(r1, r2)
        res["heldout"][mod] = {"b1_zero_shot": r1, "b2_adapted": r2, "use_adapted": ok, "reason": why}
        if ok:
            kept.append(mod)
        else:
            revert_modality(cfg, model_dir, mod)
    res["recommendation"] = (f"predict --model-dir {model_dir} (adapted: {', '.join(kept)}; others = shipped)"
                             if kept else "keep the shipped model (adaptation did not help on held-out files)")
    res["elapsed_s"] = round(time.time() - t0, 1)
    (out_dir / "intake_report.json").write_text(json.dumps(res, indent=2, default=int) + "\n")
    (out_dir / "labels_split.csv").write_text(labels.to_csv(index=False))
    return res
