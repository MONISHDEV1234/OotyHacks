"""`python -m ooty_ghost run|evaluate|ablate` (from the repo root). Works offline.

run       clean the tables, fit the model, write predictions, trends and the site plan
evaluate  scores on held-out labelled sites → metrics.json
ablate    what each model feature is worth → ablation.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")  # one thread per worker process; set before numpy loads


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ooty_ghost", description=__doc__)
    ap.add_argument("cmd", choices=["run", "evaluate", "ablate"])
    ap.add_argument("--config", type=Path, default=Path("backend/config/ghost.yaml"))
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root")
    ap.add_argument("--input", help="folder with the challenge CSV files (default: from the config)")
    ap.add_argument("--output", help="output folder (default: from the config)")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args(argv)

    import yaml

    from ooty_ghost import run

    cfg = yaml.safe_load(a.config.read_text())
    cfg.update({k: v for k, v in (("input", a.input), ("output", a.output)) if v})
    try:
        res = {"run": run.run, "evaluate": run.score, "ablate": run.ablation}[a.cmd](cfg, a.root.resolve(), a.workers)
    except (ValueError, FileNotFoundError) as e:
        print(f"rejected input: {e}", file=sys.stderr)
        return 3
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
