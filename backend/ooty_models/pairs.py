"""SIMULATED sound + photo pairs: does fusing the two models help? (`python -m ooty_models.pairs`, from the repo root)

There is no file where a sound and a photo show the same moment, so pairs are made from held-out files of the
three species both models know (muntjac, sambar, wild boar): a test sound and a final photo of the same species
("same animal"), and of two different species ("two animals" / disagreement). These are not real field pairs.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from ooty_models.archive import read
from ooty_models.export import photos, sounds
from ooty_models.opinion import pair
from ooty_models_stub.fusion import Thresholds


def _named(bucket: str, probs: dict) -> str | None:
    return max(probs, key=probs.get) if bucket == "known" else None


def run(root: Path, per_species: int = 200) -> dict:
    cfg = read(root, "dashboard")
    th, lam, rng = Thresholds(**cfg["thresholds"]), cfg["lambda"], np.random.default_rng(cfg["seed"])
    ps, _ = photos(root)
    ss = sounds(root)[0]
    shared = sorted(set(ps.classes) & set(ss.classes))
    of = {
        k: {sp: [i for i, s in enumerate(side.truth) if s == sp] for sp in shared}
        for k, side in (("audio", ss), ("image", ps))
    }
    out, rows = {"species": shared, "simulated": True}, {"same": [], "different": []}
    for sp in shared:
        for kind in ("same", "different"):
            other = [o for o in shared if o != sp]
            for _ in range(per_species):
                i = rng.choice(of["audio"][sp])
                j = rng.choice(of["image"][sp if kind == "same" else rng.choice(other)])
                a, p = ss.answers[i], ps.answers[j]
                f, _ = pair((a, ss.cuts, 1.0), (p, ps.cuts, 1.0), th, lam)
                rows[kind].append(
                    {
                        "sound": a.names[0] if a.bucket == "known" else None,
                        "photo": p.names[0] if p.bucket == "known" else None,
                        "pair": _named(f.bucket, f.probs),
                        "truth_sound": sp,
                        "truth_photo": ss.truth[i] if kind == "same" else ps.truth[j],
                        "conflict": f.reason == "conflict",
                        "two_animals": bool(f.co_occurrence_hint),
                    }
                )
    same = rows["same"]
    for who in ("sound", "photo", "pair"):
        out[f"same_animal_{who}_named_right"] = round(float(np.mean([r[who] == r["truth_sound"] for r in same])), 4)
        out[f"same_animal_{who}_named_wrong"] = round(
            float(np.mean([r[who] is not None and r[who] != r["truth_sound"] for r in same])), 4
        )
    diff = rows["different"]
    out["different_animals_pairs"] = len(diff)
    out["different_animals_one_name_forced"] = round(float(np.mean([r["pair"] is not None for r in diff])), 4)
    out["different_animals_flagged_conflict"] = round(float(np.mean([r["conflict"] for r in diff])), 4)
    out["different_animals_two_animals_hint"] = round(float(np.mean([r["two_animals"] for r in diff])), 4)
    both_sure = [r for r in diff if r["sound"] and r["photo"] and r["sound"] != r["photo"]]
    out["different_both_models_sure_and_disagree"] = len(both_sure)
    out["of_those_flagged_conflict"] = (
        round(float(np.mean([r["conflict"] for r in both_sure])), 4) if both_sure else None
    )
    return out


if __name__ == "__main__":
    root = Path(".").resolve()
    res = run(root)
    (root / "reports").mkdir(exist_ok=True)
    (root / "reports" / "pairs_simulated.json").write_text(json.dumps(res, indent=1))
    json.dump(res, sys.stdout, indent=1)
