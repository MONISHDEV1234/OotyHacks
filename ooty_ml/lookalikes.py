"""Look-alike bank: non-target species that resemble known ones (non-Indian deer, bison, cattle, goats).

Wild iNaturalist research-grade photos (CC0 / CC-BY / CC-BY-NC, via GBIF) are embedded exactly as in
predict (MegaDetector crop -> BioCLIP 2). At prediction, an image called `known` whose 10 nearest
neighbours (known train bank + look-alike bank) are at least half look-alikes becomes
`unfamiliar_biological` (`looks_like_non_target_species`).
Chosen on val + a tuning half of the bank species' photos; scored on 5 held-out look-alike species.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ooty_ml.config import MLConfig
from ooty_ml.encoders import l2_normalize

LA_TAX = {  # class, order, family of the bank species (placement when a file is rejected as one of them)
    "Odocoileus virginianus": ("Mammalia", "Artiodactyla", "Cervidae"), "Cervus elaphus": ("Mammalia", "Artiodactyla", "Cervidae"),
    "Dama dama": ("Mammalia", "Artiodactyla", "Cervidae"), "Bison bison": ("Mammalia", "Artiodactyla", "Bovidae"),
    "Bos taurus": ("Mammalia", "Artiodactyla", "Bovidae"), "Capra hircus": ("Mammalia", "Artiodactyla", "Bovidae"),
}
BANK = "image_lookalike_bank.f16.npy"
NAMES = "image_lookalike_names.txt"


def build_lookalike_bank(cfg: MLConfig, device: str = "auto") -> dict[str, Any]:
    from ooty_ml.extract import default_cache, extract_image
    from ooty_ml.runtime import resolve_device

    man = pd.read_csv(cfg.data_cfg.bronze_dir / "lookalikes" / "manifest.csv")
    man = man[man["role"] == "train"]  # held-out species stay out of the bank (they are the honest test)
    dev, _ = resolve_device(device)
    feats = extract_image([Path(p) for p in man["path"]], default_cache(cfg), device=dev, cfg=cfg)
    E = l2_normalize(np.stack([f["emb"] for f in feats]))
    d = cfg.ml_models_dir / "openset"
    np.save(d / BANK, E.astype(np.float16))
    (d / NAMES).write_text("\n".join(man["species"].astype(str)) + "\n")
    return {"bank": str(d / BANK), "images": int(len(E)), "species": sorted(man["species"].unique().tolist())}


def load_lookalikes(openset_dir: Path) -> tuple[np.ndarray, list[str]] | None:
    if not (openset_dir / BANK).exists():
        return None
    return np.load(openset_dir / BANK).astype(np.float32), (openset_dir / NAMES).read_text().split("\n")[:-1]


def lookalike_vote(emb: np.ndarray, known_bank: np.ndarray, la_bank: np.ndarray, la_names: list[str], k: int) -> tuple[float, str]:
    """Share of look-alikes among the k nearest neighbours, and the most common look-alike name among them."""
    s = np.concatenate([known_bank @ emb, la_bank @ emb])
    top = np.argpartition(-s, k)[:k]
    la = top[top >= len(known_bank)] - len(known_bank)
    name = pd.Series([la_names[i] for i in la]).mode().iat[0] if len(la) else ""
    return float(len(la) / k), name
