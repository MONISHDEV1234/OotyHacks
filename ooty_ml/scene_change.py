"""Empty-frame check for camera-trap sequences: did anything change where MegaDetector put its box?

Fixed cameras fire on wind, rain and light; MegaDetector then often puts a weak box on a stump or log.
For a frame that sits in a run of same-size frames from one folder (sorted by name = time), the
background is the median of its neighbours (exposure-matched). Score = mean change inside the box /
typical change across the frame. A box over a real animal changes a lot (SmartWilds hand-labelled
frames: >= 1.6); a box over scenery barely changes (mostly < 1.0).
Only used when the scene is a static camera (small typical change) and the box is small and weak,
so single photos and curated folders never reach the rule.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

W, H = 192, 108
NB = 5  # neighbours on each side
IMG_EXT = {".jpg", ".jpeg", ".png"}


def _thumb(p: Path) -> np.ndarray:
    im = Image.open(p)
    im.draft("L", (W * 2, H * 2))
    return np.asarray(im.convert("L").resize((W, H)), dtype=np.float32)


def change_scores(items: list[tuple[Path, list[float] | None, int, int]], min_run: int = 2 * NB + 1) -> list[dict]:
    """items: (path, box_xyxy_px or None, width, height). Returns per item {chg, static_diff, run} (nan if unusable)."""
    out = [{"chg": float("nan"), "static_diff": float("nan"), "run": 0} for _ in items]
    folders: dict[Path, list[Path]] = {}
    thumbs: dict[Path, np.ndarray] = {}
    for k, (path, box, w, h) in enumerate(items):
        if box is None or len(box) != 4 or not w or not h:
            continue
        path = Path(path).resolve()  # a linked file's neighbours are in the folder it really lives in
        if path.parent not in folders:
            folders[path.parent] = sorted(q.resolve() for q in path.parent.iterdir() if q.suffix.lower() in IMG_EXT)
        fl = folders[path.parent]
        if path not in fl or len(fl) < min_run:
            continue
        i = fl.index(path)
        nb = [q for q in fl[max(0, i - NB): i + NB + 1] if q != path]
        try:
            sizes = {Image.open(q).size for q in [path, *nb]}
            if len(sizes) != 1 or len(nb) < 2 * NB:
                continue
            for q in [path, *nb]:
                if q not in thumbs:
                    thumbs[q] = _thumb(q)
        except OSError:
            continue
        f = thumbs[path]
        B = np.stack([thumbs[q] for q in nb])
        B = B * (f.mean() / np.maximum(B.mean((1, 2), keepdims=True), 1.0))
        d = np.abs(f - np.median(B, 0))
        g = float(np.median(d))
        x0, y0, x1, y1 = box
        ys, ye = int(y0 / h * H), max(int(y1 / h * H), int(y0 / h * H) + 1)
        xs, xe = int(x0 / w * W), max(int(x1 / w * W), int(x0 / w * W) + 1)
        out[k] = {"chg": float(d[ys:ye, xs:xe].mean() / (g + 1.0)), "static_diff": g, "run": len(fl)}
    return out
