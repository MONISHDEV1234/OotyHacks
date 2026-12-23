"""Scientific priority score (docs/research.md § P12) and ecology flags (backend/backendDocs/02 § 4). Pure functions.

S = 100 · P_bio · [0.25·Novelty + 0.20·Recurrence + 0.15·(1 − P_eco) + 0.15·R_threat
                   + 0.15·CrossModal + 0.10·Clarity]
"""

from __future__ import annotations

import math
from collections.abc import Sequence

IUCN_WEIGHT = {"CR": 1.0, "EN": 0.8, "DD": 0.9, "NE": 0.7, "VU": 0.5, "NT": 0.3, "LC": 0.1}
WEIGHTS = {
    "novelty": 0.25,
    "recurrence": 0.20,
    "ecological_anomaly": 0.15,
    "iucn_weight": 0.15,
    "cross_modal_support": 0.15,
    "signal_clarity": 0.10,
}
ALERT_MIN_P_BIO = 0.2


def clip01(x: float) -> float:
    return 0.0 if not x > 0 else 1.0 if x > 1 else float(x)


def rank_normalise(values: Sequence[float]) -> list[float]:
    """Average-rank normalisation to [0, 1]; ties share a rank; a single value maps to 0.5."""
    n = len(values)
    if n == 0:
        return []
    if n == 1:
        return [0.5]
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        r = (i + j) / 2
        for k in range(i, j + 1):
            ranks[order[k]] = r / (n - 1)
        i = j + 1
    return ranks


def iucn_weight(code: str | None) -> float:
    return IUCN_WEIGHT.get(code or "NE", IUCN_WEIGHT["NE"])


def cross_modal_support(present: Sequence[str], agree: bool | None) -> float:
    """1 if another modality agrees, 0.5 if absent, 0 if it conflicts."""
    if len(present) < 2 or agree is None:
        return 0.5
    return 1.0 if agree else 0.0


def clarity(snr_db: float | None, q_image: float | None) -> float:
    vals = []
    if snr_db is not None:
        vals.append(clip01(snr_db / 20.0))
    if q_image is not None:
        vals.append(clip01(q_image))
    return max(vals) if vals else 0.0


def priority(
    p_bio: float, novelty: float, recurrence: float, p_eco: float, threat: float, cross_modal: float, clarity_: float
) -> dict:
    parts = {
        "novelty": clip01(novelty),
        "recurrence": clip01(recurrence),
        "ecological_anomaly": clip01(1.0 - p_eco),
        "iucn_weight": clip01(threat),
        "cross_modal_support": clip01(cross_modal),
        "signal_clarity": clip01(clarity_),
    }
    s = 100.0 * clip01(p_bio) * sum(WEIGHTS[k] * v for k, v in parts.items())
    return {"score": round(min(100.0, s), 2), **{k: round(v, 4) for k, v in parts.items()}}


# ------------------------------------------------------------------ ecology (flags only)
def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def ecology(
    elevation_m: float,
    month: int,
    elev_range: tuple[float, float] | None,
    months_present: Sequence[float] | None,
    nearby_records: int | None,
) -> dict:
    """Plausibility and flags. Never changes a bucket (RULES § 1.5).

    nearby_records: None when nobody counted records for this place; then nothing is said about it.

    months_present: 12 values = GBIF records per month (normalised here to the max month).
    """
    flags: list[str] = []
    p_elev = 1.0
    if elev_range is not None:
        lo, hi = elev_range
        if elevation_m < lo or elevation_m > hi:
            flags.append("range_anomaly")
            gap = (lo - elevation_m) if elevation_m < lo else (elevation_m - hi)
            p_elev = math.exp(-gap / 300.0)
    month_prior = None
    if months_present is not None and max(months_present) > 0:
        month_prior = months_present[month - 1] / max(months_present)
        if month_prior < 0.05:
            flags.append("season_anomaly")
    if nearby_records == 0:
        flags.append("never_recorded_here")
    p_near = 1.0 if nearby_records is None else 1.0 - math.exp(-nearby_records / 5.0) if nearby_records > 0 else 0.3
    p_month = month_prior if month_prior is not None else 1.0
    plaus = clip01(p_elev * (0.5 + 0.5 * p_month) * (0.5 + 0.5 * p_near))
    out = {
        "plausibility": round(plaus, 4),
        "elevation_m": round(float(elevation_m), 1),
        "nearby_records": int(nearby_records or 0),
        "flags": flags,
    }
    if elev_range is not None:
        out["species_elev_range_m"] = [float(elev_range[0]), float(elev_range[1])]
    if month_prior is not None:
        out["month_prior"] = round(month_prior, 4)
    return out
