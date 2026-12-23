"""Load and clean the PS2 "Ghost Population" supplementary datasets.

Every repair is counted in an issues report, so the cleaning is auditable.
Nothing here reads reference_occupancy for BLIND sites: it only holds CAL rows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

FILES = ("species", "sites", "habitat_by_wave", "reference_occupancy", "surveys", "detector_outputs")
WAVES = ("W0", "W1", "W2", "W3")
UNIT_COLS_SURVEY = ("noise_index", "obstruction_index", "rain_index")
UNIT_COLS_HABITAT = ("canopy_fraction", "fragmentation", "disturbance_index", "water_availability")
NULL_TOKENS = {"", "NA", "N/A", "NAN", "NULL", "NONE", "-"}
BOOL_MAP = {"1": 1.0, "0": 0.0, "TRUE": 1.0, "FALSE": 0.0, "YES": 1.0, "NO": 0.0, "1.0": 1.0, "0.0": 0.0}


@dataclass
class GhostData:
    species: pd.DataFrame
    sites: pd.DataFrame
    habitat: pd.DataFrame
    reference: pd.DataFrame
    surveys: pd.DataFrame
    detections: pd.DataFrame
    issues: dict = field(default_factory=dict)

    @property
    def cal_sites(self) -> list[str]:
        return sorted(self.reference.site_id.unique())

    @property
    def blind_sites(self) -> list[str]:
        return sorted(set(self.sites.site_id) - set(self.cal_sites))


def _ids(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.upper()


def _num(s: pd.Series, issues: dict, key: str) -> pd.Series:
    """Parse numbers; null tokens -> NaN, '12.5%' -> 0.125. Counts what was repaired."""
    raw = s.astype(str).str.strip()
    null = raw.str.upper().isin(NULL_TOKENS)
    pct = raw.str.endswith("%")
    out = pd.to_numeric(raw.str.rstrip("%"), errors="coerce")
    out[pct] = out[pct] / 100.0
    bad = out.isna() & ~null
    if null.sum():
        issues[f"{key}.null_tokens"] = int(null.sum())
    if pct.sum():
        issues[f"{key}.percent_strings"] = int(pct.sum())
    if bad.sum():
        issues[f"{key}.unparseable"] = int(bad.sum())
    return out


def _count_noncanonical(raw: pd.Series, clean: pd.Series, issues: dict, key: str) -> None:
    n = int((raw.astype(str) != clean).sum())
    if n:
        issues[f"{key}.noncanonical_text"] = n


def _unit_range(df: pd.DataFrame, cols, issues: dict, prefix: str) -> None:
    for c in cols:
        bad = (df[c] < 0) | (df[c] > 1)
        if bad.sum():
            issues[f"{prefix}.{c}.out_of_[0,1]"] = int(bad.sum())
            df.loc[bad, c] = np.nan


def _dedup(df: pd.DataFrame, key: list[str], issues: dict, name: str) -> pd.DataFrame:
    n0 = len(df)
    df = df.drop_duplicates()
    if n0 - len(df):
        issues[f"{name}.exact_duplicates_dropped"] = n0 - len(df)
    conflict = df.duplicated(key, keep=False)
    if conflict.sum():
        issues[f"{name}.conflicting_duplicates_kept_first"] = int(conflict.sum())
        df = df.drop_duplicates(key, keep="first")
    return df.reset_index(drop=True)


def load_ghost(data_dir: str | Path) -> GhostData:
    d = Path(data_dir)
    raw = {n: pd.read_csv(d / f"{n}.csv", dtype=str, keep_default_na=False) for n in FILES}
    issues: dict = {}

    # species
    sp = raw["species"].copy()
    sp["species_id"] = _ids(sp.species_id)
    sp["guild"] = sp.guild.str.strip().str.lower()
    for c in ("audio_suitability", "camera_suitability", "conservation_weight"):
        sp[c] = _num(sp[c], issues, f"species.{c}")
    sp = _dedup(sp, ["species_id"], issues, "species")

    # sites
    st = raw["sites"].copy()
    st["site_id"] = _ids(st.site_id)
    st["region"] = _ids(st.region)
    for c in ("elevation_m", "initial_canopy", "initial_isolation", "audit_cost"):
        st[c] = _num(st[c], issues, f"sites.{c}")
    st = _dedup(st, ["site_id"], issues, "sites")

    # habitat by wave
    hb = raw["habitat_by_wave"].copy()
    for c in ("site_id", "wave"):
        clean = _ids(hb[c])
        _count_noncanonical(hb[c], clean, issues, f"habitat.{c}")
        hb[c] = clean
    for c in UNIT_COLS_HABITAT:
        hb[c] = _num(hb[c], issues, f"habitat.{c}")
    _unit_range(hb, UNIT_COLS_HABITAT, issues, "habitat")
    hb = _dedup(hb, ["site_id", "wave"], issues, "habitat")
    full = pd.MultiIndex.from_product([st.site_id, WAVES], names=["site_id", "wave"]).to_frame(index=False)
    hb = full.merge(hb, on=["site_id", "wave"], how="left")
    missing_rows = int(hb[list(UNIT_COLS_HABITAT)].isna().all(axis=1).sum())
    if missing_rows:
        issues["habitat.missing_site_waves"] = missing_rows
    # impute: neighbouring waves of the same site first, then site baseline, then column median
    hb = hb.sort_values(["site_id", "wave"])
    n_missing = int(hb[list(UNIT_COLS_HABITAT)].isna().sum().sum())
    for c in UNIT_COLS_HABITAT:
        hb[c] = hb.groupby("site_id")[c].transform(lambda s: s.interpolate(limit_direction="both"))
    base = st.set_index("site_id")
    hb["canopy_fraction"] = hb.canopy_fraction.fillna(hb.site_id.map(base.initial_canopy))
    for c in UNIT_COLS_HABITAT:
        hb[c] = hb[c].fillna(hb[c].median())
    if n_missing:
        issues["habitat.values_imputed"] = n_missing
    hb = hb.reset_index(drop=True)

    # reference occupancy (CAL only)
    ref = raw["reference_occupancy"].copy()
    for c in ("site_id", "species_id", "wave"):
        ref[c] = _ids(ref[c])
    ref["occupied"] = _num(ref.occupied, issues, "reference.occupied").astype(int)
    ref = _dedup(ref, ["site_id", "species_id", "wave"], issues, "reference")

    # surveys
    sv = raw["surveys"].copy()
    for c in ("survey_id", "site_id", "wave", "firmware"):
        clean = _ids(sv[c])
        _count_noncanonical(sv[c], clean, issues, f"surveys.{c}")
        sv[c] = clean
    for c in ("modality", "time_of_day"):
        clean = sv[c].astype(str).str.strip().str.lower()
        _count_noncanonical(sv[c], clean, issues, f"surveys.{c}")
        sv[c] = clean
    for c in ("replicate", "scheduled_minutes", "active_minutes", *UNIT_COLS_SURVEY):
        sv[c] = _num(sv[c], issues, f"surveys.{c}")
    _unit_range(sv, UNIT_COLS_SURVEY, issues, "surveys")
    neg = sv.active_minutes < 0
    if neg.sum():
        issues["surveys.active_minutes.negative_set_nan"] = int(neg.sum())
        sv.loc[neg, "active_minutes"] = np.nan
    over = sv.active_minutes > sv.scheduled_minutes
    if over.sum():
        issues["surveys.active_minutes.over_scheduled_clipped"] = int(over.sum())
        sv.loc[over, "active_minutes"] = sv.loc[over, "scheduled_minutes"]
    parsed = sv.survey_id.str.extract(r"^(SITE-\d{3})-(W\d)-V(\d+)$")
    mismatch = (parsed[0] != sv.site_id) | (parsed[1] != sv.wave) | (parsed[2].astype(float) != sv.replicate)
    if mismatch.sum():
        issues["surveys.id_mismatch_with_columns"] = int(mismatch.sum())
    sv = _dedup(sv, ["survey_id"], issues, "surveys")

    # detector outputs
    de = raw["detector_outputs"].copy()
    for c in ("survey_id", "species_id"):
        clean = _ids(de[c])
        _count_noncanonical(de[c], clean, issues, f"detections.{c}")
        de[c] = clean
    rd = de.reported_detection.astype(str).str.strip().str.upper()
    word = rd.isin(["TRUE", "FALSE", "YES", "NO"])
    if word.sum():
        issues["detections.reported_detection.word_booleans"] = int(word.sum())
    de["reported_detection"] = rd.map(BOOL_MAP)
    nulls = rd.isin(NULL_TOKENS)
    if nulls.sum():
        issues["detections.reported_detection.null"] = int(nulls.sum())
    de["model_score"] = _num(de.model_score, issues, "detections.model_score")
    de["event_count"] = _num(de.event_count, issues, "detections.event_count")
    bad_s = (de.model_score < 0) | (de.model_score > 1)
    if bad_s.sum():
        issues["detections.model_score.out_of_[0,1]_set_nan"] = int(bad_s.sum())
        de.loc[bad_s, "model_score"] = np.nan
    bad_e = de.event_count < 0
    if bad_e.sum():
        issues["detections.event_count.negative_set_nan"] = int(bad_e.sum())
        de.loc[bad_e, "event_count"] = np.nan
    de = _dedup(de, ["survey_id", "species_id"], issues, "detections")
    orphan = ~de.survey_id.isin(sv.survey_id)
    if orphan.sum():
        issues["detections.orphan_survey_dropped"] = int(orphan.sum())
        de = de[~orphan]
    # the flag is exactly score > 0.5: fill each from the other where one is missing
    fill_flag = de.reported_detection.isna() & de.model_score.notna()
    de.loc[fill_flag, "reported_detection"] = (de.loc[fill_flag, "model_score"] > 0.5).astype(float)
    if fill_flag.sum():
        issues["detections.flag_filled_from_score"] = int(fill_flag.sum())
    flag_vs_score = de.reported_detection.notna() & de.model_score.notna()
    disagree = flag_vs_score & ((de.model_score > 0.5).astype(float) != de.reported_detection)
    if disagree.sum():
        issues["detections.flag_disagrees_with_score"] = int(disagree.sum())
    inc = (de.reported_detection == 1) & (de.event_count == 0)
    if inc.sum():
        issues["detections.detected_but_zero_events"] = int(inc.sum())

    # dead sessions: no active time -> no evidence at all (not "absent")
    dead = sv.survey_id[sv.active_minutes == 0]
    issues["surveys.dead_sessions_zero_active_minutes"] = int(len(dead))
    sv["dead"] = sv.survey_id.isin(dead)

    return GhostData(species=sp, sites=st, habitat=hb, reference=ref, surveys=sv, detections=de, issues=issues)
