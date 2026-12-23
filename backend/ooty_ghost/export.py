"""Files a person can open: corrected tables, a log of every change, and one result table per brief objective.

A corrected table is the original with only the faulty cells edited. Unknown stays blank; nothing is filled with a
guess. Loading the corrected tables again gives exactly the same data and finds nothing left to fix (tested).
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

from ooty_ghost.clean import BLANK, KEYS, RANGES, YES_NO, Tables

LOG_COLUMNS = ["file", "line", "row_id", "column", "original", "corrected", "reason"]
REASONS = {
    "duplicate_row_removed": "The same record appears twice once spelling is ignored; the first copy is kept.",
    "row_set_aside": "The row contradicts another row or points to an unknown ID; kept in a quarantine file.",
    "spelling_or_spaces": "Same value written differently (case or spaces); the usual spelling is used.",
    "missing_marker": "NA or NULL means missing; written as blank.",
    "percent_to_fraction": "Written as a percentage in a 0–1 column; divided by 100.",
    "impossible_value": "Outside the possible range (for example a negative time); set to unknown.",
    "longer_than_scheduled": "The sensor cannot run longer than its schedule; set to unknown.",
    "yes_no_word": "true/false written as 1/0 like the other rows.",
    "recovered_from_events": "Report was blank, but the same row's event count shows the answer.",
    "recovered_from_score": "Report was blank, but the same row's score shows the answer.",
}


def write_csv(path: Path, df: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)


def _usual_spelling(col: pd.Series) -> pd.Series:
    key, plain = col.str.strip().str.upper(), col.str.strip()
    usual = plain.groupby(key).agg(lambda s: s.value_counts().index[0])
    return key.map(usual)


def _log(name: str, rows: pd.DataFrame, column: str, new, reason) -> pd.DataFrame:
    row_id = rows[KEYS[name]].agg(" / ".join, axis=1) if len(rows) else pd.Series(dtype=str)
    old = rows[column] if column else ""
    return pd.DataFrame(
        {"file": f"{name}.csv", "line": rows.index + 2, "row_id": row_id, "column": column}
        | {"original": old, "corrected": new, "reason": reason}
    )


def corrected(folder: Path, t: Tables, name: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(corrected table, change log) for one file. Line numbers are those of the original file."""
    raw = pd.read_csv(folder / f"{name}.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    raw.columns = [c.strip().lower() for c in raw.columns]
    norm = raw.apply(lambda s: s.str.strip().str.upper())
    numeric = [c for c in raw.columns if c in RANGES[name]]
    text = [c for c in raw.columns if c not in numeric and c != "reported_detection"]
    out = raw.copy()
    for c in text:
        out[c] = _usual_spelling(raw[c])
    log = []
    copies = norm.duplicated()
    log.append(_log(name, out[copies], "", "", "duplicate_row_removed"))
    clean = getattr(t, name).set_index(KEYS[name])
    key = pd.MultiIndex.from_frame(norm[KEYS[name]]) if len(KEYS[name]) > 1 else pd.Index(norm[KEYS[name][0]])
    aside = ~copies & ~key.isin(clean.index)
    log.append(_log(name, out[aside], "", "", "row_set_aside"))
    keep = ~copies & ~aside
    raw, out, norm = raw[keep], out[keep], norm[keep]
    final = clean.reindex(key[keep.to_numpy()])

    def edit(c: str, where: np.ndarray, new, reason) -> None:
        if where.any():
            shown = raw[where].copy()
            shown[KEYS[name]] = out.loc[where, KEYS[name]]
            shown[c] = raw.loc[where, c]
            log.append(_log(name, shown, c, new, reason))
            out.loc[where, c] = new

    for c in text:
        edit(c, (out[c] != raw[c]).to_numpy(), out.loc[out[c] != raw[c], c], "spelling_or_spaces")
    for c in numeric:
        value, blank = final[c].to_numpy(float), norm[c].isin(BLANK).to_numpy()
        lost = np.isnan(value) & ~blank
        lo, hi = RANGES[name][c]
        plain = pd.to_numeric(norm[c], errors="coerce").to_numpy(float)
        too_long = lost & (plain >= lo) & (plain <= hi)
        edit(c, blank & (raw[c] != "").to_numpy(), "", "missing_marker")
        edit(c, lost & ~too_long, "", "impossible_value")
        edit(c, too_long, "", "longer_than_scheduled")
        pct = raw[c].str.contains("%").to_numpy() & ~np.isnan(value)
        edit(c, pct, [f"{v:.4f}" for v in value[pct]], "percent_to_fraction")
    if name == "detector_outputs":
        c = "reported_detection"
        said, got = norm[c].map(YES_NO).to_numpy(float), final.detected.to_numpy(float)
        word = np.array([f"{v:.0f}" if v == v else "" for v in np.where(np.isnan(said), got, said)])
        blank, found = np.isnan(said), ~np.isnan(got)
        edit(c, blank & ~found & (raw[c] != "").to_numpy(), "", "missing_marker")
        edit(c, w := ~blank & (raw[c] != word).to_numpy(), word[w], "yes_no_word")
        events = final.event_count.notna().to_numpy()
        edit(c, w := blank & found & events, word[w], "recovered_from_events")
        edit(c, w := blank & found & ~events, word[w], "recovered_from_score")
    return out, pd.concat([x for x in log if len(x)] or [pd.DataFrame(columns=LOG_COLUMNS)])[LOG_COLUMNS]


def corrected_tables(folder: Path, t: Tables, out: Path) -> dict[str, int]:
    """Write cleaned/*.csv, change_log.csv and error_summary.csv; returns changes per reason."""
    logs = []
    for name in KEYS:
        if (folder / f"{name}.csv").exists():
            table, log = corrected(folder, t, name)
            write_csv(out / "cleaned" / f"{name}.csv", table)
            logs.append(log)
    log = pd.concat(logs, ignore_index=True)
    write_csv(out / "change_log.csv", log)
    summary = log.assign(column=log.column.replace("", "(whole row)"))
    summary = summary.groupby(["file", "reason", "column"]).size().rename("changes").reset_index()
    summary["why"] = summary.reason.map(REASONS)
    write_csv(out / "error_summary.csv", summary)
    return {k: int(v) for k, v in log.reason.value_counts().items()}


def results(out: Path, presence: list[dict], losses: list[dict], trend: list[dict], plan: dict) -> None:
    def table(name: str, rows: list[dict]) -> None:
        df = pd.DataFrame(rows)
        num = df.select_dtypes("float").columns
        df[num] = df[num].round(4) + 0.0  # no "-0.0"
        write_csv(out / f"{name}.csv", df)

    group = {"reference": "CAL", "model": "BLIND"}
    table("1_presence_probability", [{"site_group": group[r["source"]], **r} for r in presence])
    table("2_species_losses", [{"site_group": group[r["source"]], **r} for r in losses])
    periods = ("seen_by_period", "corrected_by_period")
    table("3_region_trends", [{k: v for k, v in r.items() if k not in periods} for r in trend])
    table("4_priority_regions", [{"priority": i + 1, **r} for i, r in enumerate(plan["regions_by_priority"])])
    visits = []
    for i, s in enumerate(plan["sites"]):
        first = " ".join(x["species_id"] for x in s["check_first"])
        visits.append({"order": i + 1, **{k: v for k, v in s.items() if k != "check_first"}, "check_first": first})
    table("5_field_visits", visits)
