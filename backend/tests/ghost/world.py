"""A tiny made-up survey campaign, for tests only. Never used to train or score the real model."""

import numpy as np
import pandas as pd
import yaml

from api.settings import ROOT

CONFIG = ROOT / "backend" / "config" / "ghost.yaml"


def config(**kw) -> dict:
    cfg = yaml.safe_load(CONFIG.read_text())
    cfg.update(bootstrap=3, input="in", output="out", evaluation={"folds": 2, "repeats": 1})
    cfg.update(kw)
    return cfg


def write_world(folder, n_sites=12, n_waves=3, seed=0):
    rng = np.random.default_rng(seed)
    folder.mkdir(parents=True, exist_ok=True)
    sites = [f"SITE-{i:03}" for i in range(n_sites)]
    waves = [f"W{t}" for t in range(n_waves)]
    pd.DataFrame(
        {
            "site_id": sites,
            "region": [("NORTH", "SOUTH")[i % 2] for i in range(n_sites)],
            "elevation_m": rng.integers(600, 2000, n_sites),
            "initial_canopy": rng.random(n_sites).round(3),
            "initial_isolation": rng.random(n_sites).round(3),
            "audit_cost": rng.integers(1, 4, n_sites),
        }
    ).to_csv(folder / "sites.csv", index=False)
    pd.DataFrame(
        {
            "species_id": ["SP01", "SP02"],
            "guild": ["amphibian", "canopy_bird"],
            "audio_suitability": [0.6, 0.8],
            "camera_suitability": [0.7, 0.3],
            "conservation_weight": [2, 1],
        }
    ).to_csv(folder / "species.csv", index=False)
    surveys, outputs, habitat, truth = [], [], [], []
    for i, s in enumerate(sites):
        z = (rng.random(2) < 0.5).astype(int)
        for w in waves:
            habitat.append([s, w, *rng.random(4).round(3)])
            for r in range(6):
                sid, audio = f"{s}-{w}-V{r:02}", r % 2 == 0
                full = 60 if audio else 240
                surveys.append(
                    [sid, s, w, r + 1, "audio" if audio else "camera", full, full - r, *rng.random(3).round(3)]
                    + [("F1", "F2")[r % 3 == 0], ("dawn", "day", "night")[r % 3]]
                )
                for k in (0, 1):
                    hit = rng.random() < (0.5 if z[k] else 0.05)
                    score = rng.uniform(0.55, 1) if hit else rng.uniform(0, 0.54)
                    outputs.append([sid, f"SP0{k + 1}", int(hit), round(score, 4), 2 * int(hit)])
            if i < n_sites * 2 // 3:
                truth += [[s, f"SP0{k + 1}", w, z[k]] for k in (0, 1)]
            z = np.where(rng.random(2) < 0.2, 1 - z, z)
    cond = ["noise_index", "obstruction_index", "rain_index"]
    head = ["survey_id", "site_id", "wave", "replicate", "modality", "scheduled_minutes", "active_minutes"]
    pd.DataFrame(surveys, columns=[*head, *cond, "firmware", "time_of_day"]).to_csv(folder / "surveys.csv", index=False)
    cols = ["survey_id", "species_id", "reported_detection", "model_score", "event_count"]
    pd.DataFrame(outputs, columns=cols).to_csv(folder / "detector_outputs.csv", index=False)
    cols = ["site_id", "wave", "canopy_fraction", "fragmentation", "disturbance_index", "water_availability"]
    pd.DataFrame(habitat, columns=cols).to_csv(folder / "habitat_by_wave.csv", index=False)
    cols = ["site_id", "species_id", "wave", "occupied"]
    pd.DataFrame(truth, columns=cols).to_csv(folder / "reference_occupancy.csv", index=False)
    return folder
