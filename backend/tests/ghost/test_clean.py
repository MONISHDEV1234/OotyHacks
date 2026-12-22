import pandas as pd
import pytest

from ooty_ghost import clean
from tests.ghost.world import write_world


def edit(folder, name, fn):
    p = folder / f"{name}.csv"
    df = pd.read_csv(p, dtype=str, keep_default_na=False)
    fn(df).to_csv(p, index=False)


def put(row, **vals):
    def fn(df):
        for c, v in vals.items():
            df.loc[row, c] = v
        return df

    return fn


def first(t, name, row=0):
    raw = getattr(t, name)
    return raw.iloc[row]


def test_messy_ids_and_duplicates(tmp_path):
    w = write_world(tmp_path / "in")
    before = len(pd.read_csv(w / "detector_outputs.csv"))

    def messy(df):
        copy = df.iloc[[0]].copy()
        copy["species_id"] = "  sp01 "
        return pd.concat([df, copy, df.iloc[[3]]])

    edit(w, "detector_outputs", messy)
    t = clean.load(w)
    assert len(t.detector_outputs) == before
    assert t.report["detector_outputs"]["exact_duplicates_removed"] == 2


def test_percent_scores_are_read_not_lost(tmp_path):
    w = write_world(tmp_path / "in")
    edit(w, "detector_outputs", put(0, model_score="54.60%"))
    t = clean.load(w)
    assert first(t, "detector_outputs").model_score == pytest.approx(0.546)
    assert t.report["detector_outputs"]["values"]["model_score"]["percent_converted"] == 1


def test_impossible_values_become_unknown(tmp_path):
    w = write_world(tmp_path / "in")
    edit(w, "surveys", put(0, noise_index="1.27", active_minutes="-5"))
    edit(w, "surveys", put(1, active_minutes="999"))
    t = clean.load(w)
    assert pd.isna(first(t, "surveys").noise_index) and pd.isna(first(t, "surveys").active_minutes)
    assert pd.isna(first(t, "surveys", 1).active_minutes)
    assert t.report["surveys"]["active_longer_than_scheduled"] == 1


def test_silent_sensor_is_unknown_not_absent(tmp_path):
    w = write_world(tmp_path / "in")
    sid = pd.read_csv(w / "surveys.csv").survey_id[0]
    edit(w, "surveys", put(0, active_minutes="0"))
    t = clean.load(w)
    assert t.detector_outputs[t.detector_outputs.survey_id == sid].detected.isna().all()


def test_blank_report_is_recovered_from_events_then_score(tmp_path):
    w = write_world(tmp_path / "in")
    edit(w, "detector_outputs", put(0, reported_detection="", event_count="3", model_score=""))
    edit(w, "detector_outputs", put(1, reported_detection="NA", event_count="", model_score="0.20"))
    edit(w, "detector_outputs", put(2, reported_detection="", event_count="", model_score=""))
    got = clean.load(w).detector_outputs.detected
    assert (got[0], got[1]) == (1, 0) and pd.isna(got[2])
    assert clean.load(w, recover=False).detector_outputs.detected[:3].isna().all()


def test_conflicting_and_orphan_rows_are_quarantined(tmp_path):
    w = write_world(tmp_path / "in")

    def clash(df):
        a, b = df.iloc[[0]].copy(), df.iloc[[5]].copy()
        a["event_count"], b["survey_id"] = "9", "SITE-999-W0-V01"
        return pd.concat([df, a, b])

    edit(w, "detector_outputs", clash)
    t = clean.load(w)
    q = t.quarantine["detector_outputs"]
    assert sorted(q.reason) == ["conflicting_rows_for_one_key"] * 2 + ["unknown_survey_id"]


def test_missing_column_is_a_clear_error(tmp_path):
    w = write_world(tmp_path / "in")
    edit(w, "sites", lambda df: df.drop(columns="audit_cost"))
    with pytest.raises(ValueError, match="audit_cost"):
        clean.load(w)
