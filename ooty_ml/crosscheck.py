"""Cross-check loop (step 3 of the tree + loop design): context checks after the per-file decisions.

Input: predict's per-file table + an optional metadata CSV (column `file` = path or file name; optional
`recorded_at`, `lat`, `lon`, `biome`, `event_id`). For a file called a known species:
  * place   — km from the file to the nearest wild record of that species (GBIF + train coordinates).
  * season  — share of the species' records in this month (+-1 month smoothing), from records within
              1,000 km when the location is known (seasons differ by hemisphere / latitude).
  * habitat — share of the species' records in the file's biome (RESOLVE Ecoregions 2017 at the file's
              coordinates, or the `biome` column).
Each check only sets a value + `ecology_flag` unless its rule is enabled in params (chosen on val).
  * sound vs camera — files sharing an `event_id`, compared by scientific name.
Context data comes from `python -m ooty_ml context-data` (online, once) and `python -m ooty_ml context`.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ooty_ml.config import MLConfig
from ooty_ml.context_model import Biomes, ContextIndex, build_points
from ooty_ml.taxonomy_table import clean

CTX_DIR = "context"
_RULES = {"place_enabled": False, "tau_km": 1500.0, "season_enabled": False, "tau_season": 0.0,
          "habitat_enabled": False, "tau_biome": 0.0, "min_records": 20}
DEFAULT_PARAMS = {
    "audio": dict(_RULES),
    "image": dict(_RULES),
    "event_conflict_enabled": False,
    "event_promote_enabled": False,
    "flag_km": 1500.0,
    "flag_season": 0.02,
    "flag_biome": 0.02,
}


def canonical(sp_tax: dict[str, dict[str, str]], key: str) -> str:
    t = sp_tax.get(key, {})
    name = clean(t.get("species")) or clean(t.get("scientific_name")) or key
    return " ".join(name.split()[:2]).lower()


def _train_points(cfg: MLConfig, mod: str) -> dict[str, np.ndarray]:
    sil = "media_audio.parquet" if mod == "audio" else "media_images.parquet"
    s = pd.read_parquet(cfg.silver_dir / sil, columns=["item_id", "split", "role", "species_key", "recorded_at", "lat", "lon"])
    s = s[(s["split"] == "train") & (s["role"] == "known")].drop_duplicates("item_id").dropna(subset=["lat", "lon"])
    mo = pd.to_datetime(s["recorded_at"], errors="coerce", utc=True).dt.month.fillna(0)
    s = s.assign(month=mo)
    return {str(k): g[["lat", "lon", "month"]].to_numpy(float) for k, g in s.groupby("species_key")}


def save_context(cfg: MLConfig, sp_tax: dict[str, dict[str, str]] | None = None) -> Path:
    """Build per-species points (GBIF build half + train coordinates) with month and biome."""
    import torch

    from ooty_ml.context_data import context_dir

    src = context_dir(cfg)
    occ = pd.read_parquet(src / "gbif_occurrences.parquet")
    mcp = src / "gbif_month_counts.parquet"
    mcounts = pd.read_parquet(mcp) if mcp.exists() else None
    keys = json.loads((src / "species_keys.json").read_text())
    biomes = Biomes(src / "ecoregions")
    out: dict[str, Any] = {}
    for mod in ("audio", "image"):
        classes = torch.load(cfg.ml_models_dir / "heads" / f"{mod}_logreg.pt", map_location="cpu", weights_only=False)["classes"]
        out[mod] = build_points(occ, {c: keys[c] for c in classes if keys.get(c)}, _train_points(cfg, mod), biomes, mcounts)
    d = cfg.ml_models_dir / CTX_DIR
    d.mkdir(parents=True, exist_ok=True)
    (d / "points.json").write_text(json.dumps(out))
    pp = d / "params.json"
    if not pp.exists():
        pp.write_text(json.dumps(DEFAULT_PARAMS, indent=1) + "\n")
    return d


class Context:
    """Loaded context: per-modality indexes + a lazy biome lookup."""

    def __init__(self, points: dict[str, Any], eco_dir: Path | None):
        self.idx = {mod: ContextIndex(p) for mod, p in points.items()}
        self._eco_dir, self._biomes = eco_dir, None

    def biome_at(self, lat: float, lon: float) -> tuple[str, str]:
        if self._biomes is None:
            if self._eco_dir is None or not Path(self._eco_dir).exists():
                return "", ""
            self._biomes = Biomes(self._eco_dir)
        b, e = self._biomes.lookup(np.array([lat]), np.array([lon]))
        return b[0], e[0]


def load_context(models_dir: Path, eco_dir: Path | None = None) -> tuple[Context | None, dict[str, Any]]:
    d = models_dir / CTX_DIR
    ctx = None
    if (d / "points.json").exists():
        ctx = Context(json.loads((d / "points.json").read_text()), eco_dir)
    params = json.loads((d / "params.json").read_text()) if (d / "params.json").exists() else {}
    merged = json.loads(json.dumps(DEFAULT_PARAMS))
    for k, v in params.items():
        if isinstance(v, dict) and k in merged:
            merged[k].update(v)
        else:
            merged[k] = v
    return ctx, merged


def _f(v) -> float | None:
    try:
        x = float(clean(v))
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def _unfamiliar(df: pd.DataFrame, i, reason: str) -> None:
    df.at[i, "bucket"], df.at[i, "reason"] = "unfamiliar_biological", reason
    for col in ("species", "genus", "predicted_species"):
        if col in df.columns:
            df.at[i, col] = ""


def apply_crosscheck(
    preds: pd.DataFrame, meta: pd.DataFrame | None, ctx: Context | None, params: dict[str, Any],
    sp_tax: dict[str, dict[str, str]],
) -> pd.DataFrame:
    """Add context columns and apply the enabled rules. Returns a new table."""
    df = preds.copy()
    for col, v in (("season_p", np.nan), ("range_km", np.nan), ("biome_p", np.nan), ("biome", ""), ("ecoregion", ""),
                   ("event_id", ""), ("cross_check", "")):
        df[col] = v
    if "ecology_flag" not in df.columns:
        df["ecology_flag"] = "none"
    if meta is None or df.empty:
        return df
    meta = meta.reset_index(drop=True)
    by_path, by_name = _meta_index(meta)
    for i, r in df.iterrows():
        fp = str(r["file_path"])
        j = by_path.get(fp)
        if j is None:
            j = next((by_path[k] for k in by_path if k and fp.endswith("/" + k.lstrip("/"))), None)
        if j is None:
            j = by_name.get(Path(fp).name)
        if j is None:
            continue
        mrow = meta.iloc[j]
        df.at[i, "event_id"] = clean(mrow.get("event_id", ""))
        lat, lon = _f(mrow.get("lat")), _f(mrow.get("lon"))
        if ctx is not None and lat is not None and lon is not None:
            b, e = (clean(mrow.get("biome", "")), "") if clean(mrow.get("biome", "")) else ctx.biome_at(lat, lon)
            df.at[i, "biome"], df.at[i, "ecoregion"] = b, e
        mod, sp = r["modality"], r["closest_known"]
        if r["bucket"] != "known" or ctx is None or mod not in ctx.idx or not ctx.idx[mod].has(sp):
            continue
        ix, p = ctx.idx[mod], params[mod]
        flags = []
        if lat is not None and lon is not None:
            km = ix.range_km(sp, lat, lon)
            df.at[i, "range_km"] = round(km, 1)
            if km > float(params["flag_km"]):
                flags.append("far_from_known_records")
            if p["place_enabled"] and km > p["tau_km"]:
                _unfamiliar(df, i, "outside_known_range")
            bp, nb = ix.biome_p(sp, df.at[i, "biome"])
            if nb >= p["min_records"] and not math.isnan(bp):
                df.at[i, "biome_p"] = round(bp, 4)
                if bp < float(params["flag_biome"]):
                    flags.append("unusual_habitat")
                if p["habitat_enabled"] and bp < p["tau_biome"] and df.at[i, "bucket"] == "known":
                    _unfamiliar(df, i, "unusual_habitat")
        t = pd.to_datetime(clean(mrow.get("recorded_at", "")) or None, errors="coerce", utc=True)
        if t is not None and not pd.isna(t):
            sp_m, nm, _ = ix.season_p(sp, int(t.month), lat, lon, min_n=p["min_records"])
            if not math.isnan(sp_m):
                df.at[i, "season_p"] = round(sp_m, 4)
                if sp_m < float(params["flag_season"]):
                    flags.append("unusual_season")
                if p["season_enabled"] and sp_m < p["tau_season"] and df.at[i, "bucket"] == "known":
                    _unfamiliar(df, i, "out_of_season")
        if flags:
            df.at[i, "ecology_flag"] = ",".join(flags)
    # sound vs camera, per event (files sharing event_id; species compared by scientific name)
    for _, g in df[df["event_id"] != ""].groupby("event_id"):
        if g["modality"].nunique() < 2:
            continue
        kn = g[g["bucket"] == "known"]
        names = {canonical(sp_tax, s) for s in kn["closest_known"]}
        if len(kn) and kn["modality"].nunique() == 2 and len(names) > 1:
            # disagreement: the more confident call stands, the others become ambiguous
            win = kn["calibrated_prob"].astype(float).idxmax()
            lose = [x for x in kn.index if canonical(sp_tax, df.at[x, "closest_known"]) != canonical(sp_tax, df.at[win, "closest_known"])]
            df.loc[kn.index, "cross_check"] = "sound_and_camera_disagree"
            if params.get("event_conflict_enabled") and lose:
                df.loc[lose, "bucket"] = "ambiguous"
                df.loc[lose, "reason"] = "sound_camera_conflict"
                df.loc[lose, ["species", "genus", "predicted_species"]] = ""
            continue
        if len(kn) and kn["modality"].nunique() == 2:
            df.loc[kn.index, "cross_check"] = "sound_and_camera_agree"
            continue
        if len(kn):
            name = next(iter(names))
            for x in g.index.difference(kn.index):
                same = canonical(sp_tax, df.at[x, "closest_known"]) == name
                if same and df.at[x, "bucket"] != "noise" and params.get("event_promote_enabled"):
                    sk = df.at[x, "closest_known"]
                    t = sp_tax.get(sk, {})
                    df.at[x, "bucket"], df.at[x, "reason"] = "known", "confirmed_by_other_modality"
                    df.at[x, "species"] = sk
                    for col in ("kingdom", "phylum", "class", "order", "family", "genus"):
                        if col in df.columns:
                            df.at[x, col] = t.get(col, df.at[x, col])
                    df.at[x, "predicted_species"] = t.get("species", "")
                    df.loc[[x, *kn.index], "cross_check"] = "promoted_by_other_modality"
                else:
                    df.loc[kn.index, "cross_check"] = "single_modality_known"
    return df


def read_meta(meta_csv: Path | None) -> pd.DataFrame | None:
    if meta_csv is None:
        return None
    m = pd.read_csv(meta_csv, dtype=str)
    m.columns = [c.strip().lower() for c in m.columns]
    if "file" not in m.columns:
        raise ValueError("meta CSV needs a `file` column (file name or path)")
    m["file"] = m["file"].map(lambda p: str(p).strip())
    return m.drop_duplicates("file")


def _meta_index(meta: pd.DataFrame) -> tuple[dict[str, int], dict[str, int]]:
    """file string -> row, and bare name -> row for names that occur once (paths win over names)."""
    by_path = {str(f): i for i, f in enumerate(meta["file"])}
    names = pd.Series([Path(str(f)).name for f in meta["file"]])
    uniq = names[~names.duplicated(keep=False)]
    return by_path, {n: int(i) for i, n in uniq.items()}


