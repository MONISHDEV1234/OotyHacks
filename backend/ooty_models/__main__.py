"""`python -m ooty_models archive|export` (from the repo root).

archive  choose the held-out photos and recordings to show, with public facts about places and species
export   write every model's results on them to data/gold/ml, in the format of backend/backendDocs/03
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ooty_models", description=__doc__)
    ap.add_argument("cmd", choices=["archive", "export"])
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root")
    a = ap.parse_args(argv)
    from ooty_models import archive, export

    root = a.root.resolve()
    cfg = archive.read(root, "dashboard")
    print(json.dumps((archive.build if a.cmd == "archive" else export.build)(cfg, root), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
