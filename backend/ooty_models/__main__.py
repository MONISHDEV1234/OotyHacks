"""`python -m ooty_models archive|export|pairs` (from the repo root).

archive  choose the held-out photos and recordings to show, with public facts about places and species
export   write every model's results on them to data/gold/ml, in the format of backend/backendDocs/03
pairs    test a recording and a photo together against each alone, on simulated pairs (run before export)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ooty_models", description=__doc__)
    ap.add_argument("cmd", choices=["archive", "export", "pairs"])
    ap.add_argument("--split", choices=["val", "test"], default="test", help="pairs only")
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root")
    a = ap.parse_args(argv)
    from ooty_models import archive, export, pairs

    root = a.root.resolve()
    cfg = archive.read(root, "dashboard")
    if a.cmd == "pairs":
        out = pairs.build(cfg, root, a.split)
    else:
        out = (archive.build if a.cmd == "archive" else export.build)(cfg, root)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
