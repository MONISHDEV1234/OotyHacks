"""Second opinion for audio: does Perch 2's own classifier hear the species we are about to name?

Our heads only know ~30 species. On a soundscape full of birds they still pick the nearest known
species (SmartWilds, Ohio: 47/100 recordings called "green frog"; Perch heard mostly birds).
Perch 2 ships a classifier over ~15k species, birds included. The rule: a clip may be called
`known <species>` only if, in at least one 5 s window, Perch's top-k labels include that species.
Otherwise it is flagged `unfamiliar_biological` (reason `perch_disagrees`). Species Perch does not
cover are not gated.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

MAP_FILE = "perch_species_map.json"
DEFAULT_TOP_K = 3


def build_perch_map(cfg, perch_names: list[str]) -> dict[str, list[int]]:
    """species_key -> Perch class indices (binomial match; genus match for genus-level keys)."""
    idx = pd.read_parquet(cfg.gold_labels_dir / "audio_labels_clean.parquet")
    known = idx[idx.role == "known"].drop_duplicates("species_key")[["species_key", "scientific_name"]]
    low = {str(n).lower(): i for i, n in enumerate(perch_names)}
    out: dict[str, list[int]] = {}
    for sk, sci in known.itertuples(index=False):
        parts = str(sci).split()
        binom = " ".join(parts[:2]).lower()
        if binom in low:
            out[sk] = [low[binom]]
        elif len(parts) == 1:
            out[sk] = sorted(i for n, i in low.items() if n.split()[0] == parts[0].lower())
        else:
            out[sk] = []
    return out


def write_perch_map(cfg, perch_names: list[str], path: Path) -> dict[str, list[int]]:
    mp = build_perch_map(cfg, perch_names)
    path.write_text(json.dumps(mp, indent=1) + "\n")
    return mp


def load_perch_map(path: Path) -> dict[str, list[int]] | None:
    return json.loads(path.read_text()) if path.exists() else None


def perch_agrees(species: str, window_logits: np.ndarray, mp: dict[str, list[int]], top_k: int = DEFAULT_TOP_K) -> bool:
    """True if any window's Perch top-k contains the species (or Perch does not cover it)."""
    ids = set(mp.get(species, []))
    if not ids:
        return True
    top = np.argsort(-np.atleast_2d(window_logits), axis=1)[:, :top_k]
    return bool(np.isin(top, list(ids)).any())


def perch_agrees_top(species: str, top_idx: np.ndarray, mp: dict[str, list[int]], top_k: int = DEFAULT_TOP_K) -> bool:
    """Same rule as perch_agrees, from precomputed per-window top indices (sorted, best first)."""
    ids = set(mp.get(species, []))
    if not ids:
        return True
    return bool(np.isin(np.atleast_2d(top_idx)[:, :top_k], list(ids)).any())
