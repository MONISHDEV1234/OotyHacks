"""`python -m ooty_photo <command>` from the repo root: download[-more|-nilgiri|-nilgiri-more|-world|-bulk|-bulk2],
embed, fit, evaluate, curve, predict, world-check.

Only the downloads use the network (and `fit`, if the list of animal names is missing).
`evaluate` scores the held-out cameras: run it after every choice is final.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path


def work(a: argparse.Namespace):
    import yaml

    cfg, root = yaml.safe_load(a.config.read_text()), a.root.resolve()
    if a.cmd.startswith("download"):
        from ooty_photo import bulk, data, inat, inat_more, world

        get = {
            "download": data.download,
            "download-more": data.download_more,
            "download-nilgiri": inat.download,
            "download-world": world.download,
            "download-bulk": bulk.download,
            "download-bulk2": bulk.download2,
            "download-nilgiri-more": inat_more.download,
        }
        m = get[a.cmd](cfg, root, a.limit)
        res = {
            "photos": len(m),
            "failed": int(m.error.notna().sum()),
            "gigabytes": round(float(m.bytes.sum()) / 1e9, 2),
        }
    elif a.cmd == "embed":
        from ooty_photo.embed import run as embed_all

        m = embed_all(cfg, root)
        res = {"photos": len(m), "with_animal": int((m.p_animal > 0.2).sum())}
    elif a.cmd == "world-check":
        from ooty_photo import world

        res = world.check(cfg, root)
    else:
        from ooty_photo import run

        if a.cmd == "predict":
            res = run.predict(cfg, root, a.photos, a.one_visit)
        else:
            res = {"fit": run.fit, "evaluate": run.evaluate, "curve": run.learning_curve}[a.cmd](cfg, root)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ooty_photo", description=__doc__)
    ap.add_argument(
        "cmd",
        choices=[
            "download",
            "download-more",
            "download-nilgiri",
            "download-world",
            "download-bulk",
            "download-bulk2",
            "download-nilgiri-more",
            "embed",
            "fit",
            "evaluate",
            "curve",
            "predict",
            "world-check",
        ],
    )
    ap.add_argument("photos", nargs="*", type=Path, help="photos to name (predict)")
    ap.add_argument("--config", type=Path, default=Path("backend/config/photo.yaml"))
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root")
    ap.add_argument("--limit", type=int, help="download only the first N photos (try this first)")
    ap.add_argument("--one-visit", action="store_true", help="the photos show one visit: give one answer (predict)")
    a = ap.parse_intermixed_args(argv)  # options may stand before or after the photos

    if a.cmd == "predict" and not a.photos:
        ap.error("predict needs at least one photo")
    with contextlib.redirect_stdout(sys.stderr):  # libraries print notices: keep stdout pure JSON
        res = work(a)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
