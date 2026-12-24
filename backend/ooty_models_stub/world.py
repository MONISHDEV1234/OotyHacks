"""Deterministic fake world shaped like the ML export (backend/backendDocs/03 § 2).

Everything here is MOCK data for development: species facts, sites and numbers are
placeholders, never shown as real results. Same seed → identical output.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np

from ooty_models_stub.fusion import Opinion, Thresholds, fuse

IST = timezone(timedelta(hours=5, minutes=30))
SR = 32_000
CLIP_S = 5.0
IMG_W, IMG_H = 1280, 720

# Mock sites (approximate Nilgiris positions; names marked mock in the UI by the frontend)
SITES = [
    ("site_S01", "Doddabetta shola (mock)", 11.402, 76.735, 2550),
    ("site_S02", "Avalanche (mock)", 11.296, 76.580, 2050),
    ("site_S03", "Upper Bhavani (mock)", 11.232, 76.540, 2000),
    ("site_S04", "Naduvattam (mock)", 11.475, 76.548, 1900),
    ("site_S05", "Mukurthi (mock)", 11.372, 76.492, 2200),
    ("site_S06", "Masinagudi edge (mock)", 11.570, 76.640, 1000),
    ("site_S07", "Kotagiri (mock)", 11.421, 76.861, 1800),
    ("site_S08", "Coonoor ghat (mock)", 11.352, 76.798, 1500),
]

# key, common, scientific, class, family, genus, modality, iucn, elev range, call (f_lo, f_hi, pulses/s, pulse_s), night
SPECIES = [
    (
        "rao_tin",
        "Tinkling bush frog",
        "Raorchestes tinniens",
        "Amphibia",
        "Rhacophoridae",
        "Raorchestes",
        "audio",
        None,
        (1600, 2600),
        (2200, 3200, 3.0, 0.06),
        True,
    ),
    (
        "dut_mel",
        "Common Asian toad",
        "Duttaphrynus melanostictus",
        "Amphibia",
        "Bufonidae",
        "Duttaphrynus",
        "audio",
        "LC",
        (0, 1800),
        (1200, 1800, 12.0, 0.03),
        True,
    ),
    (
        "ind_tem",
        "Bronzed frog",
        "Indosylvirana temporalis",
        "Amphibia",
        "Ranidae",
        "Indosylvirana",
        "audio",
        None,
        (0, 1500),
        (900, 1400, 2.0, 0.12),
        True,
    ),
    (
        "gry_bim",
        "Two-spotted cricket",
        "Gryllus bimaculatus",
        "Insecta",
        "Gryllidae",
        "Gryllus",
        "audio",
        None,
        (0, 2000),
        (4300, 5000, 25.0, 0.02),
        True,
    ),
    (
        "pla_sp",
        "Platypleura cicada",
        "Platypleura sp.",
        "Insecta",
        "Cicadidae",
        "Platypleura",
        "audio",
        None,
        (300, 2000),
        (6000, 9000, 40.0, 0.015),
        False,
    ),
    (
        "sam_uni",
        "Sambar",
        "Rusa unicolor",
        "Mammalia",
        "Cervidae",
        "Rusa",
        "both",
        "VU",
        (0, 2600),
        (600, 1500, 1.0, 0.35),
        True,
    ),
    (
        "sem_joh",
        "Nilgiri langur",
        "Semnopithecus johnii",
        "Mammalia",
        "Cercopithecidae",
        "Semnopithecus",
        "both",
        "VU",
        (300, 2300),
        (400, 1200, 1.5, 0.25),
        False,
    ),
    (
        "mun_mun",
        "Indian muntjac",
        "Muntiacus muntjak",
        "Mammalia",
        "Cervidae",
        "Muntiacus",
        "both",
        "LC",
        (0, 2000),
        (1000, 2200, 1.2, 0.15),
        False,
    ),
    ("bos_gau", "Gaur", "Bos gaurus", "Mammalia", "Bovidae", "Bos", "image", "VU", (0, 2000), None, False),
    ("sus_scr", "Wild boar", "Sus scrofa", "Mammalia", "Suidae", "Sus", "image", "LC", (0, 2400), None, True),
    (
        "nil_hyl",
        "Nilgiri tahr",
        "Nilgiritragus hylocrius",
        "Mammalia",
        "Bovidae",
        "Nilgiritragus",
        "image",
        "EN",
        (1200, 2600),
        None,
        False,
    ),
    ("pan_par", "Leopard", "Panthera pardus", "Mammalia", "Felidae", "Panthera", "image", "VU", (0, 2600), None, True),
    (
        "ele_max",
        "Asian elephant",
        "Elephas maximus",
        "Mammalia",
        "Elephantidae",
        "Elephas",
        "image",
        "EN",
        (0, 1900),
        None,
        False,
    ),
    (
        "rat_ind",
        "Indian giant squirrel",
        "Ratufa indica",
        "Mammalia",
        "Sciuridae",
        "Ratufa",
        "image",
        "LC",
        (0, 2000),
        None,
        False,
    ),
    (
        "sal_hor",
        "Nilgiri forest lizard",
        "Salea horsfieldii",
        "Reptilia",
        "Agamidae",
        "Salea",
        "image",
        None,
        (1200, 2600),
        None,
        False,
    ),
]

# Hidden taxa: unknown to our heads. Used to create unfamiliar observations and clusters.
HIDDEN = [
    ("unk_a", "audio", "Rhacophoridae", "Raorchestes", "rao_tin", (3600, 4800, 6.0, 0.04), True),
    ("unk_b", "audio", "Gryllidae", None, "gry_bim", (7200, 8800, 30.0, 0.02), True),
    ("unk_c", "image", "Viverridae", "Paradoxurus", "pan_par", None, True),
    ("unk_d", "audio", "Ranidae", None, "ind_tem", (700, 1100, 0.8, 0.2), True),
    ("unk_e", "image", "Muridae", None, "rat_ind", None, True),
]


@dataclass
class World:
    seed: int
    species: list[dict]
    sites: list[dict]
    media: list[dict]
    results: list[dict]
    boxes: list[dict]
    regions: list[dict]
    clusters: list[dict]
    map_points: list[dict]
    anchors: list[dict]
    soundscapes: list[dict]
    soundscape_detections: list[dict]
    references: list[dict]
    truth: dict[str, dict]
    metrics: dict
    thresholds: Thresholds
    lam: float
    registry: dict = field(default_factory=dict)


def _sha(*parts) -> int:
    return int(hashlib.sha1("|".join(map(str, parts)).encode(), usedforsecurity=False).hexdigest(), 16)


def obs_id_for(media_ids: list[str]) -> str:
    """backend/backendDocs/03 § 2.2 (collisions resolved by the caller)."""
    return f"obs_{_sha('|'.join(sorted(media_ids))) % 10**6:06d}"


def _months(sp_key: str, night: bool) -> list[int]:
    r = random.Random(_sha("months", sp_key))
    peak = r.randrange(12)
    return [int(40 * math.exp(-(min((m - peak) % 12, (peak - m) % 12) ** 2) / 18) + r.randrange(3)) for m in range(12)]


def species_table() -> list[dict]:
    out = []
    for i, (key, common, sci, cls, fam, gen, mod, iucn, elev, call, night) in enumerate(SPECIES):
        out.append(
            {
                "key": key,
                "common": common,
                "scientific": sci,
                "class": cls,
                "family": fam,
                "genus": gen,
                "modality": mod,
                "iucn": iucn,
                "gbif_key": 9_000_000 + i,
                "elev_range": list(elev),
                "call": list(call) if call else None,
                "night": night,
                "months": _months(key, night),
            }
        )
    return out


def synth_audio(params: dict) -> np.ndarray:
    """Synthetic call clip from stored params (pulses of chirps + rain/wind/background noise)."""
    r = np.random.default_rng(params["rng"])
    n = int(params["duration_s"] * SR)
    t = np.arange(n) / SR
    y = np.zeros(n, dtype=np.float64)
    for c in params["calls"]:
        i0, i1 = int(c["t0"] * SR), min(n, int(c["t1"] * SR))
        if i1 <= i0:
            continue
        tt = t[i0:i1] - c["t0"]
        f = np.linspace(c["f0"], c["f1"], i1 - i0)
        env = np.hanning(i1 - i0)
        y[i0:i1] += c["amp"] * env * np.sin(2 * np.pi * np.cumsum(f) / SR + r.uniform(0, 6.28) + 0 * tt)
    noise = r.standard_normal(n)
    y += params["bg"] * noise
    if params["rain"] > 0:
        rain = np.diff(np.concatenate([[0], noise]))
        y += params["rain"] * 0.6 * rain
    if params["wind"] > 0:
        k = 400
        wind = np.convolve(r.standard_normal(n), np.ones(k) / k, mode="same") * 15
        y += params["wind"] * wind
    if params.get("anthro"):  # harmonic machine noise: chainsaw ~130 Hz buzz, engine ~60 Hz hum (mock)
        f0, top, am = (130.0, 3000.0, 0.35) if params["anthro"] == "chainsaw" else (60.0, 1800.0, 0.1)
        hum = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, int(top // f0) + 1))
        y += 0.25 * hum * (1 + am * np.sin(2 * np.pi * 3.0 * t))
    peak = np.abs(y).max()
    return (y / peak * 0.8).astype(np.float32) if peak > 0 else y.astype(np.float32)


def synth_image(params: dict):
    """Synthetic camera-trap frame: textured background, animal ellipses at box positions, IR and blur."""
    from PIL import Image, ImageDraw, ImageFilter

    r = np.random.default_rng(params["rng"])
    base = r.normal(0.35, 0.08, (IMG_H // 8, IMG_W // 8, 3)).clip(0, 1)
    base[..., 1] += 0.15
    img = Image.fromarray((base.clip(0, 1) * 255).astype(np.uint8)).resize((IMG_W, IMG_H), Image.Resampling.BICUBIC)
    d = ImageDraw.Draw(img)
    for b in params["boxes"]:
        x, y, w, h = b["x"], b["y"], b["w"], b["h"]
        d.ellipse([x, y + h * 0.2, x + w * 0.85, y + h], fill=tuple(int(v) for v in params["colour"]))
        d.ellipse([x + w * 0.65, y, x + w, y + h * 0.45], fill=tuple(int(v * 0.9) for v in params["colour"]))
    if params["ir"]:
        img = img.convert("L").convert("RGB")
    if params["brightness"] != 1.0:
        img = Image.eval(img, lambda v: int(min(255, v * params["brightness"])))
    if params["blur"] > 0:
        img = img.filter(ImageFilter.GaussianBlur(params["blur"]))
    return img


# ------------------------------------------------------------------ generation
def generate(seed: int = 2026, n_obs: int = 600, n_background: int = 19_400) -> World:
    r = random.Random(seed)
    sp = species_table()
    by_key = {s["key"]: s for s in sp}
    sites = [{"id": i, "name": n, "lat": la, "lon": lo, "elevation_m": float(e)} for i, n, la, lo, e in SITES]
    th = Thresholds()
    lam = 0.5
    audio_sp = [s for s in sp if s["modality"] in ("audio", "both")]
    image_sp = [s for s in sp if s["modality"] in ("image", "both")]
    hidden = {h[0]: h for h in HIDDEN}

    start = datetime(2026, 11, 1, tzinfo=IST)
    media, results, boxes, regions, truth = [], [], [], [], {}
    used_ids: set[str] = set()

    for i in range(n_obs):
        kind = r.choices(["known", "unfamiliar", "noise", "hard"], [0.55, 0.15, 0.15, 0.15])[0]
        mods = r.choices([("audio",), ("image",), ("audio", "image")], [0.45, 0.30, 0.25])[0]
        site = r.choice(sites)
        if kind == "unfamiliar":
            h = r.choice(HIDDEN)
            mods = (h[1],) if r.random() < 0.8 else ("audio", "image")
            if h[1] == "image" and mods == ("audio", "image"):
                mods = ("image",)
            true_key = h[0]
        elif kind == "known":
            pool = (
                audio_sp
                if mods == ("audio",)
                else image_sp
                if mods == ("image",)
                else [s for s in sp if s["modality"] == "both"]
            )
            true_key = r.choice(pool)["key"]
        else:
            true_key = None
        night = (
            (by_key[true_key]["night"] if true_key in by_key else hidden[true_key][6]) if true_key else r.random() < 0.6
        )
        day = r.randrange(45)
        hour = r.choice([19, 20, 21, 22, 23, 0, 1, 2, 3, 4, 5]) if night else r.randrange(6, 19)
        ts = start + timedelta(days=day, hours=hour, minutes=r.randrange(60), seconds=r.randrange(60))

        media_ids, ops, gt_top = [], {}, {}
        hard_mode = r.choice(["low_quality", "conflict", "margin"]) if kind == "hard" else None
        noise_class = None
        for m in mods:
            mid = f"{'aud' if m == 'audio' else 'img'}_{_sha(seed, i, m) % 10**8:08d}"
            media_ids.append(mid)
            low_q = hard_mode == "low_quality"
            if m == "audio":
                snr = r.uniform(1, 4) if low_q else r.uniform(6, 26)
                rain = r.uniform(0.5, 1.0) if kind == "noise" and r.random() < 0.6 else r.uniform(0, 0.15)
                wind = r.uniform(0.4, 1.0) if kind == "noise" and rain < 0.3 else r.uniform(0, 0.15)
                anthro = None
                if kind == "noise":  # own hash, so the main random sequence (and every count) is unchanged
                    ar = _sha(seed, mid, "anthro") % 100
                    anthro = "chainsaw" if ar < 6 else "engine" if ar < 14 else None
                    noise_class = anthro or ("rain" if rain >= 0.5 else "wind" if wind >= 0.4 else "other")
                calls = []
                ck = true_key if kind != "noise" else None
                call = (by_key[ck]["call"] if ck in by_key else hidden[ck][5]) if ck else None
                if call:
                    f_lo, f_hi, rate, plen = call
                    tcur = r.uniform(0.2, 0.8)
                    amp = min(1.0, 10 ** (snr / 20) * 0.08)
                    while tcur < CLIP_S - plen - 0.1:
                        f0 = r.uniform(f_lo, f_hi)
                        calls.append(
                            {
                                "t0": round(tcur, 3),
                                "t1": round(tcur + plen, 3),
                                "f0": f0,
                                "f1": f0 + r.uniform(-0.1, 0.15) * (f_hi - f_lo),
                                "amp": amp,
                            }
                        )
                        tcur += 1.0 / rate + r.uniform(0, 0.3 / rate)
                q = max(0.0, min(1.0, snr / 20.0))
                media.append(
                    {
                        "media_id": mid,
                        "modality": "audio",
                        "site_id": site["id"],
                        "recorded_at": ts.isoformat(),
                        "duration_s": CLIP_S,
                        "sample_rate": SR,
                        "snr_db": round(snr, 2),
                        "rain_energy": round(rain, 3),
                        "wind_energy": round(wind, 3),
                        "q_audio": round(q, 4),
                        "synth": {
                            "rng": _sha(seed, mid) % 2**32,
                            "duration_s": CLIP_S,
                            "calls": calls,
                            "bg": 0.02,
                            "rain": rain,
                            "wind": wind,
                            "anthro": anthro,
                        },
                    }
                )
                if calls:
                    first, last = calls[0], calls[-1]
                    fl = min(min(c["f0"], c["f1"]) for c in calls)
                    fh = max(max(c["f0"], c["f1"]) for c in calls)
                    regions.append(
                        {
                            "obs_media": mid,
                            "t0": first["t0"],
                            "t1": last["t1"],
                            "f0": round(fl * 0.95),
                            "f1": round(fh * 1.05),
                            "label": ck if ck in by_key else "unfamiliar call",
                            "score": round(r.uniform(0.6, 0.97), 3),
                        }
                    )
            else:
                blur = r.uniform(3, 6) if low_q else (r.uniform(0, 1.2) if r.random() < 0.8 else r.uniform(1.5, 3))
                ir = night
                bright = r.uniform(0.25, 0.4) if low_q else r.uniform(0.75, 1.15)
                bxs = []
                if kind != "noise":
                    for _ in range(2 if r.random() < 0.08 else 1):
                        w = r.uniform(140, 420)
                        h = w * r.uniform(0.55, 0.8)
                        bxs.append(
                            {
                                "x": round(r.uniform(20, IMG_W - w - 20)),
                                "y": round(r.uniform(200, IMG_H - h - 10)),
                                "w": round(w),
                                "h": round(h),
                                "label": "animal",
                                "score": round(r.uniform(0.55, 0.98), 3),
                            }
                        )
                cov = sum(b["w"] * b["h"] for b in bxs) / (IMG_W * IMG_H)
                blur_score = max(0.0, min(1.0, 1 - blur / 6))
                bright_ok = 1 - abs(min(1.0, bright * 0.5) - 0.5)
                q = blur_score * bright_ok * (0.5 + 0.5 * min(cov / 0.05, 1)) if bxs else blur_score * bright_ok * 0.5
                media.append(
                    {
                        "media_id": mid,
                        "modality": "image",
                        "site_id": site["id"],
                        "recorded_at": ts.isoformat(),
                        "width": IMG_W,
                        "height": IMG_H,
                        "blur": round(blur_score, 4),
                        "brightness": round(min(1.0, bright * 0.5), 4),
                        "ir": ir,
                        "occlusion": round(r.uniform(0, 0.4), 3),
                        "q_image": round(q, 4),
                        "synth": {
                            "rng": _sha(seed, mid) % 2**32,
                            "boxes": bxs,
                            "ir": ir,
                            "brightness": bright,
                            "blur": blur,
                            "colour": [r.randrange(60, 140), r.randrange(40, 100), r.randrange(20, 70)],
                        },
                    }
                )
                for j, b in enumerate(bxs):
                    boxes.append({"media_id": mid, "box_id": j, **b})

            # model opinion for this modality
            pool = audio_sp if m == "audio" else image_sp
            ev: dict[str, float] = {}
            if kind == "known":
                ev[true_key] = r.uniform(18, 60)
                for o in r.sample([s["key"] for s in pool if s["key"] != true_key], 2):
                    ev[o] = r.uniform(0, 4)
                nov, pn, en = r.uniform(0.02, 0.4), r.uniform(0.01, 0.2), r.uniform(0.05, 0.3)
            elif kind == "unfamiliar":
                near = hidden[true_key][4]
                ev[near] = r.uniform(2, 7)
                for o in r.sample([s["key"] for s in pool if s["key"] != near], 2):
                    ev[o] = r.uniform(0.5, 3)
                nov, pn, en = r.uniform(0.66, 0.95), r.uniform(0.02, 0.25), r.uniform(0.5, 0.9)
            elif kind == "noise":
                for o in r.sample([s["key"] for s in pool], 2):
                    ev[o] = r.uniform(0, 2)
                nov, pn, en = r.uniform(0.2, 0.7), r.uniform(0.7, 0.98), r.uniform(0.5, 0.95)
            else:
                a, b = r.sample([s["key"] for s in pool], 2)
                if hard_mode == "conflict" and len(mods) == 2:
                    ev[a if m == "audio" else b] = r.uniform(25, 50)
                elif hard_mode == "margin":
                    ev[a], ev[b] = r.uniform(8, 12), r.uniform(8, 12)
                else:
                    ev[a], ev[b] = r.uniform(2, 10), r.uniform(1, 6)
                nov, pn, en = r.uniform(0.1, 0.5), r.uniform(0.05, 0.4), r.uniform(0.2, 0.7)
            ops[m] = Opinion(True, q, en, ev, nov, pn)
            gt_top[m] = max(ev, key=ev.get) if ev else None

        fo = fuse(ops, lam, th)
        oid = obs_id_for(media_ids)
        n_dup = 2
        while oid in used_ids:
            oid = f"{obs_id_for(media_ids)}_{n_dup}"
            n_dup += 1
        used_ids.add(oid)
        for reg in regions:
            if reg.get("obs_media") in media_ids and "obs_id" not in reg:
                reg["obs_id"] = oid

        def mod_json(m, ops=ops, fo=fo):
            o = ops[m]
            w = fo.weights[m]
            s = sum(o.evidence.values()) + len(o.evidence) or 1
            top = sorted(((k, (v + 1) / s) for k, v in o.evidence.items()), key=lambda kv: -kv[1])[:3]
            return {
                "present": True,
                "quality": round(o.quality, 4),
                "energy_norm": round(o.energy_norm, 4),
                "weight": round(w, 4),
                "evidence": {k: round(v, 4) for k, v in o.evidence.items()},
                "novelty": round(o.novelty, 4),
                "p_noise": round(o.p_noise, 4),
                "top": [{"species_key": k, "p": round(p, 4)} for k, p in top],
            }

        probs = sorted(fo.probs.items(), key=lambda kv: -kv[1])
        tot = sum(p for _, p in probs) or 1
        fused_top = [{"species_key": k, "p": round(p / tot, 4)} for k, p in probs[:3] if k != "_none"]
        if fo.bucket == "known":
            pset = [fused_top[0]["species_key"]]
        elif fo.bucket == "ambiguous":
            pset = [t["species_key"] for t in fused_top[: r.choice([2, 3])]]
        else:
            pset = []
        row = {
            "obs_id": oid,
            "media_ids": media_ids,
            "event_id": f"ev_{site['id'][5:]}_{ts:%Y%m%d%H}{ts.minute // 10}0",
            "audio_opinion": mod_json("audio") if "audio" in ops else None,
            "image_opinion": mod_json("image") if "image" in ops else None,
            "tabular_opinion": None,
            "bucket": fo.bucket,
            "reason": fo.reason,
            "fused_top": fused_top,
            "prediction_set": pset,
            "conflict": round(fo.conflict, 4),
            "uncertainty": round(fo.uncertainty, 4),
            "novelty": round(fo.novelty, 4),
            "p_noise": round(fo.p_noise, 4),
            "closest_known_key": None,
            "closest_known_similarity": None,
            "would_resolve": fo.would_resolve,
            "co_occurrence_hint": fo.co_occurrence_hint,
            "taxonomy_json": None,
            "cluster_id": None,
            "novelty_rank": None,
            "cross_modal_support": None,
            "weights": {m: round(w, 4) for m, w in fo.weights.items()},
            "noise_class": noise_class if fo.bucket == "noise" else None,
        }
        if fo.bucket == "unfamiliar":
            near = hidden[true_key][4] if kind == "unfamiliar" else (fused_top[0]["species_key"] if fused_top else None)
            if near:
                row["closest_known_key"] = near
                # as in fusion.py: the less novel, the more similar, so it always stays under the threshold
                row["closest_known_similarity"] = round((1 - fo.novelty) * r.uniform(0.92, 1.0), 3)
            if kind == "unfamiliar":
                h = hidden[true_key]
                row["taxonomy_json"] = {
                    "family": h[2],
                    "family_p": round(r.uniform(0.6, 0.9), 3),
                    **({"genus": h[3], "genus_p": round(r.uniform(0.3, 0.6), 3)} if h[3] else {}),
                    "source": "animalclap" if h[1] == "audio" else "bioclip2",
                }
        if len(mods) == 2:
            a, b = gt_top.get("audio"), gt_top.get("image")
            row["cross_modal_support"] = 1.0 if a == b else 0.0
        else:
            row["cross_modal_support"] = 0.5
        results.append(row)
        truth[oid] = {"kind": kind, "true_key": true_key, "hidden": true_key in hidden}

    # novelty rank (ML provides it rank-normalised)
    order = sorted(range(len(results)), key=lambda k: results[k]["novelty"])
    for rank, k in enumerate(order):
        results[k]["novelty_rank"] = round(rank / max(1, len(results) - 1), 4)

    # clusters: unfamiliar items by hidden taxon, plus one artefact cluster from rain noise
    clusters = []
    groups: dict[str, list[dict]] = {}
    for row in results:
        t = truth[row["obs_id"]]
        if row["bucket"] == "unfamiliar" and t["hidden"]:
            groups.setdefault(t["true_key"], []).append(row)
    rain_rows = [row for row in results if row["bucket"] == "noise" and row["audio_opinion"]]
    if len(rain_rows) >= 5:
        groups["artefact_rain"] = rain_rows[: max(5, len(rain_rows) // 2)]
    for ci, (g, rows) in enumerate(sorted(groups.items())):
        if len(rows) < 3:
            continue
        cid = f"clu_{ci + 1:03d}"
        art = g.startswith("artefact")
        for row in rows:
            row["cluster_id"] = cid
        h = hidden.get(g)
        clusters.append(
            {
                "cluster_id": cid,
                "obs_ids": [x["obs_id"] for x in rows],
                "size": len(rows),
                "bio_purity": round(r.uniform(0.15, 0.35) if art else r.uniform(0.6, 0.92), 3),
                "artefact_p": round(r.uniform(0.7, 0.95) if art else r.uniform(0.03, 0.25), 3),
                "taxonomy_json": None
                if art or not h
                else {
                    "family": h[2],
                    "family_p": round(r.uniform(0.6, 0.88), 3),
                    **({"genus": h[3], "genus_p": round(r.uniform(0.3, 0.6), 3)} if h[3] else {}),
                    "source": "animalclap" if h[1] == "audio" else "bioclip2",
                },
                "novelty_mean": round(sum(x["novelty"] for x in rows) / len(rows), 4),
                "cross_modal_support": 0.5,
            }
        )

    # 2-D map: anchors per known species, cluster blobs, background cloud
    nr = np.random.default_rng(seed)
    anchors = []
    for k, s in enumerate(sp):
        ang = 2 * math.pi * k / len(sp)
        anchors.append({"species_key": s["key"], "x": round(6 * math.cos(ang), 3), "y": round(6 * math.sin(ang), 3)})
    anc = {a["species_key"]: (a["x"], a["y"]) for a in anchors}
    cpos = {c["cluster_id"]: (float(nr.uniform(-2.5, 2.5)), float(nr.uniform(-2.5, 2.5))) for c in clusters}
    map_points = []
    for row in results:
        if row["cluster_id"] in cpos:
            cx, cy = cpos[row["cluster_id"]]
            sd = 0.35
        elif row["bucket"] == "noise":
            cx, cy, sd = 9.0, -8.0, 0.9
        elif row["fused_top"]:
            cx, cy = anc.get(row["fused_top"][0]["species_key"], (0.0, 0.0))
            sd = 0.45 if row["bucket"] == "known" else 1.2
        else:
            cx, cy, sd = 0.0, 0.0, 2.0
        map_points.append(
            {
                "obs_id": row["obs_id"],
                "x": round(float(cx + nr.normal(0, sd)), 3),
                "y": round(float(cy + nr.normal(0, sd)), 3),
            }
        )
    keys = [a["species_key"] for a in anchors]
    for b in range(n_background):
        cx, cy = anc[keys[b % len(keys)]]
        map_points.append(
            {
                "obs_id": f"bg_{b:05d}",
                "x": round(float(cx + nr.normal(0, 0.8)), 3),
                "y": round(float(cy + nr.normal(0, 0.8)), 3),
            }
        )

    # soundscapes: 60 s mixtures with known, unfamiliar and noise events
    soundscapes, sdets = [], []
    for si in range(6):
        site = sites[si % len(sites)]
        sid = f"sc_{si + 1:06d}"
        ts = start + timedelta(days=3 * si + 2, hours=20 + si % 3)
        calls, t = [], 1.0
        rs = random.Random(_sha(seed, sid))
        while t < 57:
            choice = rs.random()
            if choice < 0.6:
                s = rs.choice(audio_sp)
                f_lo, f_hi, rate, plen = s["call"]
                key, bucket = s["key"], "known"
            elif choice < 0.8:
                h = rs.choice([x for x in HIDDEN if x[1] == "audio"])
                f_lo, f_hi, rate, plen = h[5]
                key, bucket = None, "unfamiliar"
            else:
                key, bucket, f_lo, f_hi, rate, plen = None, "noise", 0, 0, 0, 0
            dur = rs.uniform(2, 5)
            if bucket != "noise":
                tc = t
                while tc < t + dur:
                    f0 = rs.uniform(f_lo, f_hi)
                    calls.append({"t0": round(tc, 3), "t1": round(tc + plen, 3), "f0": f0, "f1": f0, "amp": 0.3})
                    tc += 1.0 / rate
            sdets.append(
                {
                    "soundscape_media_id": sid,
                    "t0": round(t, 2),
                    "t1": round(t + dur, 2),
                    "f0": float(round(f_lo)) if bucket != "noise" else None,
                    "f1": float(round(f_hi)) if bucket != "noise" else None,
                    "species_key": key,
                    "bucket": bucket,
                    "p": round(rs.uniform(0.55, 0.97), 3),
                    "obs_id": None,
                }
            )
            t += dur + rs.uniform(1, 4)
        soundscapes.append(
            {
                "soundscape_media_id": sid,
                "site_id": site["id"],
                "start": ts.isoformat(),
                "duration_s": 60.0,
                "synth": {
                    "rng": _sha(seed, sid) % 2**32,
                    "duration_s": 60.0,
                    "calls": calls,
                    "bg": 0.02,
                    "rain": 0.05,
                    "wind": 0.05,
                },
            }
        )

    # references: 3 nearest known species per observation, pointing at a known example of each
    examples: dict[tuple[str, str], str] = {}
    for row in results:
        if row["bucket"] == "known" and row["fused_top"]:
            for m in ("audio", "image"):
                if row[f"{m}_opinion"]:
                    examples.setdefault((row["fused_top"][0]["species_key"], m), row["obs_id"])
    references = []
    for row in results:
        cands = [t["species_key"] for t in row["fused_top"]]
        if row["closest_known_key"]:
            cands = [row["closest_known_key"]] + [c for c in cands if c != row["closest_known_key"]]
        m = "audio" if row["audio_opinion"] else "image"
        for j, key in enumerate(cands[:3]):
            ex = examples.get((key, m))
            if ex and ex != row["obs_id"]:
                sim = round((row["closest_known_similarity"] or 0.9) * (1 - 0.17 * j), 3)
                references.append(
                    {"obs_id": row["obs_id"], "kind": m, "ref_obs_id": ex, "species_key": key, "similarity": sim}
                )

    metrics = _metrics(results, truth, th, lam, r)
    registry = {
        "contract_version": "1.0",
        "export_id": f"stub-{seed}-{n_obs}",
        "seed": seed,
        "split_hash": "stub",
        "models": {"stub": "ooty_models_stub"},
        "thresholds": th.__dict__,
        "lambda": lam,
    }
    return World(
        seed,
        sp,
        sites,
        media,
        results,
        boxes,
        regions,
        clusters,
        map_points,
        anchors,
        soundscapes,
        sdets,
        references,
        truth,
        metrics,
        th,
        lam,
        registry,
    )


def _metrics(results, truth, th, lam, r) -> dict:
    """Mock evaluation numbers. item_scores and reliability are computed from the mock items."""
    items = [
        {
            "id": x["obs_id"],
            "novelty": x["novelty"],
            "is_unknown": truth[x["obs_id"]]["kind"] == "unfamiliar",
            "is_noise": truth[x["obs_id"]]["kind"] == "noise",
            "p_noise": x["p_noise"],
            "true_bucket": {"known": "known", "unfamiliar": "unfamiliar", "noise": "noise", "hard": "ambiguous"}[
                truth[x["obs_id"]]["kind"]
            ],
        }
        for x in results
    ]
    bins = []
    known = [x for x in results if x["fused_top"] and truth[x["obs_id"]]["kind"] == "known"]
    for b in range(10):
        lo, hi = b / 10, (b + 1) / 10
        sel = [x for x in known if lo <= x["fused_top"][0]["p"] < hi or (b == 9 and x["fused_top"][0]["p"] == 1)]
        if sel:
            acc = sum(x["fused_top"][0]["species_key"] == truth[x["obs_id"]]["true_key"] for x in sel) / len(sel)
            conf = sum(x["fused_top"][0]["p"] for x in sel) / len(sel)
            bins.append({"bin": b, "conf": round(conf, 4), "acc": round(acc, 4), "n": len(sel)})
    ece = sum(abs(b["conf"] - b["acc"]) * b["n"] for b in bins) / max(1, sum(b["n"] for b in bins))
    return {
        "known": {"macro_f1": 0.81, "top1": 0.86, "cmap": 0.74},
        "open_set": {
            "auroc_near": 0.78,
            "auroc_far": 0.93,
            "fpr95": 0.41,
            "oscr": 0.72,
            "open_f1": 0.76,
            "false_known_rate": 0.09,
        },
        "discovery": {"gcd_acc_all": 0.64, "gcd_acc_old": 0.71, "gcd_acc_new": 0.52, "ami": 0.58},
        "calibration": {"ece": round(min(1.0, ece), 4), "reliability": bins},
        "robustness": [
            {"snr_db": s, "open_f1": round(0.76 - 0.03 * k, 3), "known_f1": round(0.81 - 0.05 * k, 3)}
            for k, s in enumerate([20, 10, 5, 0])
        ],
        "ablations": [
            {"name": "fusion", "variant": v, "metric": "open_f1", "value": val}
            for v, val in [("audio only", 0.69), ("image only", 0.64), ("late average", 0.72), ("TMC+QMF", 0.76)]
        ],
        "thresholds": th.__dict__,
        "lambda": lam,
        "item_scores": items,
    }
