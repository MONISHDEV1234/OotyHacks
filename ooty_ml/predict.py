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

from ooty_ml.config import MLConfig
from ooty_ml.crosscheck import apply_crosscheck, load_context, read_meta
from ooty_ml.encoders import l2_normalize
from ooty_ml.explain import add_explanations
from ooty_ml.extract import FeatureCache, audio_quality, default_cache, extract_audio, extract_image, image_quality
from ooty_ml.groups import apply_group_step, load_group_steps, perch_group_vote
from ooty_ml.lookalikes import LA_TAX, load_lookalikes, lookalike_vote
from ooty_ml.perch_check import DEFAULT_TOP_K, MAP_FILE, load_perch_map, perch_agrees_top
from ooty_ml.runtime import resolve_device, set_cpu_threads
from ooty_ml.scene_change import change_scores
from ooty_ml.scoring import decide_bucket, load_feature_model, open_set_score, thresholds_for
from ooty_ml.t6_t7_noise_calib import _softmax
from ooty_ml.taxonomy_table import CURATED, TAX_COLS, clean, curated_row, family_lookup

MD_ANIMAL_OVERRIDE = 0.70  # val: noise precision 0.549 -> 0.553, recall unchanged
AUDIO_EXTS = {".wav", ".ogg", ".flac", ".mp3", ".m4a"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _build_species_taxonomy_lookup(cfg: MLConfig) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    """species_key -> taxonomy (silver manifests, gaps filled from taxonomy_table) and family -> higher ranks."""
    sp: dict[str, dict[str, str]] = {}
    frames = []
    cols = ["species_key", "scientific_name", *TAX_COLS]
    for p in (cfg.silver_dir / "media_audio.parquet", cfg.silver_dir / "media_images.parquet"):
        if not p.exists():
            continue
        df = pd.read_parquet(p, columns=cols)
        frames.append(df)
        for _, r in df.drop_duplicates("species_key").iterrows():
            sk = clean(r["species_key"])
            if sk:
                sp[sk] = {c: clean(r[c]) for c in cols[1:]}
    for sk in CURATED:
        if sk in sp and sp[sk].get("class"):
            continue
        sp[sk] = {**sp.get(sk, {}), **curated_row(sk)}
    return sp, family_lookup(frames)


def _confidence_band(p: float) -> str:
    if p >= 0.80:
        return "High"
    if p >= 0.50:
        return "Medium"
    return "Low"


class Models:
    """Everything the decision step needs, loaded once."""

    def __init__(self, cfg: MLConfig):
        M = cfg.ml_models_dir
        self.a_lr = torch.load(M / "heads" / "audio_logreg.pt", map_location="cpu", weights_only=False)
        self.a_pr = torch.load(M / "heads" / "audio_proto.pt", map_location="cpu", weights_only=False)
        self.i_lr = torch.load(M / "heads" / "image_logreg.pt", map_location="cpu", weights_only=False)
        self.i_pr = torch.load(M / "heads" / "image_proto.pt", map_location="cpu", weights_only=False)
        self.a_proto = self.a_pr["prototypes"].numpy()
        self.i_proto = self.i_pr["prototypes"].numpy()
        self.T_a = float(json.loads((M / "calib" / "audio.json").read_text())["temperature"])
        self.T_i = float(json.loads((M / "calib" / "image.json").read_text())["temperature"])
        self.thresh = yaml.safe_load((M / "openset" / "thresholds.yaml").read_text())
        self.qhat = json.loads((M / "conformal" / "qhat.json").read_text())
        with (M / "noise_gate" / "audio_noise_gate.pkl").open("rb") as f:
            self.ng_a = pickle.load(f)
        with (M / "noise_gate" / "image_noise_gate.pkl").open("rb") as f:
            self.ng_i = pickle.load(f)
        self.a_bank = np.load(M / "openset" / "audio_train_known_bank.f16.npy").astype(np.float32)
        self.i_bank = np.load(M / "openset" / "image_train_known_bank.f16.npy").astype(np.float32)
        fm = M / "openset" / "image_feat_model.npz"
        self.i_fm = load_feature_model(fm) if fm.exists() else None
        self.i_tax = torch.load(M / "taxonomy" / "image_taxonomy.pt", map_location="cpu", weights_only=False)
        self.st_a, self.tau_k_a, self.tau_u_a = thresholds_for(self.thresh, "audio")
        self.st_i, self.tau_k_i, self.tau_u_i = thresholds_for(self.thresh, "image")
        self.min_prob_i = float(self.thresh["image"].get("min_known_prob", 0.0))
        self.tau_noise_a = float(self.ng_a["tau_noise"])
        self.tau_noise_i = float(self.ng_i["tau_noise"])
        sc_p = M / "noise_gate" / "scene_change.json"
        self.scene = json.loads(sc_p.read_text()) if sc_p.exists() else {"enabled": False}
        self.perch_map = load_perch_map(M / "openset" / MAP_FILE)
        self.perch_k = int(self.thresh["audio"].get("perch_agreement_top_k", DEFAULT_TOP_K))
        self.lin_a = torch.nn.Linear(self.a_lr["dim"], len(self.a_lr["classes"]))
        self.lin_a.load_state_dict(self.a_lr["state_dict"])
        self.lin_a.eval()
        self.lin_i = torch.nn.Linear(self.i_lr["dim"], len(self.i_lr["classes"]) + 1)
        self.lin_i.load_state_dict(self.i_lr["state_dict"])
        self.lin_i.eval()
        self.sp_tax, self.fam_tax = _build_species_taxonomy_lookup(cfg)
        self._perch_names: list[str] | None = None
        self.lookalikes = load_lookalikes(M / "openset")
        self.la_k = int(self.thresh["image"].get("lookalike_k", 10))
        self.la_tau = float(self.thresh["image"].get("lookalike_tau", 1.01))
        self.groups = load_group_steps(M, {"audio": list(self.a_lr["classes"]), "image": list(self.i_lr["classes"])})

    @property
    def perch_names(self) -> list[str]:
        if self._perch_names is None:
            from ooty_ml.encoders import load_perch2_onnx

            self._perch_names = [str(n) for n in getattr(load_perch2_onnx(), "classes", [])]
        return self._perch_names

    # ---- audio
    def audio_scores(self, emb: np.ndarray) -> tuple[np.ndarray, int, np.ndarray, np.ndarray]:
        with torch.no_grad():
            lg = self.lin_a(torch.tensor(emb, dtype=torch.float32)).numpy()
        win_ens = 0.5 * lg + 0.5 * (emb @ self.a_proto.T) * 10.0
        best_w = int(np.argmax(win_ens.max(axis=1)))
        clip_emb = l2_normalize(emb.mean(axis=0, keepdims=True))[0]
        return win_ens.max(axis=0), best_w, clip_emb, win_ens

    def audio_settled(self, emb: np.ndarray, perch_idx: np.ndarray, p_stop: float) -> bool:
        """Early-stop test: the windows seen so far already give a confident, Perch-confirmed known."""
        clip_lg, _, clip_emb, _ = self.audio_scores(emb)
        probs = _softmax((clip_lg / self.T_a)[None, :])[0]
        top_i = int(np.argmax(probs))
        if probs[top_i] < p_stop:
            return False
        s = float(open_set_score(self.st_a, clip_lg[None, :], self.T_a, emb=clip_emb[None, :], bank=self.a_bank)[0])
        if s < self.tau_k_a:
            return False
        sp = self.a_lr["classes"][top_i]
        return self.perch_map is None or perch_agrees_top(sp, perch_idx, self.perch_map, self.perch_k)


def decide_audio(m: Models, fe: dict[str, Any], path: Path) -> dict[str, Any]:
    emb = fe["emb"]
    clip_lg, best_w, clip_emb, _ = m.audio_scores(emb)
    t0 = float(fe["win_start"][best_w])
    t_range = f"{t0:.1f}-{t0 + 5.0:.1f}s"
    probs = _softmax((clip_lg / m.T_a)[None, :])[0]
    q = audio_quality(fe)
    xq = np.array([[q[c] for c in m.ng_a["qual_cols"]]], dtype=np.float32)
    x_ng = np.concatenate([clip_emb[None, :], (xq - m.ng_a["q_mean"]) / m.ng_a["q_std"]], axis=1)
    p_noise = float(m.ng_a["clf"].predict_proba(x_ng)[0, 0])
    os_score = float(open_set_score(m.st_a, clip_lg[None, :], m.T_a, emb=clip_emb[None, :], bank=m.a_bank)[0])
    bucket, reason = decide_bucket(p_noise=p_noise, tau_noise=m.tau_noise_a, score=os_score, tau_known=m.tau_k_a, tau_unknown=m.tau_u_a)
    grp, p_g = "", float("nan")
    gs = m.groups.get("audio")
    if gs is not None and gs.enabled:
        probs, bucket, reason, grp, p_g, _ = apply_group_step(gs, clip_emb, clip_lg, m.T_a, probs, bucket, reason)
    top_i = int(np.argmax(probs))
    closest_sp = m.a_lr["classes"][top_i]
    proto_sim = float(clip_emb @ m.a_proto[top_i])
    best_perch = int(fe["perch_idx"][int(np.argmax(fe["perch_val"][:, 0])), 0])
    perch_top = m.perch_names[best_perch] if m.perch_names else ""
    if bucket == "known" and m.perch_map is not None and not perch_agrees_top(closest_sp, fe["perch_idx"], m.perch_map, m.perch_k):
        bucket, reason = "unfamiliar_biological", "perch_disagrees"
    qhat_a = float(m.qhat["audio"]["qhat"])
    cset = [m.a_lr["classes"][j] for j in range(len(probs)) if probs[j] >= (1.0 - qhat_a)]
    tax = m.sp_tax.get(closest_sp, {})
    is_known, is_unk = bucket == "known", bucket == "unfamiliar_biological"
    grp_perch = ""
    if gs is not None and gs.enabled and gs.perch_label_group is not None:
        pv = perch_group_vote(gs.perch_label_group, fe["perch_idx"], fe["perch_val"], len(gs.groups))
        grp_perch = gs.groups[int(np.argmax(pv))]
        w = float(gs.params.get("w_perch_place", 0.0))
        if is_unk and w > 0 and reason != "group_without_known_species":  # cross-check: placement only
            mix = (1 - w) * gs.group_probs(clip_emb) + w * pv
            grp, p_g = gs.groups[int(np.argmax(mix))], float(mix.max())
    if is_unk and grp and p_g >= gs.params["tau_group"]:
        tax = _group_taxonomy(m, grp, tax, gs)
    return {
        "observation_id": path.stem,
        "file_path": str(path),
        "modality": "audio",
        "group": grp,
        "group_prob": round(p_g, 4),
        "group_perch": grp_perch,
        "bucket": bucket,
        "reason": reason,
        "perch_top": perch_top,
        "openset_score": round(os_score, 6),
        "p_noise": round(p_noise, 4),
        "species": closest_sp if is_known else "",
        "closest_known": closest_sp,
        "closest_similarity": round(proto_sim, 4),
        "threshold": round(m.tau_k_a, 4),
        "calibrated_prob": round(float(probs[top_i]), 4),
        "confidence_band": _confidence_band(float(probs[top_i])),
        "conformal_set": json.dumps(cset),
        "audio_weight": 1.0,
        "image_weight": 0.0,
        "conflict_mass": 0.0,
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


def decide_image(m: Models, fe: dict[str, Any], path: Path) -> dict[str, Any]:
    emb = fe["emb"].astype(np.float32)
    no_det, conf = bool(fe["no_det"]), float(fe["md_conf"])
    box = [float(v) for v in fe["box"]]
    with torch.no_grad():
        lg = m.lin_i(torch.tensor(emb[None, :], dtype=torch.float32)).numpy()[0, : len(m.i_lr["classes"])]
    ens = 0.5 * lg + 0.5 * (emb @ m.i_proto.T) * 15.0
    probs = _softmax((ens / m.T_i)[None, :])[0]
    iq = image_quality(fe)
    xiq_n = (np.array([[iq[c] for c in m.ng_i["qual_cols"]]], dtype=np.float32) - m.ng_i["q_mean"]) / m.ng_i["q_std"]
    x_ing = np.concatenate([emb[None, :], xiq_n], axis=1) if m.ng_i.get("uses_embedding") else xiq_n
    p_noise = float(m.ng_i["clf"].predict_proba(x_ing)[0, 0])
    os_score = float(open_set_score(m.st_i, ens[None, :], m.T_i, emb=emb[None, :], bank=m.i_bank, feat_model=m.i_fm)[0])
    bucket, reason = decide_bucket(p_noise=p_noise, tau_noise=m.tau_noise_i, score=os_score, tau_known=m.tau_k_i, tau_unknown=m.tau_u_i)
    if bucket == "noise" and not no_det and conf >= MD_ANIMAL_OVERRIDE:
        # a confident MegaDetector animal box is never thrown away as noise (no cost on val)
        bucket, reason = decide_bucket(p_noise=0.0, tau_noise=1.0, score=os_score, tau_known=m.tau_k_i, tau_unknown=m.tau_u_i)
    grp, p_g = "", float("nan")
    gs = m.groups.get("image")
    if gs is not None and gs.enabled:
        probs, bucket, reason, grp, p_g, _ = apply_group_step(gs, emb, ens, m.T_i, probs, bucket, reason)
    elif bucket == "known" and float(probs.max()) < m.min_prob_i:
        bucket, reason = "unfamiliar_biological", "low_classifier_confidence"
    la_frac, la_name = float("nan"), ""
    if m.lookalikes is not None:
        la_frac, la_name = lookalike_vote(emb, m.i_bank, *m.lookalikes, m.la_k)
        if bucket == "known" and la_frac >= m.la_tau:
            bucket, reason = "unfamiliar_biological", "looks_like_non_target_species"
    top_i = int(np.argmax(probs))
    closest_sp = m.i_lr["classes"][top_i]
    proto_sim = float(emb @ m.i_proto[top_i])
    qhat_i = float(m.qhat["image"]["qhat"])
    cset = [m.i_lr["classes"][j] for j in range(len(probs)) if probs[j] >= (1.0 - qhat_i)]
    is_known, is_unk = bucket == "known", bucket == "unfamiliar_biological"
    tax = m.sp_tax.get(closest_sp, {})
    pred_fam = tax.get("family", "")
    if is_unk and m.i_tax.get("families"):  # unfamiliar: family zero-shot via BioCLIP 2, never species
        fams = [str(f) for f in m.i_tax["families"]]
        sims = emb @ m.i_tax["fam_emb"].T
        if grp and p_g >= gs.params["tau_group"]:  # only families of the predicted group
            ok = np.array([_same_group(m.fam_tax.get(f, {}).get("class", ""), grp) for f in fams])
            if ok.any():
                sims = np.where(ok, sims, -np.inf)
        pred_fam = fams[int(np.argmax(sims))]
        tax = {**m.fam_tax.get(pred_fam, {"kingdom": "Animalia"}), "family": pred_fam}
        if grp and p_g >= gs.params["tau_group"]:
            tax["class"] = grp
    if reason == "looks_like_non_target_species" and la_name in LA_TAX:
        c_, o_, f_ = LA_TAX[la_name]
        tax = {"kingdom": "Animalia", "phylum": "Chordata", "class": c_, "order": o_, "family": f_}
        pred_fam = f_
    return {
        "observation_id": path.stem,
        "file_path": str(path),
        "modality": "image",
        "group": grp,
        "group_prob": round(p_g, 4),
        "bucket": bucket,
        "reason": reason,
        "openset_score": round(os_score, 6),
        "p_noise": round(p_noise, 4),
        "species": closest_sp if is_known else "",
        "closest_known": closest_sp,
        "closest_similarity": round(proto_sim, 4),
        "threshold": round(m.tau_k_i, 4),
        "calibrated_prob": round(float(probs[top_i]), 4),
        "confidence_band": _confidence_band(float(probs[top_i])),
        "conformal_set": json.dumps(cset),
        "audio_weight": 0.0,
        "image_weight": 1.0,
        "conflict_mass": 0.0,
        "ecology_flag": "none",
        "audio_time_range": "",
        "image_box": json.dumps([round(v, 1) for v in box]) if not no_det else "",
        "md_conf": round(conf, 4),
        "lookalike_share": round(la_frac, 3),
        "lookalike": la_name,
        "kingdom": tax.get("kingdom", "Animalia") if (is_known or is_unk) else "",
        "phylum": tax.get("phylum", "Chordata") if (is_known or is_unk) else "",
        "class": tax.get("class", "") if (is_known or is_unk) else "",
        "order": tax.get("order", "") if (is_known or is_unk) else "",
        "family": pred_fam if (is_known or is_unk) else "",
        "genus": tax.get("genus", "") if is_known else "",
        "predicted_species": tax.get("species", "") if is_known else "",
    }


def _same_group(cls: str, grp: str) -> bool:
    norm = {"Reptilia": "Squamata", "Testudines": "Squamata"}
    return norm.get(cls, cls) == grp


def _group_taxonomy(m: Models, grp: str, tax: dict[str, str], gs) -> dict[str, str]:
    """Taxonomy for an unfamiliar file whose group is known: keep the closest species' lineage only if it
    is in that group; otherwise class only."""
    if _same_group(tax.get("class", ""), grp):
        return tax
    kingdom, phylum = "Animalia", ("Arthropoda" if grp == "Insecta" else "Chordata")
    return {"kingdom": kingdom, "phylum": phylum, "class": grp, "order": "", "family": ""}


def list_inputs(input_path: Path) -> tuple[list[Path], list[Path]]:
    if input_path.is_file():
        files = [input_path]
    else:
        files = sorted(p for p in input_path.rglob("*") if p.is_file() and p.suffix.lower() in (AUDIO_EXTS | IMAGE_EXTS))
    return [p for p in files if p.suffix.lower() in AUDIO_EXTS], [p for p in files if p.suffix.lower() in IMAGE_EXTS]


def apply_scene_change(sp: dict, rows: list[dict], paths: list[Path], feats: list[dict]) -> None:
    """Camera-trap sequences: a weak, small box where nothing changed vs neighbouring frames -> noise (in place)."""
    for r in rows:
        r["scene_change"] = float("nan")
    if not sp.get("enabled"):
        return
    todo = [k for k, r in enumerate(rows) if r["bucket"] != "noise" and 0 < r["md_conf"] < sp["max_md_conf"]]
    items = []
    for k in todo:
        fe = feats[k]
        box = fe.get("box")
        box = [float(v) for v in box] if box is not None and len(box) == 4 else None
        items.append((paths[k], box, int(fe.get("width") or 0), int(fe.get("height") or 0)))
    for k, (it, sc) in zip(todo, zip(items, change_scores(items))):
        r = rows[k]
        r["scene_change"] = round(sc["chg"], 3)
        box, w, h = it[1], it[2], it[3]
        area = (box[2] - box[0]) * (box[3] - box[1]) / (w * h) if box and w and h else 1.0
        if sc["chg"] < sp["tau_change"] and sc["static_diff"] < sp["max_static_diff"] and area < sp["max_box_area"]:
            r.update(bucket="noise", reason="no_change_in_box", species="", predicted_species="", conformal_set="[]",
                     kingdom="", phylum="", **{"class": ""}, order="", family="", genus="")


def predict_path(
    cfg: MLConfig,
    input_path: Path,
    out_path: Path,
    *,
    meta_csv: Path | None = None,
    device: str = "auto",
    keep_embeddings: bool = False,
    cache: FeatureCache | None | bool = True,
    early_stop: float | None = None,
    batch_size: int = 32,
) -> pd.DataFrame:
    """Run multimodal inference on a file or folder and write preds.parquet.

    cache: True = default feature cache, False/None = no cache, or a FeatureCache.
    early_stop: if set (e.g. 0.99), long audio stops encoding once a Perch-confirmed known has this probability.
    """
    aud_files, img_files = list_inputs(input_path)
    fc = default_cache(cfg) if cache is True else (cache if isinstance(cache, FeatureCache) else FeatureCache(None))
    m = Models(cfg)
    log = lambda s: print(f"[predict] {s}", flush=True)  # noqa: E731
    rows: list[dict[str, Any]] = []
    embs: dict[str, np.ndarray] = {}  # file_path -> window (audio) or crop (image) embeddings

    if aud_files:
        stop = (lambda e, idx: m.audio_settled(e, idx, early_stop)) if early_stop else None
        for ap, fe in zip(aud_files, extract_audio(aud_files, fc, early_stop=stop, log=log)):
            rows.append(decide_audio(m, fe, ap))
            if keep_embeddings:
                embs[str(ap)] = fe["emb"].astype(np.float32)

    if img_files:
        dev, why = resolve_device(device)
        if dev == "cpu":
            set_cpu_threads()
        log(f"image models on {dev} ({why})")
        img_feats = extract_image(img_files, fc, device=dev, batch_size=batch_size, log=log, cfg=cfg)
        img_rows = [decide_image(m, fe, ip) for ip, fe in zip(img_files, img_feats)]
        apply_scene_change(m.scene, img_rows, img_files, img_feats)
        rows.extend(img_rows)
        if keep_embeddings:
            for ip, fe in zip(img_files, img_feats):
                embs[str(ip)] = fe["emb"][None, :].astype(np.float32)

    df = pd.DataFrame(rows)
    meta = read_meta(meta_csv)
    if meta is not None:
        from ooty_ml.context_data import context_dir

        ctx, ctx_params = load_context(cfg.ml_models_dir, context_dir(cfg) / "ecoregions")
        if ctx is None:
            log("meta CSV given but no context model (models/ooty_ml/context): cross-checks skipped")
        else:
            df = apply_crosscheck(df, meta, ctx, ctx_params, m.sp_tax)
    df = add_explanations(df, m)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)
    if keep_embeddings:
        df.attrs["embeddings"] = embs  # not written to parquet; used by intake adaptation
    return df
