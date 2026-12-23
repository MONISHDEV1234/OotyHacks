"""One model answer → one dashboard row.

The dashboard has one set of lines (frontend/frontendDocs/05 § 6): noise above 0.6, novelty above 0.62, uncertainty
above 0.5. Each model has its own cuts, chosen on its own validation data. So every score is moved, in order and
without gaps, such that the model's cut lands on the dashboard's line. The shared rules then give the outcome the
model was tested with, and the page's "what if" sliders work on real numbers. The row's outcome comes from those
rules; `row` stops if it ever differs from the model's own.

These moved scores are positions on a scale, not probabilities. The one probability shown is `right`: the calibrated
chance that the name is right.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ooty_models_stub.fusion import LOW_QUALITY, Opinion, Thresholds, fuse, weight

CANDIDATES = 3


@dataclass
class Cuts:
    name_at: float  # chance that the name is right, needed to give one
    alive_at: float  # chance of an animal, needed to go on
    familiar_at: float  # chance of a known species, needed for "ambiguous" instead of "unfamiliar"


@dataclass
class Answer:
    bucket: str  # the model's own outcome
    right: float
    alive: float
    familiarity: float
    listed: float  # share of "one of our species" against "another animal": the energy term of the weight
    names: list[str]  # best three classes, best first
    shares: list[float]
    family: dict | None = None  # TaxonomyPlacement for an unfamiliar or ambiguous answer (backend/ooty_taxon)


def moved(score: float, cut: float, line: float, past: bool) -> float:
    """`score` on a scale where `cut` sits at `line`. `past` keeps rounding from crossing the line."""
    cut = min(max(cut, 1e-6), 1 - 1e-6)
    v = line * score / cut if score < cut else line + (1 - line) * (score - cut) / (1 - cut)
    v = round(min(max(v, 0.0), 1.0), 4)
    return max(v, line) if past else min(v, round(line - 1e-4, 4))


def chances(a: Answer) -> list[float]:
    """The first is the calibrated chance; the others keep their order and never add up to more than what is left."""
    top, rest = a.shares[0], a.shares[1:]
    scale = a.right / top if a.right < top else (1 - a.right) / max(1 - top, 1e-9)
    return [round(a.right, 4), *(round(min(s * scale, a.right), 4) for s in rest)]


def scores(a: Answer, c: Cuts, th: Thresholds) -> dict[str, float]:
    known = a.bucket == "known"
    noise = moved(1 - a.alive, 1 - c.alive_at, th.tau_noise, a.bucket == "noise")
    strange = a.right < c.name_at and a.familiarity < c.familiar_at
    novelty = min(
        moved(1 - a.familiarity, 1 - c.familiar_at, th.tau_novel, strange or a.familiarity < c.familiar_at),
        moved(1 - a.right, 1 - c.name_at, th.tau_novel, strange or a.right < c.name_at),
    )
    unsure = moved(1 - a.right, 1 - c.name_at, th.tau_uncertainty, a.right < c.name_at)
    # a little room, so that the rounded evidence stays on the same side of the line
    unsure = (
        min(max(unsure, 0.02), th.tau_uncertainty - 0.005)
        if a.right >= c.name_at
        else max(unsure, th.tau_uncertainty + 0.005)
    )
    return {"p_noise": noise, "novelty": novelty, "uncertainty": min(unsure, 0.98), "named": known}


def opinion_of(a: Answer, c: Cuts, quality: float, th: Thresholds, lam: float) -> tuple[Opinion, dict, list[float]]:
    """One model's answer as the dashboard's evidence opinion (the fusion rules in frontendDocs/05)."""
    s, p = scores(a, c, th), chances(a)
    # The low-quality rule is for unusable files. Loudness contrast is near zero for a steady chorus or cicada too, and
    # the models judged these files in their tests, so quality lowers the weight here but does not overrule the model.
    q = round(max(float(quality), LOW_QUALITY), 4)
    o = Opinion(True, q, round(1 - a.listed, 4), {}, s["novelty"], s["p_noise"])
    k, w = len(a.names), max(weight(o, lam), 1e-6)
    total = k * (1 / s["uncertainty"] - 1)
    share = np.array(p) + 1e-6
    if s["named"]:  # a given name leads by more than the margin rule asks for
        share[1:] = np.minimum(share[1:], share[0] * 0.5)
    share = share / share.sum()
    o.evidence = {n: round(float(v * total / w), 4) for n, v in zip(a.names, share, strict=True)}
    return o, s, p


def pair(sound: tuple[Answer, Cuts, float], photo: tuple[Answer, Cuts, float], th: Thresholds, lam: float):
    """A sound and a photo of the same moment and place, fused: agreement adds up, disagreement shows as conflict
    (and as a hint of two animals when both are sure). Returns the fusion result and the two opinions."""
    ops = {"audio": opinion_of(*sound, th, lam)[0], "image": opinion_of(*photo, th, lam)[0]}
    return fuse(ops, lam, th), ops


def row(a: Answer, c: Cuts, modality: str, quality: float, th: Thresholds, lam: float) -> dict:
    """The fields of one results row (backend/backendDocs/03 § 2.1) that come from the model."""
    o, s, p = opinion_of(a, c, quality, th, lam)
    f = fuse({modality: o}, lam, th)
    if f.bucket != a.bucket:
        raise RuntimeError(f"the dashboard rules say {f.bucket} ({f.reason}), the model says {a.bucket}: {a}")
    top = [{"species_key": n, "p": v} for n, v in zip(a.names, p, strict=True)]
    op = {
        "present": True,
        "quality": o.quality,
        "energy_norm": o.energy_norm,
        "weight": round(f.weights[modality], 4),
        "evidence": o.evidence,
        "novelty": o.novelty,
        "p_noise": o.p_noise,
        "top": [] if a.bucket == "noise" else top,
    }
    strange = f.bucket == "unfamiliar"
    return {
        "audio_opinion": op if modality == "audio" else None,
        "image_opinion": op if modality == "image" else None,
        "tabular_opinion": None,
        "bucket": f.bucket,
        "reason": f.reason,
        "fused_top": op["top"],
        "prediction_set": a.names[: {"known": 1, "ambiguous": 2}.get(f.bucket, 0)],
        "conflict": 0.0,
        "uncertainty": round(f.uncertainty, 4),
        "novelty": round(f.novelty, 4),
        "p_noise": round(f.p_noise, 4),
        "closest_known_key": a.names[0] if strange else None,
        "closest_known_similarity": round(1 - f.novelty, 4) if strange else None,
        "would_resolve": f.would_resolve,
        "co_occurrence_hint": None,
        "taxonomy_json": a.family if f.bucket in ("unfamiliar", "ambiguous") else None,
        "cluster_id": None,
        "novelty_rank": None,
        "cross_modal_support": 0.5,  # no second modality
        "weights": {modality: round(f.weights[modality], 4)},
        "noise_class": None,
    }


def answers(d, shares: np.ndarray, classes: list[str], alive: str, placer=None, raw=None) -> list[Answer]:
    """From a model's own decision table. `ours` is the log-odds of "one of our species"."""
    best = np.argsort(-shares, axis=1)[:, :CANDIDATES]
    out = []
    for i, r in enumerate(d.itertuples()):
        out.append(
            Answer(
                bucket=str(r.bucket),
                right=float(r.right),
                alive=float(getattr(r, alive)),
                familiarity=float(r.familiarity),
                listed=float(1 / (1 + np.exp(-r.ours))),
                names=[classes[j] for j in best[i]],
                shares=[float(shares[i, j]) for j in best[i]],
                family=placer(shares[i], classes, None if raw is None else raw[i])
                if placer is not None and r.bucket != "known"
                else None,
            )
        )
    return out
