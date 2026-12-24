"""`python -m ooty_taxon fit|evaluate` (from the repo root): family placement for unfamiliar and ambiguous answers.

fit: choose the cut on validation answers. evaluate: held-out files; run it once, after every choice is final.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ooty_taxon", description=__doc__)
    ap.add_argument("cmd", choices=["fit", "evaluate"])
    ap.add_argument("--config", type=Path, default=Path("backend/config/taxon.yaml"))
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root")
    a = ap.parse_args(argv)
    import yaml

    from ooty_taxon import place

    cfg, root = yaml.safe_load(a.config.read_text()), a.root.resolve()
    with contextlib.redirect_stdout(sys.stderr):
        res = place.fit(cfg, root) if a.cmd == "fit" else place.evaluate(cfg, root)
    print(json.dumps(res, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
