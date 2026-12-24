"""`python -m ooty_place download|fit|evaluate` (from the repo root).

download: GBIF wild records of every known class. fit: choose the rules on validation files.
evaluate: the chosen rules on held-out files; run it once, after every choice is final.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ooty_place", description=__doc__)
    ap.add_argument("cmd", choices=["download", "fit", "evaluate"])
    ap.add_argument("--config", type=Path, default=Path("backend/config/place.yaml"))
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root")
    a = ap.parse_args(argv)
    import yaml

    cfg, root = yaml.safe_load(a.config.read_text()), a.root.resolve()
    with contextlib.redirect_stdout(sys.stderr):  # keep stdout pure JSON
        if a.cmd == "download":
            from ooty_place.records import download

            res = download(cfg, root)
        else:
            from ooty_place import fit

            res = fit.fit(cfg, root) if a.cmd == "fit" else fit.evaluate(cfg, root)
    print(json.dumps(res, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
