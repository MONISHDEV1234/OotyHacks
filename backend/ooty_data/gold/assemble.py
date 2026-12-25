"""Turn ML-shaped results + silver context into contract objects.

One code path for both the fixtures store and the gold builder, so they can't drift.
Input is a `Bundle` of plain dicts;
output is a dict of JSON-ready dicts validated against api.schemas.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ooty_data.gold.explain import stored_text
from ooty_data.gold.priority import (
    ALERT_MIN_P_BIO,
    clarity,
    ecology,
    iucn_weight,
    priority,
    rank_normalise,
)
from ooty_data.gold.pulse import candidates, site_pulse

BLURRED_M = (
    1000.0  # a position less exact than this says nothing about elevation (iNaturalist hides threatened animals)
)
BANDS = ((0.8, "high"), (0.5, "medium"))  # team to confirm at H0 (not fixed in any doc yet)


def band_for(p):
    if p is None:
        return None
    for lo, name in BANDS:
        if p >= lo:
            return name
    return "low"


@dataclass
class Bundle:
    species: list[dict]  # key, common, scientific, gbif_key, iucn, family, genus, elev_range, months
    sites: list[dict]  # id, name, lat, lon, elevation_m
    media: list[dict]  # silver media + quality (+ urls filled by media rendering)
    results: list[dict]  # one row per observation
    boxes: list[dict] = field(default_factory=list)
    regions: list[dict] = field(default_factory=list)
    clusters: list[dict] = field(default_factory=list)
    map_points: list[dict] = field(default_factory=list)
    anchors: list[dict] = field(default_factory=list)
    soundscapes: list[dict] = field(default_factory=list)
    soundscape_detections: list[dict] = field(default_factory=list)
    references: list[dict] = field(default_factory=list)
    metrics: dict | None = None
    data_health: dict | None = None
    explanations: dict[str, dict] = field(default_factory=dict)
    nearby_records: dict[tuple[str, str], int] = field(default_factory=dict)  # (species_key, site_id) → count
    iso_urls: dict[str, str] = field(default_factory=dict)  # obs_id → isolated audio url
    heatmap_urls: dict[str, str] = field(default_factory=dict)


def _night(ts: str) -> str:
    """Night key: times before noon count to the previous evening."""
    return (datetime.fromisoformat(ts) - timedelta(hours=12)).date().isoformat()


NOISE_SAID = {
    "rain": "rain",
    "wind": "wind",
    "chainsaw": "a chainsaw",
    "engine": "an engine (a vehicle, train or aircraft)",
}


def assemble(b: Bundle) -> dict:
    sp = {s["key"]: s for s in b.species}
    site = {s["id"]: s for s in b.sites}
    media = {m["media_id"]: m for m in b.media}
    boxes = defaultdict(list)
    for x in b.boxes:
        boxes[x["media_id"]].append(x)
    regions = defaultdict(list)
    for x in b.regions:
        if x.get("obs_id"):
            regions[x["obs_id"]].append(x)
    refs = defaultdict(list)
    for x in b.references:
        refs[x["obs_id"]].append(x)

    def species_obj(key):
        s = sp.get(key)
        if not s:
            return None
        o = {"key": s["key"], "common": s["common"], "scientific": s["scientific"]}
        if s.get("gbif_key") is not None:
            o["gbif_key"] = int(s["gbif_key"])
        if s.get("iucn"):
            o["iucn"] = s["iucn"]
        return o

    def scores(top):
        return [{"species": species_obj(t["species_key"]), "p": t["p"]} for t in top if t["species_key"] in sp]

    # ---- recurrence per cluster (size × distinct sites × distinct nights, rank-normalised)
    row_by_id = {r["obs_id"]: r for r in b.results}
    clu_rows = {c["cluster_id"]: [row_by_id[o] for o in c["obs_ids"] if o in row_by_id] for c in b.clusters}

    def where(r):
        m = media[r["media_ids"][0]]
        return m["site_id"], m["recorded_at"]

    raw_rec = {}
    for cid, rows in clu_rows.items():
        sites_ = {where(r)[0] for r in rows}
        nights = {_night(where(r)[1]) for r in rows}
        raw_rec[cid] = len(rows) * len(sites_) * len(nights)
    rec_norm = dict(zip(raw_rec, rank_normalise(list(raw_rec.values())), strict=True))

    observations: dict[str, dict] = {}
    summaries: dict[str, dict] = {}
    for r in b.results:
        site_id, ts = where(r)
        st = site[site_id]
        mods = {m: media[mid] for mid in r["media_ids"] for m in [media[mid]["modality"]]}
        am, im = mods.get("audio"), mods.get("image")
        first = media[r["media_ids"][0]]
        blur = first.get("coord_uncertainty_m") or 0.0
        blurred = blur > BLURRED_M
        # an exact position has its own elevation; a blurred one only has its site's
        own = not blurred and first.get("elevation_m") is not None and first.get("lat") is not None
        place = first if own else st
        obs: dict = {
            "id": r["obs_id"],
            "site_id": site_id,
            "lat": place["lat"],
            "lon": place["lon"],
            "elevation_m": round(float(place["elevation_m"]), 1),
            "recorded_at": ts,
        }
        if blurred:
            obs["location_blur_m"] = round(float(blur), 0)

        def opinion_base(op):
            out = {k: op[k] for k in ("present", "quality", "energy_norm", "weight", "evidence", "novelty", "p_noise")}
            out["top"] = scores(op["top"])
            if op.get("prediction_set") is not None:
                out["prediction_set"] = op["prediction_set"]
            return out

        if r.get("audio_opinion") and am:
            a = opinion_base(r["audio_opinion"])
            a.update(
                {
                    "clip_url": am["clip_url"],
                    "spectrogram_url": am["spectrogram_url"],
                    "spec_meta": am["spec_meta"],
                    "duration_s": am["duration_s"],
                    "sample_rate": am["sample_rate"],
                    "snr_db": am["snr_db"],
                    "rain_energy": am["rain_energy"],
                    "wind_energy": am["wind_energy"],
                    "regions": [
                        {k: g[k] for k in ("t0", "t1", "f0", "f1", "label", "score")} for g in regions[r["obs_id"]]
                    ],
                }
            )
            if r["obs_id"] in b.iso_urls:
                a["isolated_url"] = b.iso_urls[r["obs_id"]]
            obs["audio"] = a
        if r.get("image_opinion") and im:
            i = opinion_base(r["image_opinion"])
            i.update(
                {
                    "url": im["url"],
                    "thumb_url": im["thumb_url"],
                    "width": im["width"],
                    "height": im["height"],
                    "boxes": [
                        {k: x[k] for k in ("x", "y", "w", "h", "label", "score")}
                        for x in boxes[im["media_id"]]
                        if x["label"] == "animal"
                    ],
                    "quality_detail": {
                        "blur": im["blur"],
                        "brightness": im["brightness"],
                        "ir": bool(im["ir"]),
                        "occlusion": im.get("occlusion", 0.0),
                    },
                }
            )
            if r["obs_id"] in b.heatmap_urls:
                i["heatmap_url"] = b.heatmap_urls[r["obs_id"]]
            obs["image"] = i
        if r.get("tabular_opinion"):
            obs["tabular"] = opinion_base(r["tabular_opinion"])

        fusion = {
            "bucket": r["bucket"],
            "reason": r["reason"],
            "top": scores(r["fused_top"]),
            "weights": {k: v for k, v in r["weights"].items() if k in ("audio", "image", "tabular")},
            "conflict": r["conflict"],
            "uncertainty": r["uncertainty"],
            "novelty": r["novelty"],
        }
        if r.get("prediction_set") is not None:
            fusion["prediction_set"] = list(r["prediction_set"])
        if r.get("closest_known_key") in sp:
            fusion["closest_known"] = {
                "species": species_obj(r["closest_known_key"]),
                "similarity": r["closest_known_similarity"],
            }
        if r.get("would_resolve"):
            fusion["would_resolve"] = list(r["would_resolve"])
        if r.get("co_occurrence_hint") is not None:
            fusion["co_occurrence_hint"] = bool(r["co_occurrence_hint"])
        obs["fusion"] = fusion

        # ecology: for the headline species, or the closest known for unfamiliar items (flags only)
        eco_key = (
            r["fused_top"][0]["species_key"]
            if r["bucket"] != "unfamiliar" and r["fused_top"]
            else r.get("closest_known_key")
        )
        s_eco = sp.get(eco_key)
        counted = site_id != "site_upload"  # an upload has no known place or date: nothing to compare
        month = datetime.fromisoformat(ts).month
        eco = ecology(
            obs["elevation_m"],
            month,
            tuple(s_eco["elev_range"]) if s_eco and s_eco.get("elev_range") and not blurred and counted else None,
            s_eco.get("months") if s_eco and counted else None,
            (b.nearby_records.get((eco_key, site_id), 0) if counted else None) if s_eco else 0,
        )
        if r["bucket"] == "noise":
            eco["flags"] = []
        elif r.get("place_flag"):  # the model withdrew a name: no wild record of it near the given location
            eco["flags"] = sorted({*eco["flags"], r["place_flag"]})
        obs["ecology"] = eco
        if r.get("taxonomy_json"):
            obs["taxonomy_placement"] = r["taxonomy_json"]
        if r.get("cluster_id"):
            obs["cluster_id"] = r["cluster_id"]

        threat = iucn_weight(s_eco.get("iucn") if s_eco and r["bucket"] == "known" else None)
        pr = priority(
            p_bio=1.0 - r.get("p_noise", 0.0),
            novelty=r.get("novelty_rank") or r["novelty"],
            recurrence=rec_norm.get(r.get("cluster_id"), 0.0),
            p_eco=eco["plausibility"],
            threat=threat,
            cross_modal=r.get("cross_modal_support", 0.5) if r.get("cross_modal_support") is not None else 0.5,
            clarity_=clarity(am["snr_db"] if am else None, im["q_image"] if im else None),
        )
        obs["priority"] = pr
        obs["explanation"] = template_explanation(obs, sp, wrong_place=bool(r.get("place_flag")))
        if stored := stored_text(b.explanations.get(r["obs_id"]), obs, st["name"]):
            obs["explanation"] = {**obs["explanation"], **stored, "source": "adaption"}
        if r.get("place_km") is not None and r["fused_top"]:
            n = sp.get(r["fused_top"][0]["species_key"], {}).get("common") or r["fused_top"][0]["species_key"]
            obs["explanation"]["en"] += f" Name withdrawn: the nearest wild record of {n} is {r['place_km']} km away."
        if r["bucket"] == "noise" and (kind := NOISE_SAID.get(r.get("noise_class"))):
            obs["explanation"]["en"] += f" It is possibly {kind}."  # "possibly": this is right most times, not always
        obs["references"] = []
        for x in refs[r["obs_id"]][:3]:
            ex = row_by_id.get(x.get("ref_obs_id"))
            if not ex or x["species_key"] not in sp:
                continue
            em = {media[mid]["modality"]: media[mid] for mid in ex["media_ids"]}
            src = em.get(x["kind"])
            if not src:
                continue
            ref = {
                "kind": x["kind"],
                "species": species_obj(x["species_key"]),
                "similarity": x["similarity"],
                "url": src["clip_url"] if x["kind"] == "audio" else src["url"],
            }
            if x["kind"] == "image":
                ref["thumb_url"] = src["thumb_url"]
            obs["references"].append(ref)
        observations[r["obs_id"]] = obs
        summaries[r["obs_id"]] = summary(obs)

    clusters = _clusters(b, clu_rows, rec_norm, observations, summaries, sp)
    inbox = _inbox(observations, summaries, clusters, sp)
    return {
        "observations": observations,
        "summaries": summaries,
        "clusters": clusters,
        "inbox": inbox,
        "map": _map(b, observations, sp),
        "soundscapes": _soundscapes(b, sp),
        "trends": trends(observations, summaries, sp),
        "sites": _sites(b.sites, observations),
        "species": [species_obj(k) for k in sp],
        "metrics": b.metrics,
        "data_health": b.data_health,
        "licences": {
            r["obs_id"]: [
                {
                    "media_id": mid,
                    "modality": media[mid]["modality"],
                    "licence": media[mid].get("licence") or "mock (generated)",
                    "attribution": media[mid].get("attribution") or "ooty_models_stub",
                }
                for mid in r["media_ids"]
            ]
            for r in b.results
            if r["obs_id"] in observations
        },
        "pulse": site_pulse(observations, summaries, b.sites, b.soundscapes, b.results),
        "candidates": candidates(clusters, observations, b.clusters),
    }


def summary(obs: dict) -> dict:
    f = obs["fusion"]
    bucket = f["bucket"]
    top = f["top"][0] if f["top"] else None
    s = {
        "id": obs["id"],
        "site_id": obs["site_id"],
        "recorded_at": obs["recorded_at"],
        "elevation_m": obs["elevation_m"],
        "bucket": bucket,
        "conflict": f["conflict"],
        "modalities": {m: {"present": m in obs, "weight": f["weights"].get(m, 0.0)} for m in ("audio", "image")},
    }
    if obs.get("location_blur_m"):
        s["location_blur_m"] = obs["location_blur_m"]
    if "tabular" in obs:
        s["modalities"]["tabular"] = {"present": True, "weight": f["weights"].get("tabular", 0.0)}
    if top and bucket == "known":  # never a forced name for unfamiliar / ambiguous
        s["headline_species"] = top["species"]
    if top and bucket in ("known", "ambiguous"):
        s["p"] = top["p"]
        s["band"] = band_for(top["p"])
    if "image" in obs:
        s["thumb_url"] = obs["image"]["thumb_url"]
    if "audio" in obs:
        s["mini_spec_url"] = obs["audio"]["spectrogram_url"].replace("/spec/", "/spec_mini/")
    if obs.get("priority"):
        s["priority"] = obs["priority"]["score"]
    return s


def template_explanation(obs: dict, sp: dict, wrong_place: bool = False) -> dict:
    """Grounded text built only from fields of this observation (source: template)."""
    f = obs["fusion"]
    ev = []
    parts = []
    w = ", ".join(f"{m} weight {v:.2f}" for m, v in f["weights"].items())
    if f["bucket"] == "known" and f["top"]:
        t = f["top"][0]
        parts.append(f"Known species: {t['species']['common']} ({t['p']:.0%}, {band_for(t['p'])} confidence). {w}.")
    elif f["bucket"] == "unfamiliar":
        parts.append("Unfamiliar biological signal: it does not match any species our models were trained on.")
        tp = obs.get("taxonomy_placement")
        if f.get("closest_known") and not (tp and tp.get("name")):  # a name from the wide list says more
            ck = f["closest_known"]
            parts.append(f"Closest known: {ck['species']['common']}, similarity {ck['similarity']:.2f}: not a match.")
        if tp and tp.get("name"):
            also = f" ({tp['common']})" if tp.get("common") else ""
            parts.append(f"Looks like the {tp['rank']} {tp['name']}{also}, p {tp['name_p']:.2f}: a hint, not a match.")
        elif tp:
            parts.append(f"Likely family: {tp['family']} (p {tp['family_p']:.2f}).")
    elif f["bucket"] == "noise":
        a = obs.get("audio")
        pn = max((obs[m]["p_noise"] for m in ("audio", "image") if m in obs), default=0)
        parts.append(f"Noise or false trigger: noise probability {pn:.2f}.")
        if a and (a["rain_energy"] > 0.4 or a["wind_energy"] > 0.4):
            parts.append(f"Rain energy {a['rain_energy']:.2f}, wind energy {a['wind_energy']:.2f}.")
    else:
        reason = {
            "conflict": "the name does not fit the place"
            if wrong_place or (f["conflict"] == 0 and "range_anomaly" in obs["ecology"]["flags"])
            else f"the modalities disagree (conflict {f['conflict']:.2f})",
            "high_uncertainty": f"uncertainty is high ({f['uncertainty']:.2f})",
            "low_margin": "the top two candidates are too close",
            "low_quality": "the recording or photo quality is too low",
        }.get(f["reason"], f["reason"])
        parts.append(f"Ambiguous: {reason}.")
        cands = [
            t["species"]["common"]
            for t in f["top"][:3]
            if f.get("prediction_set") and t["species"]["key"] in f["prediction_set"]
        ]
        if cands:
            parts.append("Candidates: " + " or ".join(cands) + ".")
        if f.get("would_resolve"):
            parts.append("Would resolve with: " + ", ".join(x.replace("_", " ") for x in f["would_resolve"]) + ".")
        if f.get("co_occurrence_hint"):
            parts.append("Both modalities are confident about different species: possibly two animals at once.")
    if "audio" in obs and obs["audio"]["regions"]:
        g = obs["audio"]["regions"][0]
        ev.append(
            {
                "kind": "audio_region",
                "ref": "audio:0",
                "label": f"{g['t0']:.1f}–{g['t1']:.1f} s, {g['f0'] / 1000:.1f}–{g['f1'] / 1000:.1f} kHz",
            }
        )
    if "image" in obs and obs["image"]["boxes"]:
        ev.append(
            {"kind": "image_box", "ref": "image:0", "label": f"box score {obs['image']['boxes'][0]['score']:.2f}"}
        )
    if obs["ecology"]["flags"]:
        ev.append(
            {
                "kind": "record",
                "ref": "ecology",
                "label": ", ".join(x.replace("_", " ") for x in obs["ecology"]["flags"]),
            }
        )
        parts.append(
            "Ecology flag: "
            + ", ".join(x.replace("_", " ") for x in obs["ecology"]["flags"])
            + ("." if wrong_place else " (flag only).")
        )
    return {"en": " ".join(parts), "evidence": ev, "source": "template"}


def _clusters(b, clu_rows, rec_norm, observations, summaries, sp) -> dict:
    pos = {p["obs_id"]: (p["x"], p["y"]) for p in b.map_points}
    out = {}
    for c in b.clusters:
        rows = clu_rows[c["cluster_id"]]
        if not rows:
            continue
        obs = [observations[r["obs_id"]] for r in rows]
        nights = Counter(_night(o["recorded_at"]) for o in obs)
        hours = [0] * 24
        for o in obs:
            hours[datetime.fromisoformat(o["recorded_at"]).hour] += 1
        xy = [pos[o["id"]] for o in obs if o["id"] in pos] or [(0.0, 0.0)]
        p_bio = sum(1 - max((o[m]["p_noise"] for m in ("audio", "image") if m in o), default=0) for o in obs) / len(obs)
        clar = sum(o["priority"]["signal_clarity"] for o in obs) / len(obs)
        p_eco = sum(o["ecology"]["plausibility"] for o in obs) / len(obs)
        pr = priority(
            p_bio=p_bio * (1 - c["artefact_p"]),
            novelty=c["novelty_mean"],
            recurrence=rec_norm[c["cluster_id"]],
            p_eco=p_eco,
            threat=iucn_weight(None),
            cross_modal=c.get("cross_modal_support", 0.5),
            clarity_=clar,
        )
        ex = sorted(obs, key=lambda o: -o["fusion"]["novelty"])[:12]
        cl = {
            "id": c["cluster_id"],
            "size": len(obs),
            "sites": sorted({o["site_id"] for o in obs}),
            "nights": len(nights),
            "recurrence": [nights[k] for k in sorted(nights)],
            "bio_purity": c["bio_purity"],
            "artefact_p": c["artefact_p"],
            "centroid": [round(sum(x for x, _ in xy) / len(xy), 3), round(sum(y for _, y in xy) / len(xy), 3)],
            "exemplars": [summaries[o["id"]] for o in ex],
            "hour_histogram": hours,
            "priority": pr,
            "status": "new",
            "member_ids": [o["id"] for o in obs],
        }
        if c.get("taxonomy_json"):
            cl["taxonomy_placement"] = c["taxonomy_json"]
        out[c["cluster_id"]] = cl
    return out


def _inbox(observations, summaries, clusters, sp) -> list[dict]:
    items = []
    for c in clusters.values():
        tp = c.get("taxonomy_placement")
        title = (
            f"Recurring unfamiliar signal, likely {tp['family']}"
            if tp
            else "Recurring signal, likely artefact"
            if c["artefact_p"] > 0.5
            else "Recurring unfamiliar signal"
        )
        why = f"{c['size']} detections on {c['nights']} nights at {len(c['sites'])} sites"
        thumb = next((e.get("thumb_url") or e.get("mini_spec_url") for e in c["exemplars"]), None)
        items.append(
            {
                "id": c["id"],
                "kind": "cluster",
                "ref_id": c["id"],
                "priority": c["priority"],
                "status": "new",
                "title": title,
                "why": why,
                **({"thumb_url": thumb} if thumb else {}),
            }
        )
    cand = [
        o
        for o in observations.values()
        if o["fusion"]["bucket"] in ("unfamiliar", "ambiguous") or o["ecology"]["flags"]
    ]
    cand = [
        o
        for o in cand
        if 1 - max((o[m]["p_noise"] for m in ("audio", "image") if m in o), default=0) >= ALERT_MIN_P_BIO
    ]
    for o in sorted(cand, key=lambda o: -o["priority"]["score"])[:50]:
        f = o["fusion"]
        if f["bucket"] == "unfamiliar":
            title = "Unfamiliar biological signal"
        elif f["bucket"] == "ambiguous":
            title = f"Ambiguous observation ({f['reason'].replace('_', ' ')})"
        else:
            title = (
                f"{f['top'][0]['species']['common']}: {', '.join(x.replace('_', ' ') for x in o['ecology']['flags'])}"
            )
        why = template_explanation(o, sp)["en"].split(". ")[0][:140]  # one fixed style in the list
        s = summaries[o["id"]]
        thumb = s.get("thumb_url") or s.get("mini_spec_url")
        items.append(
            {
                "id": o["id"],
                "kind": "observation",
                "ref_id": o["id"],
                "priority": o["priority"],
                "status": "new",
                "title": title,
                "why": why,
                **({"thumb_url": thumb} if thumb else {}),
            }
        )
    items.sort(key=lambda x: -x["priority"]["score"])
    for k, it in enumerate(items, 1):
        it["rank"] = k
    return items


def _map(b, observations, sp) -> dict:
    out = {"id": [], "x": [], "y": [], "bucket": [], "cluster": [], "site": [], "hour": [], "anchors": []}
    for p in b.map_points:
        o = observations.get(p["obs_id"])
        out["id"].append(p["obs_id"])
        out["x"].append(p["x"])
        out["y"].append(p["y"])
        if o:
            out["bucket"].append(o["fusion"]["bucket"])
            out["cluster"].append(o.get("cluster_id"))
            out["site"].append(o["site_id"])
            out["hour"].append(datetime.fromisoformat(o["recorded_at"]).hour)
        else:  # background archive points (not individually inspectable)
            out["bucket"].append("known")
            out["cluster"].append(None)
            out["site"].append("")
            out["hour"].append(-1)
    for a in b.anchors:
        s = sp.get(a["species_key"])
        if s:
            out["anchors"].append(
                {
                    "species": {"key": s["key"], "common": s["common"], "scientific": s["scientific"]},
                    "x": a["x"],
                    "y": a["y"],
                }
            )
    return out


def _soundscapes(b, sp) -> dict:
    dets = defaultdict(list)
    for d in b.soundscape_detections:
        x = {"t0": d["t0"], "t1": d["t1"], "bucket": d["bucket"], "p": d["p"]}
        for k in ("f0", "f1", "obs_id"):
            if d.get(k) is not None:
                x[k] = d[k]
        if d.get("species_key") in sp and d["bucket"] == "known":
            s = sp[d["species_key"]]
            x["species"] = {"key": s["key"], "common": s["common"], "scientific": s["scientific"]}
        dets[d["soundscape_media_id"]].append(x)
    out = {}
    for s in b.soundscapes:
        sid = s["soundscape_media_id"]
        out[sid] = {
            "id": sid,
            "site_id": s["site_id"],
            "start": s["start"],
            "duration_s": s["duration_s"],
            "tiles": s["tiles"],
            "spec_meta": s["spec_meta"],
            "clip_url": s["clip_url"],
            "detections": sorted(dets[sid], key=lambda d: d["t0"]),
        }
    return out


def _sites(sites, observations) -> list[dict]:
    n = Counter(o["site_id"] for o in observations.values())
    return [{**s, "count": n.get(s["id"], 0)} for s in sites]


def trends(observations: dict, summaries: dict, sp: dict) -> dict:
    known = [o for o in observations.values() if o["fusion"]["bucket"] == "known" and o["fusion"]["top"]]
    by_band_month = defaultdict(set)
    by_elev = defaultdict(set)
    for o in known:
        if o.get("location_blur_m"):  # hidden position: its elevation is only the site's
            continue
        e = o["elevation_m"]
        lo = int(e // 250 * 250)
        m = datetime.fromisoformat(o["recorded_at"]).month
        key = o["fusion"]["top"][0]["species"]["key"]
        by_band_month[(lo, m)].add(key)
        by_elev[int(e // 100 * 100)].add(key)
    act = Counter((datetime.fromisoformat(o["recorded_at"]).hour, o["fusion"]["bucket"]) for o in observations.values())
    anomalies = sorted(
        (o for o in observations.values() if o["ecology"]["flags"]),
        key=lambda o: -(o.get("priority") or {}).get("score", 0),
    )[:50]
    iucn = Counter()
    seen = set()
    for o in known:
        s = o["fusion"]["top"][0]["species"]
        if s["key"] not in seen:
            seen.add(s["key"])
            iucn[s.get("iucn") or "Not set"] += 1
    return {
        "richness_by_elev_month": [
            {"elev_band": f"{lo}–{lo + 250}", "month": m, "species": len(v)}
            for (lo, m), v in sorted(by_band_month.items())
        ],
        "activity_by_hour": [{"hour": h, "count": c, "bucket": bk} for (h, bk), c in sorted(act.items())],
        "richness_by_elev": [{"elev_m": float(k), "species": len(v)} for k, v in sorted(by_elev.items())],
        "weather_vs_detection": [],
        "anomalies": [summaries[o["id"]] for o in anomalies],
        "iucn": dict(iucn),
    }


def apply_row(obs: dict, row: dict, species: list[dict], remove_location: bool = False) -> dict:
    """Return a copy of `obs` with fusion and per-modality opinions replaced by a re-scored ML row
    (Robustness Lab). Media, ecology record and references stay; text is rebuilt from the new fields."""
    import copy

    sp = {s["key"]: s for s in species}

    def sobj(k):
        s = sp[k]
        o = {"key": s["key"], "common": s["common"], "scientific": s["scientific"]}
        if s.get("gbif_key") is not None:
            o["gbif_key"] = int(s["gbif_key"])
        if s.get("iucn"):
            o["iucn"] = s["iucn"]
        return o

    out = copy.deepcopy(obs)
    for m in ("audio", "image", "tabular"):
        op = row.get(f"{m}_opinion")
        if op and m in out:
            for k in ("present", "quality", "energy_norm", "weight", "novelty", "p_noise"):
                out[m][k] = op[k]
    f = out["fusion"]
    f.update(
        {
            "bucket": row["bucket"],
            "reason": row["reason"],
            "conflict": row["conflict"],
            "uncertainty": row["uncertainty"],
            "novelty": row["novelty"],
            "weights": {k: v for k, v in row["weights"].items() if k in ("audio", "image", "tabular")},
            "top": [
                {"species": sobj(t["species_key"]), "p": t["p"]} for t in row["fused_top"] if t["species_key"] in sp
            ],
        }
    )
    for k in ("would_resolve", "co_occurrence_hint", "closest_known"):
        f.pop(k, None)
    if row.get("would_resolve"):
        f["would_resolve"] = list(row["would_resolve"])
    if row.get("co_occurrence_hint") is not None:
        f["co_occurrence_hint"] = bool(row["co_occurrence_hint"])
    if row.get("closest_known_key") in sp:
        f["closest_known"] = {"species": sobj(row["closest_known_key"]), "similarity": row["closest_known_similarity"]}
    if row["bucket"] == "known" and f["top"]:
        f["prediction_set"] = [f["top"][0]["species"]["key"]]
    elif row["bucket"] == "ambiguous":
        f["prediction_set"] = [t["species"]["key"] for t in f["top"][:2]]
    else:
        f["prediction_set"] = []
    if remove_location:
        out["ecology"] = {**out["ecology"], "flags": [], "nearby_records": 0}
        out["ecology"].pop("month_prior", None)
        out["ecology"].pop("species_elev_range_m", None)
    out["explanation"] = template_explanation(out, sp)
    return out
