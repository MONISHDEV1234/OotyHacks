"""Animal-group step (step 2 of the tree + loop design).

Tree, per file, after the noise gate:
  1. group head  — which animal group (class: Amphibia, Aves, Insecta, Mammalia, Squamata) is this?
  2. stop rules  — group has no known species (e.g. birds for audio)  -> unfamiliar_biological of that group
                   group head unsure (p < tau_group)                    -> unfamiliar_biological, group unknown
  3. specialist  — species chosen only among the known species of that group; if the specialist is unsure
                   (p < tau_spec) -> unfamiliar_biological of that group.
The group also places unfamiliar files (class, and family among that class's families).

Heads: logistic regression on the frozen embeddings, trained on the train split only (known species plus
auxiliary non-target species with taxonomy, e.g. BirdCLEF birds). Thresholds are chosen on val.
"""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from ooty_ml.config import MLConfig
from ooty_ml.encoders import l2_normalize
from ooty_ml.taxonomy_table import CURATED, clean

GROUP_DIR = "groups"
NORM = {"Reptilia": "Squamata", "Testudines": "Squamata", "Crocodylia": "Squamata"}
SOURCES = {
    "audio": ("audio_labels_clean.parquet", "media_audio.parquet", "audio_perch.f16.npy"),
    "image": ("image_labels_clean.parquet", "media_images.parquet", "img_bioclip.f16.npy"),
}
DEFAULT_PARAMS = {"enabled": False, "tau_group": 0.0, "tau_no_species": 0.5, "tau_spec": 0.0, "specialist": True,
                  "w_perch_place": 0.0}


def _genus_to_class(cfg: MLConfig) -> dict[str, str]:
    p = cfg.data_cfg.bronze_dir / "names" / "taxonomy_vocab.parquet"
    if not p.exists():
        return {}
    v = pd.read_parquet(p, columns=["genus", "class"]).fillna("")
    return v[v["genus"] != ""].drop_duplicates("genus").set_index("genus")["class"].to_dict()


def item_groups(cfg: MLConfig, modality: str) -> pd.DataFrame:
    """item_id -> group for every item: silver class, else curated table, else genus lookup; BirdCLEF = Aves."""
    gold, silver, _ = SOURCES[modality]
    g = pd.read_parquet(cfg.gold_labels_dir / gold).drop_duplicates("item_id")[["item_id", "species_key", "source", "role", "split"]]
    s = pd.read_parquet(cfg.silver_dir / silver, columns=["item_id", "class", "scientific_name"]).drop_duplicates("item_id")
    d = g.merge(s, on="item_id", how="left")
    g2c = _genus_to_class(cfg)
    out = []
    for cls, sk, sci, src in zip(d["class"], d["species_key"], d["scientific_name"], d["source"]):
        k = clean(cls)
        if not k and clean(sk) in CURATED:
            k = CURATED[clean(sk)][0]
        if not k and clean(sci):
            k = clean(g2c.get(clean(sci).split(" ")[0], ""))
        if not k and src == "birdclef":
            k = "Aves"
        out.append(NORM.get(k, k))
    d["group"] = out
    return d


def _item_embeddings(cfg: MLConfig, modality: str, items: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    gold, _, emb = SOURCES[modality]
    idx = pd.read_parquet(cfg.gold_labels_dir / gold, columns=["item_id"]).reset_index(drop=True)
    X = np.load(cfg.emb_dir / emb, mmap_mode="r")
    rows = idx[idx["item_id"].isin(set(items["item_id"]))]
    E = pd.DataFrame(np.asarray(X[rows.index.values], dtype=np.float32)).groupby(rows["item_id"].values).mean()
    return l2_normalize(E.values), list(E.index)


def train_group_heads(cfg: MLConfig) -> dict[str, Any]:
    """Fit one group head per modality on train items; save heads + species->group maps."""
    import torch

    out_dir = cfg.ml_models_dir / GROUP_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {}
    for mod in ("audio", "image"):
        d = item_groups(cfg, mod)
        tr = d[(d["split"] == "train") & d["role"].isin(["known", "aux", "soundscape_train", "outlier_exposure"]) & (d["group"] != "")]
        E, ids = _item_embeddings(cfg, mod, tr)
        y = tr.set_index("item_id").loc[ids, "group"].values
        clf = LogisticRegression(C=1.0, max_iter=4000, class_weight="balanced").fit(E, y)
        classes = torch.load(cfg.ml_models_dir / "heads" / f"{mod}_logreg.pt", map_location="cpu", weights_only=False)["classes"]
        known = d[d["role"] == "known"].drop_duplicates("species_key").set_index("species_key")["group"].to_dict()
        sp_group = {str(c): known.get(c, "") for c in classes}
        missing = [c for c, g in sp_group.items() if not g]
        if missing:
            raise ValueError(f"{mod}: no group for known species {missing}")
        head = {"clf": clf, "groups": [str(g) for g in clf.classes_], "species_group": sp_group}
        if mod == "audio":
            head["perch_label_group"] = perch_label_groups(cfg, head["groups"])
        with (out_dir / f"{mod}_group.pkl").open("wb") as f:
            pickle.dump(head, f)
        report[mod] = {"train_items": dict(pd.Series(y).value_counts()), "groups": [str(g) for g in clf.classes_]}
    pp = out_dir / "params.json"
    if not pp.exists():
        pp.write_text(json.dumps({"audio": dict(DEFAULT_PARAMS), "image": dict(DEFAULT_PARAMS)}, indent=1) + "\n")
    return report


def perch_label_groups(cfg: MLConfig, groups: list[str]) -> np.ndarray:
    """Perch 2 label index -> group index (-1 = none). Genus looked up in the taxonomy vocabulary, which
    has no birds: Perch labels it cannot place are taken as birds (Perch's label set is mostly birds)."""
    from ooty_ml.encoders import load_perch2_onnx

    g2c = _genus_to_class(cfg)
    out = []
    for n in (str(x) for x in load_perch2_onnx().classes):
        k = NORM.get(clean(g2c.get(n.split(" ")[0], "")), clean(g2c.get(n.split(" ")[0], ""))) or "Aves"
        out.append(groups.index(k) if k in groups else -1)
    return np.array(out, dtype=np.int16)


def perch_group_vote(label_group: np.ndarray, top_idx: np.ndarray, top_val: np.ndarray, n_groups: int, k: int = 5) -> np.ndarray:
    """Share of Perch's top-k label mass (exp logits, all windows) per group."""
    v = np.zeros(n_groups)
    gi = label_group[np.atleast_2d(top_idx)[:, :k].ravel()]
    w = np.exp(np.atleast_2d(top_val)[:, :k].ravel().astype(np.float64))
    for g, x in zip(gi, w):
        if g >= 0:
            v[g] += x
    return v / v.sum() if v.sum() > 0 else np.full(n_groups, 1.0 / n_groups)


class GroupStep:
    """Loaded group head + its tuned parameters for one modality."""

    def __init__(self, head: dict[str, Any], params: dict[str, Any], classes: list[str]):
        self.clf = head["clf"]
        self.groups: list[str] = head["groups"]
        self.params = {**DEFAULT_PARAMS, **params}
        self.classes = list(classes)
        self.perch_label_group = head.get("perch_label_group")
        sg = head["species_group"]
        self.members = {g: np.array([j for j, c in enumerate(self.classes) if sg.get(c) == g], dtype=int) for g in self.groups}

    @property
    def enabled(self) -> bool:
        return bool(self.params.get("enabled"))

    def group_probs(self, emb: np.ndarray) -> np.ndarray:
        return self.clf.predict_proba(np.atleast_2d(emb))[0]


def load_group_steps(models_dir: Path, classes: dict[str, list[str]]) -> dict[str, GroupStep]:
    d = models_dir / GROUP_DIR
    pp = d / "params.json"
    if not pp.exists():
        return {}
    params = json.loads(pp.read_text())
    out = {}
    for mod in ("audio", "image"):
        hp = d / f"{mod}_group.pkl"
        if hp.exists():
            with hp.open("rb") as f:
                out[mod] = GroupStep(pickle.load(f), params.get(mod, {}), classes[mod])
    return out


def apply_group_step(
    gs: GroupStep, emb: np.ndarray, logits: np.ndarray, T: float, probs: np.ndarray, bucket: str, reason: str
) -> tuple[np.ndarray, str, str, str, float, float]:
    """Return (probs, bucket, reason, group, p_group, p_species_within_group).

    `probs` is replaced by the specialist's distribution (zero outside the group, scaled by p_group so it
    stays a joint probability) when the group has known species and the specialist is on.
    """
    from ooty_ml.t6_t7_noise_calib import _softmax

    pg = gs.group_probs(emb)
    gi = int(np.argmax(pg))
    g, p_g = gs.groups[gi], float(pg[gi])
    mem = gs.members.get(g, np.array([], dtype=int))
    p_spec = float(probs.max())
    if len(mem) and gs.params["specialist"]:
        ps = _softmax((logits[mem] / T)[None, :])[0]
        probs = np.zeros_like(probs)
        probs[mem] = ps * p_g
        p_spec = float(ps.max())
    if bucket == "noise":
        return probs, bucket, reason, g, p_g, p_spec
    if not len(mem):
        if p_g >= gs.params["tau_no_species"]:
            return probs, "unfamiliar_biological", "group_without_known_species", g, p_g, p_spec
        return probs, bucket, reason, g, p_g, p_spec
    if bucket == "known":
        if p_g < gs.params["tau_group"]:
            return probs, "unfamiliar_biological", "group_unsure", g, p_g, p_spec
        if p_spec < gs.params["tau_spec"]:
            return probs, "unfamiliar_biological", "specialist_unsure", g, p_g, p_spec
    return probs, bucket, reason, g, p_g, p_spec
