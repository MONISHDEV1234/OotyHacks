"""The Ghost Population results as one report for the dashboard: read from what `python -m ooty_ghost run` and
`evaluate` wrote, never computed here."""

from __future__ import annotations

import csv
from pathlib import Path

from ooty_data.io import read_json

NEEDED = ("summary.json", "metrics.json", "trends.json", "site_plan.json", "cleaning_report.json")


def report(folder: Path) -> dict | None:
    """None while the results are not there."""
    if not all((folder / n).exists() for n in NEEDED):
        return None
    summary, metrics, trends, plan, cleaning = (read_json(folder / n) for n in NEEDED)
    model, loss = metrics["model"], metrics["model"]["loss_first_to_last"]
    with (folder / "tables" / "cleaned" / "species.csv").open(newline="") as f:
        species = {r["species_id"]: r["guild"] for r in csv.DictReader(f)}
    return {
        "species": species,
        "periods": sorted(model["accuracy_by_period"]),
        "score": {
            "labels": cleaning["reference_occupancy"]["rows_out"],
            "labelled_sites": metrics["labelled_sites"],
            "accuracy": model["presence"]["accuracy"],
            "accuracy_low": model["accuracy_95ci"][0],
            "accuracy_high": model["accuracy_95ci"][1],
            "best_simple_rule": max(r["presence"]["accuracy"] for r in metrics["simple_rules"].values()),
            "real_losses": round(loss["real_losses"]),
            "losses_found": loss["recall"],
            "losses_correct": loss["precision"],
        },
        "site_changes": summary["unlabelled_site_changes"],
        "misleading_trends": summary["misleading_trends"],
        "trends": trends,
        "budget": plan["budget"],
        "spent": plan["spent"],
        "visits": plan["sites"],
        "regions": plan["regions_by_priority"],
        "data_fixes": summary["data_fixes"],
        "made_at": summary["record"]["at"],
    }
