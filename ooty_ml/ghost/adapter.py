"""Bridge from the platform's `predict` output to the Ghost Population detector schema.

`python -m ooty_ml predict` writes one row per audio/image file. Field deployments group
files into survey sessions; given a file -> survey_id map and a closest_known -> species_id
map, this produces detector_outputs.csv rows (survey_id, species_id, reported_detection,
model_score, event_count), so our own detector can feed the occupancy model exactly like
the organisers' synthetic detector does.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DETECTOR_COLS = ["survey_id", "species_id", "reported_detection", "model_score", "event_count"]


def preds_to_detector_outputs(preds: pd.DataFrame, sessions: pd.DataFrame, species_map: pd.DataFrame,
                              threshold: float = 0.5) -> pd.DataFrame:
    """preds: predict output (observation_id, bucket, closest_known, calibrated_prob).
    sessions: observation_id -> survey_id. species_map: closest_known -> species_id.

    model_score = highest calibrated probability for that species in the session (0 if never seen);
    event_count = number of files in the session the platform labelled as that known species.
    Files in the noise bucket carry no evidence. Every session x mapped species gets a row, so
    'not detected' is explicit rather than missing.
    """
    p = preds.merge(sessions[["observation_id", "survey_id"]], on="observation_id", how="inner")
    p = p.merge(species_map[["closest_known", "species_id"]], on="closest_known", how="inner")
    p = p[p.bucket != "noise"]
    p["is_event"] = (p.bucket == "known") & (p.calibrated_prob >= threshold)
    agg = p.groupby(["survey_id", "species_id"]).agg(model_score=("calibrated_prob", "max"),
                                                      event_count=("is_event", "sum")).reset_index()
    grid = pd.MultiIndex.from_product([sorted(sessions.survey_id.unique()), sorted(species_map.species_id.unique())],
                                      names=["survey_id", "species_id"]).to_frame(index=False)
    out = grid.merge(agg, on=["survey_id", "species_id"], how="left")
    out["model_score"] = out.model_score.fillna(0.0).round(4)
    out["event_count"] = out.event_count.fillna(0).astype(int)
    out["reported_detection"] = (out.model_score > threshold).astype(int)
    return out[DETECTOR_COLS]


def run_adapter(preds_path: str | Path, sessions_csv: str | Path, species_map_csv: str | Path,
                out_csv: str | Path, threshold: float = 0.5) -> dict:
    preds = pd.read_parquet(preds_path)
    out = preds_to_detector_outputs(preds, pd.read_csv(sessions_csv), pd.read_csv(species_map_csv), threshold)
    Path(out_csv).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_csv, index=False)
    return {"rows": int(len(out)), "sessions": int(out.survey_id.nunique()),
            "detections": int(out.reported_detection.sum()), "mean_score": float(np.round(out.model_score.mean(), 4))}
