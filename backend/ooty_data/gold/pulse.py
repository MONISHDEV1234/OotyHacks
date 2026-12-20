"""Ecosystem Pulse and cross-modal candidate taxa (backend/backendDocs/04 § 4, specs/pulse.md, specs/candidates.md).

No model here: acoustic indices are standard signal measures shown as *supporting indicators*, and candidate
taxa are co-occurrence statistics, never a species claim."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

import numpy as np

from ooty_data.gold.priority import priority

SR = 32000
N_FFT = 1024
ANTHRO_BAND = (1000.0, 2000.0)  # Kasten et al. 2012
BIO_BAND = (2000.0, 8000.0)
ACI_STEP_S = 5.0  # Pieretti et al. 2011: temporal step j
ANTHRO_CLASSES = {"chainsaw", "engine"}
CAND_JACCARD_MIN = 0.3
CAND_SITE_NIGHTS_MIN = 3


# ------------------------------------------------------------------ acoustic indices
def _power_spectrogram(y: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
    hop = N_FFT // 2
    if len(y) < N_FFT:
        return np.zeros((0, N_FFT // 2 + 1)), np.fft.rfftfreq(N_FFT, 1 / sr)
    idx = np.arange(N_FFT)[None, :] + hop * np.arange(1 + (len(y) - N_FFT) // hop)[:, None]
    mag = np.abs(np.fft.rfft(y[idx] * np.hanning(N_FFT), axis=1))
    return mag, np.fft.rfftfreq(N_FFT, 1 / sr)


def ndsi(y: np.ndarray, sr: int = SR) -> float | None:
    """(B − A)/(B + A): A = 1–2 kHz, B = 2–8 kHz band power. +1 = all biophony band, −1 = all anthrophony band."""
    mag, f = _power_spectrogram(np.asarray(y, np.float64), sr)
    if not mag.size:
        return None
    psd = (mag**2).mean(axis=0)
    a = psd[(f >= ANTHRO_BAND[0]) & (f < ANTHRO_BAND[1])].sum()
    b = psd[(f >= BIO_BAND[0]) & (f < BIO_BAND[1])].sum()
    if a + b <= 1e-12:
        return None
    return round(float((b - a) / (b + a)), 4)


def aci(y: np.ndarray, sr: int = SR) -> float | None:
    """Acoustic Complexity Index (Pieretti et al. 2011) on the magnitude spectrogram, 5 s steps, 0–16 kHz.
    Reported per minute of audio so soundscapes of different length compare."""
    mag, _ = _power_spectrogram(np.asarray(y, np.float64), sr)
    if mag.shape[0] < 2:
        return None
    frames_per_step = max(2, int(ACI_STEP_S * sr / (N_FFT // 2)))
    total = 0.0
    for s in range(0, mag.shape[0], frames_per_step):
        blk = mag[s : s + frames_per_step]
        if blk.shape[0] < 2:
            continue
        den = blk.sum(axis=0)
        num = np.abs(np.diff(blk, axis=0)).sum(axis=0)
        total += float((num[den > 1e-12] / den[den > 1e-12]).sum())
    minutes = len(y) / sr / 60.0
    return round(total / minutes, 2) if minutes > 0 else None


def soundscape_indices(y: np.ndarray, sr: int = SR) -> dict:
    if not np.any(y):
        return {"ndsi": None, "aci": None}
    return {"ndsi": ndsi(y, sr), "aci": aci(y, sr)}


# ------------------------------------------------------------------ pulse
def site_pulse(observations: dict, summaries: dict, sites: list[dict], soundscapes: list[dict], results: list[dict]):
    """One SitePulse per site. richness = distinct headline species of Known observations; rates over all."""
    by_site: dict[str, list[str]] = defaultdict(list)
    for oid, o in observations.items():
        by_site[o["site_id"]].append(oid)
    idx: dict[str, list[dict]] = defaultdict(list)
    for s in soundscapes:
        if s.get("indices"):
            idx[s["site_id"]].append(s["indices"])
    noise_class = {r["obs_id"]: r.get("noise_class") for r in results if r.get("noise_class")}

    out = []
    for st in sites:
        ids = by_site.get(st["id"], [])
        n = len(ids)
        buckets = [summaries[i]["bucket"] for i in ids]
        rich = {summaries[i]["headline_species"]["key"] for i in ids if summaries[i].get("headline_species")}
        nd = [x["ndsi"] for x in idx.get(st["id"], []) if x.get("ndsi") is not None]
        ac = [x["aci"] for x in idx.get(st["id"], []) if x.get("aci") is not None]
        alerts = sorted(
            (
                {"at": observations[i]["recorded_at"], "kind": noise_class[i], "obs_id": i}
                for i in ids
                if noise_class.get(i) in ANTHRO_CLASSES
            ),
            key=lambda a: a["at"],
            reverse=True,
        )
        p = {
            "site_id": st["id"],
            "name": st["name"],
            "richness_known": len(rich),
            "unknown_rate": round(buckets.count("unfamiliar") / n, 4) if n else 0.0,
            "noise_rate": round(buckets.count("noise") / n, 4) if n else 0.0,
            "anthrophony_alerts": alerts,
        }
        if nd:
            p["ndsi"] = round(sum(nd) / len(nd), 4)
        if ac:
            p["aci"] = round(sum(ac) / len(ac), 2)
        out.append(p)
    return out


# ------------------------------------------------------------------ candidate taxa
def _night(ts: str) -> str:
    return (datetime.fromisoformat(ts) - timedelta(hours=12)).date().isoformat()


def cluster_modality(members: list[dict], given: str | None = None) -> str:
    if given in ("audio", "image"):
        return given
    a = sum(1 for o in members if o.get("audio") is not None)
    i = sum(1 for o in members if o.get("image") is not None)
    return "image" if a == 0 or i > a else "audio"


def candidates(clusters: dict, observations: dict, cluster_rows: list[dict]) -> list[dict]:
    """Pairs (audio cluster, image cluster) that co-occur: Jaccard of (site, hour-of-day) sets ≥ 0.3 and
    ≥ 3 shared (site, night) pairs. Family agreement only when both ML placements name the same family."""
    given = {c["cluster_id"]: c.get("modality") for c in cluster_rows}
    info = {}
    for cid, c in clusters.items():
        mem = [observations[i] for i in c["member_ids"] if i in observations]
        if not mem:
            continue
        info[cid] = {
            "mod": cluster_modality(mem, given.get(cid)),
            "sh": {(o["site_id"], datetime.fromisoformat(o["recorded_at"]).hour) for o in mem},
            "sn": {(o["site_id"], _night(o["recorded_at"])) for o in mem},
            "fam": (c.get("taxonomy_placement") or {}).get("family"),
            "pr": c["priority"],
            "p_bio": c["bio_purity"] * (1 - c["artefact_p"]),
        }
    out = []
    for a, ia in sorted(info.items()):
        if ia["mod"] != "audio":
            continue
        for b, ib in sorted(info.items()):
            if ib["mod"] != "image":
                continue
            inter = ia["sh"] & ib["sh"]
            jac = len(inter) / len(ia["sh"] | ib["sh"])
            shared = len(ia["sn"] & ib["sn"])
            if jac < CAND_JACCARD_MIN or shared < CAND_SITE_NIGHTS_MIN:
                continue
            pa, pb = ia["pr"], ib["pr"]
            fam = ia["fam"] if ia["fam"] and ia["fam"] == ib["fam"] else None
            pr = priority(
                p_bio=min(ia["p_bio"], ib["p_bio"]),
                novelty=(pa["novelty"] + pb["novelty"]) / 2,
                recurrence=max(pa["recurrence"], pb["recurrence"]),
                p_eco=1 - (pa["ecological_anomaly"] + pb["ecological_anomaly"]) / 2,
                threat=max(pa["iucn_weight"], pb["iucn_weight"]),
                cross_modal=jac,
                clarity_=(pa["signal_clarity"] + pb["signal_clarity"]) / 2,
            )
            c = {
                "id": f"cand_{a}_{b}",
                "audio_cluster": a,
                "image_cluster": b,
                "shared_site_nights": shared,
                "jaccard": round(jac, 4),
                "priority": pr,
            }
            if fam:
                c["family_agreement"] = fam
            out.append(c)
    return sorted(out, key=lambda c: (-c["priority"]["score"], c["id"]))
