"""Reference implementation of the fusion and bucket rules.

Used by the stub so fake data obeys the real rules, and to export the 20 parity cases the
browser's fusion.ts is tested against. The ML owner (C) owns the rules: if they change,
Change this file and frontend/web/src/lib/fusion.ts together.
"""

from __future__ import annotations

from dataclasses import dataclass, field

ORDER = ("audio", "image", "tabular")
LOW_QUALITY = 0.15


@dataclass
class Opinion:
    present: bool
    quality: float = 0.0
    energy_norm: float = 1.0
    evidence: dict[str, float] = field(default_factory=dict)
    novelty: float = 0.0
    p_noise: float = 0.0
    u_individual: float | None = None  # filled by fuse()
    top_key: str | None = None


@dataclass
class Thresholds:
    tau_noise: float = 0.6
    tau_novel: float = 0.62
    tau_conflict: float = 0.35
    tau_uncertainty: float = 0.5
    tau_margin: float = 0.1


@dataclass
class FusionOut:
    bucket: str
    reason: str
    weights: dict[str, float]
    probs: dict[str, float]  # Dirichlet expected probability (uncalibrated)
    conflict: float
    uncertainty: float
    novelty: float
    p_noise: float
    would_resolve: list[str] | None = None
    co_occurrence_hint: bool | None = None


def clip01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def weight(o: Opinion, lam: float) -> float:
    return 0.0 if not o.present else clip01(o.quality * (1.0 - lam * o.energy_norm))


def opinion(evidence: dict[str, float], w: float, classes: list[str]) -> tuple[dict[str, float], float]:
    k = len(classes)
    e = {c: w * max(0.0, evidence.get(c, 0.0)) for c in classes}
    s = sum(v + 1.0 for v in e.values())
    return {c: e[c] / s for c in classes}, k / s


def combine(b1, u1, b2, u2, classes):
    c = sum(b1[i] * b2[j] for i in classes for j in classes if i != j)
    denom = 1.0 - c
    if denom < 1e-6:
        return None, None, c
    b = {k: (b1[k] * b2[k] + b1[k] * u2 + b2[k] * u1) / denom for k in classes}
    return b, (u1 * u2) / denom, c


def fuse(ops: dict[str, Opinion], lam: float, th: Thresholds) -> FusionOut:
    classes = sorted({k for o in ops.values() if o.present for k in o.evidence}) or ["_none"]
    k = len(classes)
    weights = {m: weight(o, lam) for m, o in ops.items()}
    present = [m for m in ORDER if m in ops and ops[m].present]

    b, u, conflict, guard = None, 1.0, 0.0, False
    for m in ORDER:
        if m not in ops:
            continue
        bm, um = opinion(ops[m].evidence, weights[m], classes)
        ops[m].u_individual = um
        ops[m].top_key = max(bm, key=bm.get) if any(bm.values()) else None
        if b is None:
            b, u = bm, um
            continue
        nb, nu, c = combine(b, u, bm, um, classes)
        conflict = max(conflict, c)
        if nb is None:
            guard = True
            break
        b, u = nb, nu
    b = b or {c: 0.0 for c in classes}
    probs = {c: b[c] + u / k for c in classes}

    wsum = sum(weights[m] for m in present)
    novelty = sum(weights[m] * ops[m].novelty for m in present) / wsum if wsum > 0 else 0.0
    p_noise = min((ops[m].p_noise for m in present), default=0.0)

    def out(bucket, reason, **kw):
        return FusionOut(
            bucket, reason, weights, probs, clip01(conflict), clip01(u), clip01(novelty), clip01(p_noise), **kw
        )

    if not present or all(ops[m].quality < LOW_QUALITY for m in present):
        wr = ["second_modality"] if len(present) < 2 else []
        if "image" in present:
            wr.append("clearer_photo")
        if "audio" in present or not present:
            wr.append("longer_recording")
        return out("ambiguous", "low_quality", would_resolve=wr)
    if guard:
        return out("ambiguous", "conflict")
    if p_noise >= th.tau_noise:
        return out("noise", "noise")
    if novelty >= th.tau_novel:
        return out("unfamiliar", "novel")
    if conflict >= th.tau_conflict:
        tops = {ops[m].top_key for m in present}
        hint = all((ops[m].u_individual or 1) < th.tau_uncertainty for m in present) and len(tops) > 1
        return out("ambiguous", "conflict", co_occurrence_hint=hint)
    if u >= th.tau_uncertainty:
        return out("ambiguous", "high_uncertainty", would_resolve=_resolve(present))
    ranked = sorted(probs.values(), reverse=True) + [0.0]
    if ranked[0] - ranked[1] < th.tau_margin:
        return out("ambiguous", "low_margin", would_resolve=_resolve(present))
    return out("known", "confident")


def _resolve(present: list[str]) -> list[str]:
    wr = []
    if len(present) < 2:
        wr.append("second_modality")
    wr.append("longer_recording" if "audio" in present else "clearer_photo")
    return wr


def voters(ops: dict[str, Opinion], empty: set[str]) -> dict[str, Opinion]:
    """A file without an animal has no vote on which animal it is, unless every file is empty."""
    return {m: o for m, o in ops.items() if m not in empty} or ops


def join_rows(rows: list[dict], lam: float, th: Thresholds) -> dict:
    """The results rows of one recording and one photo of the same moment → one row, by the rules above.

    The probabilities are the fused ones. On simulated validation pairs they were lower than the share of right
    names (0.88 against 0.99), so they err on the careful side.

    A file without an animal has no vote on which animal it is: on the same pairs that keeps 5 to 8 of 100 right names
    which an empty photo or a silent recording used to take away."""
    ops, out = {}, {**rows[0], "media_ids": [m for r in rows for m in r["media_ids"]]}
    for k in ("place_flag", "place_km"):  # about one file's own name; the joined name gets its own check
        out.pop(k, None)
    for r in rows:
        for m in ORDER:
            if o := r.get(f"{m}_opinion"):
                ops[m] = Opinion(True, o["quality"], o["energy_norm"], dict(o["evidence"]), o["novelty"], o["p_noise"])
                out[f"{m}_opinion"] = o
    empty = {m for r in rows for m in ORDER if r.get(f"{m}_opinion") and r.get("bucket") == "noise"}
    f = fuse(voters(ops, empty), lam, th)
    f.weights = {m: f.weights.get(m, 0.0) for m in ops}
    hints = [r["taxonomy_json"] for r in rows if r.get("taxonomy_json")]
    hint = max(hints, key=lambda h: h.get("name_p") or h.get("family_p") or 0.0, default=None)
    best = [k for k, _ in sorted(f.probs.items(), key=lambda kv: -kv[1]) if k != "_none"][:3]
    if f.bucket == "ambiguous" and f.reason == "conflict":  # the candidates are what each side says
        best = list(dict.fromkeys([o.top_key for o in ops.values() if o.top_key] + best))[:3]
    strange = f.bucket == "unfamiliar" and bool(best)
    return out | {
        **{f"{m}_opinion": {**out[f"{m}_opinion"], "weight": round(f.weights[m], 4)} for m in ops},
        "bucket": f.bucket,
        "reason": f.reason,
        "taxonomy_json": hint if f.bucket in ("unfamiliar", "ambiguous") else None,
        "fused_top": [] if f.bucket == "noise" else [{"species_key": k, "p": round(f.probs[k], 4)} for k in best],
        "prediction_set": best[: {"known": 1, "ambiguous": 2}.get(f.bucket, 0)],
        "conflict": round(f.conflict, 4),
        "uncertainty": round(f.uncertainty, 4),
        "novelty": round(f.novelty, 4),
        "p_noise": round(f.p_noise, 4),
        "closest_known_key": best[0] if strange else None,
        "closest_known_similarity": round(1 - f.novelty, 4) if strange else None,
        "would_resolve": f.would_resolve,
        "co_occurrence_hint": f.co_occurrence_hint,
        "weights": {m: round(w, 4) for m, w in f.weights.items()},
        "novelty_rank": None,
        "noise_class": next((r["noise_class"] for r in rows if r.get("noise_class")), None)
        if f.bucket == "noise"
        else None,
        "regions": [g for r in rows for g in r.get("regions", [])],
        "boxes": [b for r in rows for b in r.get("boxes", [])],
    }
