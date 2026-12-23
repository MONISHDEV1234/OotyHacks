"""Raw challenge tables → clean tables. Nothing is dropped silently: every change is counted by reason.

A sensor that recorded nothing is "unknown", never "absent".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

KEYS = {
    "sites": ["site_id"],
    "species": ["species_id"],
    "surveys": ["survey_id"],
    "detector_outputs": ["survey_id", "species_id"],
    "habitat_by_wave": ["site_id", "wave"],
    "reference_occupancy": ["site_id", "species_id", "wave"],
}
OPTIONAL = {"reference_occupancy"}
UNIT = (0.0, 1.0)
RANGES = {
    "sites": {"elevation_m": (-500, 9000), "initial_canopy": UNIT, "initial_isolation": UNIT, "audit_cost": (0, 1e6)},
    "species": {"audio_suitability": UNIT, "camera_suitability": UNIT, "conservation_weight": (0, 1e6)},
    "surveys": {
        "scheduled_minutes": (1, 1e6),
        "active_minutes": (0, 1e6),
        "noise_index": UNIT,
        "obstruction_index": UNIT,
        "rain_index": UNIT,
    },
    "detector_outputs": {"model_score": UNIT, "event_count": (0, 1e6)},
    "habitat_by_wave": {
        "canopy_fraction": UNIT,
        "fragmentation": UNIT,
        "disturbance_index": UNIT,
        "water_availability": UNIT,
    },
    "reference_occupancy": {"occupied": UNIT},
}
BLANK = {"", "NA", "N/A", "NULL", "NONE", "NAN"}
YES_NO = {"1": 1.0, "TRUE": 1.0, "0": 0.0, "FALSE": 0.0}


@dataclass
class Tables:
    sites: pd.DataFrame
    species: pd.DataFrame
    surveys: pd.DataFrame
    detector_outputs: pd.DataFrame
    habitat_by_wave: pd.DataFrame
    reference_occupancy: pd.DataFrame
    waves: list[str]
    report: dict = field(default_factory=dict)
    quarantine: dict[str, pd.DataFrame] = field(default_factory=dict)


def _numeric(col: pd.Series, lo: float, hi: float) -> tuple[pd.Series, dict]:
    blank = col.isin(BLANK)
    percent = col.str.endswith("%") & (hi <= 1)  # only a 0–1 column can hold a percentage of itself
    num = pd.to_numeric(col.where(~percent, col.str.rstrip("%")).where(~blank), errors="coerce").astype(float)
    num = num.where(~percent, num / 100)
    unreadable = num.isna() & ~blank
    outside = num.notna() & ~num.between(lo, hi)
    return num.where(~outside), {
        "blank": int(blank.sum()),
        "percent_converted": int((percent & num.notna()).sum()),
        "unreadable": int(unreadable.sum()),
        "impossible_value": int(outside.sum()),
    }


def _one(path: Path, name: str) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    raw.columns = [c.strip().lower() for c in raw.columns]
    need = set(KEYS[name]) | set(RANGES[name])
    if missing := need - set(raw.columns):
        raise ValueError(f"{path.name}: missing column(s) {sorted(missing)}")
    df = raw.apply(lambda s: s.str.strip().str.upper())
    rep: dict = {"rows_in": len(df), "values": {}}
    ids = KEYS[name]
    rep["ids_rewritten"] = int((df[ids] != raw[ids]).any(axis=1).sum())
    exact = df.duplicated()
    df = df[~exact]
    for c, (lo, hi) in RANGES[name].items():
        df[c], counts = _numeric(df[c], lo, hi)
        if any(counts.values()):
            rep["values"][c] = {k: v for k, v in counts.items() if v}
    # same key, different content: we can't tell which is right, so none of them is used
    clash = df.duplicated(KEYS[name], keep=False)
    bad = df[clash].assign(reason="conflicting_rows_for_one_key")
    df = df[~clash]
    rep.update(exact_duplicates_removed=int(exact.sum()), quarantined_conflicts=int(clash.sum()))
    return df.reset_index(drop=True), rep, bad


def _known(df: pd.DataFrame, col: str, ids: pd.Series, bad: list[pd.DataFrame]) -> pd.DataFrame:
    ok = df[col].isin(set(ids))
    if (~ok).any():
        bad.append(df[~ok].assign(reason=f"unknown_{col}"))
    return df[ok].reset_index(drop=True)


def load(folder: Path, threshold: float = 0.55, recover: bool = True) -> Tables:
    out, report, quarantine = {}, {}, {}
    for name in KEYS:
        path = folder / f"{name}.csv"
        if not path.exists() and name in OPTIONAL:
            out[name] = pd.DataFrame(columns=[*KEYS[name], "occupied"])
            report[name] = {"rows_in": 0, "note": "file not provided"}
            quarantine[name] = []
            continue
        out[name], report[name], bad = _one(path, name)
        quarantine[name] = [bad]
    links = [
        ("surveys", "site_id", "sites"),
        ("habitat_by_wave", "site_id", "sites"),
        ("reference_occupancy", "site_id", "sites"),
        ("reference_occupancy", "species_id", "species"),
        ("detector_outputs", "species_id", "species"),
        ("detector_outputs", "survey_id", "surveys"),
    ]
    for child, col, parent in links:
        out[child] = _known(out[child], col, out[parent][col], quarantine[child])

    su = out["surveys"]
    over = su.active_minutes > su.scheduled_minutes
    su.loc[over, "active_minutes"] = np.nan
    silent = su.active_minutes == 0
    report["surveys"].update(active_longer_than_scheduled=int(over.sum()), sensor_recorded_nothing=int(silent.sum()))

    de = out["detector_outputs"]
    said = de.reported_detection.map(YES_NO)
    by_event = (de.event_count > 0).astype(float).where(de.event_count.notna())
    by_score = (de.model_score >= threshold).astype(float).where(de.model_score.notna())
    guess = by_event.fillna(by_score)
    de["detected"] = said.fillna(guess) if recover else said
    dead = de.survey_id.isin(su.survey_id[silent])
    de.loc[dead, "detected"] = np.nan
    report["detector_outputs"].update(
        report_blank=int(said.isna().sum()),
        report_recovered=int((said.isna() & de.detected.notna()).sum()),
        report_unknown_after_cleaning=int(de.detected.isna().sum()),
        report_disagrees_with_events=int((said.notna() & by_event.notna() & (said != by_event)).sum()),
    )
    waves = sorted(su.wave.unique(), key=lambda w: (len(w), w))
    for name in KEYS:
        parts = [b for b in quarantine[name] if len(b)]
        report[name].update(rows_out=len(out[name]), quarantined=sum(len(b) for b in parts))
        if parts:
            quarantine[name] = pd.concat(parts, ignore_index=True)
        else:
            quarantine.pop(name)
    return Tables(**out, waves=waves, report=report, quarantine=quarantine)
