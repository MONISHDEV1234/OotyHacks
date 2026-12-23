import pandas as pd
import pytest

from ooty_ghost import clean, export
from tests.ghost.world import write_world

read = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)  # noqa: E731


@pytest.fixture
def dirty(tmp_path):
    w = write_world(tmp_path / "in")
    de, su = read(w / "detector_outputs.csv"), read(w / "surveys.csv")
    de.loc[0, ["species_id", "model_score"]] = [" sp01 ", "54.60%"]
    de.loc[1, ["reported_detection", "event_count", "model_score"]] = ["", "3", "NULL"]
    de.loc[2, ["reported_detection", "event_count", "model_score"]] = ["NA", "", "0.2"]
    de.loc[3, "reported_detection"] = "true" if de.loc[3, "reported_detection"] == "1" else "false"
    de = pd.concat([de, de.iloc[[7]]])
    su.loc[0, ["noise_index", "active_minutes"]] = ["1.27", "999"]
    de.to_csv(w / "detector_outputs.csv", index=False)
    su.to_csv(w / "surveys.csv", index=False)
    return w, tmp_path / "out"


def test_every_fix_is_logged_with_its_reason(dirty):
    w, out = dirty
    got = export.corrected_tables(w, clean.load(w), out)
    one = ["duplicate_row_removed", "spelling_or_spaces", "percent_to_fraction", "impossible_value"]
    one += ["longer_than_scheduled", "yes_no_word", "recovered_from_events", "recovered_from_score", "missing_marker"]
    assert got == dict.fromkeys(one, 1)
    assert set(got) <= set(export.REASONS)


def test_log_explains_every_difference_and_nothing_else_changed(dirty):
    """Apply the log to the original file by hand: the result must be the corrected file, cell for cell."""
    w, out = dirty
    export.corrected_tables(w, clean.load(w), out)
    log = read(out / "change_log.csv")
    for name in clean.KEYS:
        df = read(w / f"{name}.csv")
        mine = log[log.file == f"{name}.csv"]
        for _, r in mine[mine.column != ""].iterrows():
            assert df.loc[int(r.line) - 2, r.column] == r.original
            df.loc[int(r.line) - 2, r.column] = r.corrected
        df = df.drop(index=[int(v) - 2 for v in mine[mine.column == ""].line]).reset_index(drop=True)
        pd.testing.assert_frame_equal(df, read(out / "cleaned" / f"{name}.csv"))


def test_corrected_tables_mean_the_same_and_need_no_more_fixes(dirty):
    w, out = dirty
    a = clean.load(w)
    export.corrected_tables(w, a, out)
    b = clean.load(out / "cleaned")
    for name in clean.KEYS:
        x, y = getattr(a, name), getattr(b, name)
        cols = [c for c in x.columns if c != "reported_detection"]
        pd.testing.assert_frame_equal(x[cols], y[cols])
    assert export.corrected_tables(out / "cleaned", b, out / "again") == {}


def test_percent_only_makes_sense_for_fractions(tmp_path):
    w = write_world(tmp_path / "in")
    su = read(w / "surveys.csv")
    su.loc[0, "active_minutes"] = "50%"
    su.to_csv(w / "surveys.csv", index=False)
    assert pd.isna(clean.load(w).surveys.active_minutes[0])
