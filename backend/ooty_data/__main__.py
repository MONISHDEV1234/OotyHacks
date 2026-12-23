"""`python -m ooty_data <cmd>`: backend pipeline commands (silver/gold/organiser).

The extractor commands (doctor, metadata, names, splits, the source downloaders, checks, health,
ml-silver, organiser-ingest) from docs/dataExtraction/08 live in ooty_data.cli; any command not listed
below goes there.
Exit codes: 0 ok · 1 failed · 2 usage · 3 rejected input.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PIPELINE_CMDS = {"silver", "organiser", "gold"}


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    first = next((x for i, x in enumerate(args) if not x.startswith("-") and (i == 0 or args[i - 1] != "--data")), None)
    if first is not None and first not in PIPELINE_CMDS:
        from ooty_data.cli import main as extract_main

        return extract_main(args)
    ap = argparse.ArgumentParser(prog="python -m ooty_data")
    ap.add_argument("--data", type=Path, default=Path("data"), help="data root (default: data)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sv = sub.add_parser("silver", help="bronze manifests → silver tables")
    sv.add_argument("--only", default="validate,names,dedup,quality,context,events")
    sv.add_argument("--online", action="store_true", help="allow GBIF name-match calls (≤ 3 req/s)")
    sv.add_argument("--no-verify-hash", action="store_true")
    sv.add_argument("--reference", type=Path, default=None, help="organiser species reference (parquet)")
    sv.add_argument("--workers", type=int, default=4)
    o = sub.add_parser("organiser", help="organiser data intake: copy → inventory → profile → map → split")
    o.add_argument("--stage", required=True, choices=["copy", "inventory", "profile", "map", "split", "verify"])
    o.add_argument("--path", type=Path, help="organiser folder (copy stage)")
    o.add_argument("--map", type=Path, default=Path("backend/config/organiser_map.yaml"))
    o.add_argument("--split", choices=["zero_shot", "adapt"], default="zero_shot")
    o.add_argument("--frac", type=float, default=0.25)
    o.add_argument("--group", default="location_id")
    o.add_argument("--sealed", type=Path, default=None, help="text file: one species name per line, never adapted on")
    g = sub.add_parser("gold", help="build data/gold/app and data/media from the ML export + silver")
    g.add_argument("--split-hash", default=None, help="expected split hash (default: data/splits/split_hash.txt)")
    g.add_argument("--no-render", action="store_true", help="compute media URLs only (fast check)")
    g.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(args)

    if a.cmd == "silver":
        from ooty_data.silver.run import STEPS, run_silver

        only = tuple(x for x in a.only.split(",") if x)
        bad = set(only) - set(STEPS)
        if bad:
            print(f"unknown step(s): {sorted(bad)}; choose from {STEPS}", file=sys.stderr)
            return 2
        print(
            json.dumps(
                run_silver(
                    a.data,
                    only,
                    online=a.online,
                    verify_hash=not a.no_verify_hash,
                    workers=a.workers,
                    reference=a.reference,
                ),
                indent=2,
            )
        )
        return 0
    if a.cmd == "organiser":
        from ooty_data.gold.organiser import Intake

        it = Intake(a.data)
        if a.stage == "copy":
            if not a.path:
                print("--path is required for the copy stage", file=sys.stderr)
                return 2
            out = it.copy(a.path)
        elif a.stage == "inventory":
            out = it.inventory()
        elif a.stage == "profile":
            out = it.profile()
        elif a.stage == "map":
            out = it.map(a.map)
        elif a.stage == "verify":
            out = {"raw_files_unchanged": it.verify_unchanged()}
        else:
            sealed = a.sealed.read_text().splitlines() if a.sealed else []
            out = it.split(a.split, a.frac, a.group, sealed)
        print(json.dumps(out, indent=2, default=str))
        return 0
    if a.cmd == "gold":
        from ooty_data.gold.build import build_gold
        from ooty_data.gold.validate import ExportRejected

        split = a.split_hash
        hf = a.data / "splits" / "split_hash.txt"
        if split is None and hf.exists():
            split = hf.read_text().strip()
        try:
            print(json.dumps(build_gold(a.data, split_hash=split, workers=a.workers, render=not a.no_render), indent=2))
        except ExportRejected as e:
            print(f"ML export rejected: {e}", file=sys.stderr)
            return 3
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
