"""Session-level and site-species-wave feature tables.

Session features describe only the *observation process* (sensor, firmware, effort,
conditions, detector output). Site features describe only the *ecology* (habitat,
location, species). Keeping them apart is what lets the model tell "not there" from
"not detected".
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ooty_ml.ghost.data import WAVES, GhostData

TOD = {"dawn": 0, "day": 1, "night": 2}
SESSION_FEATS = [
    "score",
    "score_missing",
    "det",
    "events",
    "f2",
    "audio",
    "active_min",
    "active_frac",
    "noise_index",
    "obstruction_index",
    "rain_index",
    "tod",
    "suit",
    "sp_code",
]
SESSION_CAT = ["tod", "sp_code"]
PRIOR_FEATS = [
    "sp_code",
    "guild_code",
    "region_code",
    "wave_idx",
    "canopy_fraction",
    "fragmentation",
    "disturbance_index",
    "water_availability",
    "elevation_m",
    "initial_canopy",
    "initial_isolation",
    "d_canopy",
    "d_fragmentation",
    "d_disturbance",
    "d_water",
]
PRIOR_CAT = ["sp_code", "guild_code", "region_code"]
KEY = ["site_id", "species_id", "wave"]


def _codes(values: pd.Series, vocab: list[str]) -> pd.Series:
    return values.map({v: i for i, v in enumerate(vocab)}).astype(float)


def session_table(g: GhostData) -> pd.DataFrame:
    """One row per live (non-dead) session x species with any detector evidence."""
    sp_vocab = sorted(g.species.species_id)
    sv = g.surveys[~g.surveys.dead]
    m = g.detections.merge(sv, on="survey_id", how="inner")
    m = m.merge(g.species[["species_id", "audio_suitability", "camera_suitability"]], on="species_id", how="left")
    # sessions where the detector returned nothing at all carry no evidence
    m = m[m[["reported_detection", "model_score", "event_count"]].notna().any(axis=1)].copy()
    det = m.reported_detection
    s = m.model_score.copy()
    fill1 = s[det == 1].mean()
    fill0 = s[det == 0].mean()
    m["score_missing"] = s.isna().astype(float)
    s = s.where(s.notna(), np.where(det == 1, fill1, np.where(det == 0, fill0, np.nan)))
    m["score"] = s
    m["det"] = det.fillna((s > 0.5).astype(float))
    m["events"] = m.event_count
    m["f2"] = (m.firmware == "F2").astype(float)
    m["audio"] = (m.modality == "audio").astype(float)
    ratio = (m.active_minutes / m.scheduled_minutes).groupby(m.modality).transform("median")
    m["active_frac"] = (m.active_minutes / m.scheduled_minutes).fillna(ratio)
    m["active_min"] = m.active_frac * m.scheduled_minutes
    m["tod"] = m.time_of_day.map(TOD).astype(float)
    m["suit"] = np.where(m.audio == 1, m.audio_suitability, m.camera_suitability)
    m["sp_code"] = _codes(m.species_id, sp_vocab)
    m = m[m.score.notna()]
    return m.reset_index(drop=True)


def site_table(g: GhostData) -> pd.DataFrame:
    """One row per site x species x wave (all 120 sites), with ecology features."""
    sp = g.species
    st = g.sites
    grid = pd.MultiIndex.from_product([st.site_id, sp.species_id, WAVES], names=KEY).to_frame(index=False)
    hb = g.habitat.sort_values(["site_id", "wave"]).copy()
    w0 = hb[hb.wave == "W0"].set_index("site_id")
    hb["d_canopy"] = hb.canopy_fraction - hb.site_id.map(w0.canopy_fraction)
    hb["d_fragmentation"] = hb.fragmentation - hb.site_id.map(w0.fragmentation)
    hb["d_disturbance"] = hb.disturbance_index - hb.site_id.map(w0.disturbance_index)
    hb["d_water"] = hb.water_availability - hb.site_id.map(w0.water_availability)
    t = grid.merge(hb, on=["site_id", "wave"], how="left")
    t = t.merge(st, on="site_id", how="left").merge(sp, on="species_id", how="left")
    t["sp_code"] = _codes(t.species_id, sorted(sp.species_id))
    t["guild_code"] = _codes(t.guild, sorted(sp.guild.unique()))
    t["region_code"] = _codes(t.region, sorted(st.region.unique()))
    t["wave_idx"] = t.wave.str[1].astype(int)
    return t.sort_values(KEY).reset_index(drop=True)


def naive_table(sessions: pd.DataFrame, surveys: pd.DataFrame) -> pd.DataFrame:
    """Raw-detection summaries per site x species x wave (what a naive analysis sees)."""
    g = sessions.groupby(KEY)
    agg = pd.DataFrame(
        {
            "n_sessions": g.size(),
            "n_det": g.det.sum(),
            "max_score": g.score.max(),
            "mean_score": g.score.mean(),
            "sum_events": g.events.sum(min_count=1),
            "n_f2": g.f2.sum(),
            "n_audio": g.audio.sum(),
            "det_audio": g.apply(lambda x: (x.det * x.audio).sum(), include_groups=False),
            "det_f2": g.apply(lambda x: (x.det * x.f2).sum(), include_groups=False),
            "sum_active": g.active_min.sum(),
            "mean_noise": g.noise_index.mean(),
            "mean_rain": g.rain_index.mean(),
        }
    ).reset_index()
    agg["naive_detected"] = (agg.n_det > 0).astype(int)
    agg["frac_f2_det"] = np.where(agg.n_det > 0, agg.det_f2 / agg.n_det.clip(lower=1), 0.0)
    dead = surveys.groupby(["site_id", "wave"]).dead.mean().rename("dead_frac").reset_index()
    agg = agg.merge(dead, on=["site_id", "wave"], how="left")
    return agg
