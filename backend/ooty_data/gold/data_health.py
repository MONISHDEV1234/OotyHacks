"""Data Health from what the pipeline actually did (backend/backendDocs/02 § 5, specs/data-health.md).

Every number comes from a file: manifests, silver media/quarantine/name_xwalk, the silver report (dedup, context,
GBIF table facts), the optional ML label-issue export, the optional Adaption report and A's optional
machine-readable checks (data/review/checks.json). RULES § 1.8: nothing typed by hand.

Per source:
  files              manifest rows for audio/image files of that source (table sources: 0, with `rows`)
  missing_pct        share of empty cells among the 5 analysis fields (time, lat, lon, site, label), in %
  duplicates_removed media marked dup_of (exact, pHash, audio fingerprint) + embedding near-duplicates (gold)
  name_flags         flagged name matches from that source
  label_issues       rows in data/gold/ml/label_issues.parquet (ML, cleanlab) for that source's media; 0 if none
  quarantined        quarantine rows of that source
  status             worst of A's check result (if given) and: serious if > 20 % quarantined, warning if any
                     quarantine, open name flag, cross-split duplicate or missing_pct > 25, else good
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path

from ooty_data.io import read_json, read_parquet

ANALYSIS_FIELDS = 5
SOURCE_NAMES = {
    "birdclef": "BirdCLEF 2024 audio (Western Ghats)",
    "esc50": "ESC-50 environmental noise",
    "wcs": "WCS camera traps (LILA)",
    "inat": "iNaturalist photos (via GBIF)",
    "inat_sounds": "iNaturalist recordings (via GBIF)",
    "smartwilds": "SmartWilds (synchronised field data)",
    "organiser": "Organiser dataset",
    "animalclap": "AnimalCLAP audio",
    "insectset": "InsectSet audio",
    "gbif": "GBIF occurrences, Nilgiris box",
    "iucn": "IUCN Red List status (via GBIF)",
    "dem": "Elevation (Copernicus DEM GLO-90)",
}
RANK = {"good": 0, "warning": 1, "serious": 2, "critical": 3}
CHECK_STATUS = {"pass": "good", "warn": "warning", "fail_fallback": "serious", "fail": "critical"}


def _short(licence: str) -> str:
    """http://creativecommons.org/licenses/by-nc/4.0/legalcode → CC BY-NC 4.0"""
    m = re.search(r"creativecommons\.org/(licenses|publicdomain)/([a-z-]+)/([\d.]+)", licence)
    if not m:
        return licence
    return f"CC0 {m[3]}" if m[2] == "zero" else f"CC {m[2].upper()} {m[3]}"


def _licence(rows: list[dict]) -> str:
    c = Counter(_short(r["licence"]) for r in rows if r.get("licence"))
    if not c:
        return "unknown"
    top = c.most_common(2)
    return top[0][0] if len(top) == 1 else f"{top[0][0]} + {len(c) - 1} other"


def _status(quarantined: int, total: int, flags_open: int, cross_split: int, missing_pct: float) -> str:
    if total and quarantined / total > 0.20:
        return "serious"
    if quarantined or flags_open or cross_split or missing_pct > 25:
        return "warning"
    return "good"


def build_data_health(data: Path) -> dict:
    silver, ml, review = data / "silver", data / "gold" / "ml", data / "review"
    report = read_json(silver / "silver_report.json") if (silver / "silver_report.json").exists() else {}
    manifests: list[dict] = []
    for f in sorted((data / "manifests").glob("*.parquet")):
        manifests += read_parquet(f)
    media = read_parquet(silver / "media.parquet") if (silver / "media.parquet").exists() else []
    quarantine = read_parquet(silver / "quarantine.parquet") if (silver / "quarantine.parquet").exists() else []
    xwalk = read_parquet(silver / "name_xwalk.parquet") if (silver / "name_xwalk.parquet").exists() else []
    issues = read_parquet(ml / "label_issues.parquet") if (ml / "label_issues.parquet").exists() else []
    checks = read_json(review / "checks.json") if (review / "checks.json").exists() else {}
    cross = set()
    for name in ("cross_split_duplicates.json", "cross_split_duplicates_embedding.json"):
        if (review / name).exists():
            cross |= {m for pair in read_json(review / name) for m in pair}
    emb_dups = (
        Counter(d["source"] for d in read_json(review / "embedding_duplicates.json"))
        if (review / "embedding_duplicates.json").exists()
        else Counter()
    )

    by_src_manifest = defaultdict(list)
    for m in manifests:
        if str(m.get("content_type", "")).startswith(("audio/", "image/")):
            by_src_manifest[m["source"]].append(m)
    by_src_media = defaultdict(list)
    for m in media:
        by_src_media[m["source"]].append(m)
    src_of_media = {m["media_id"]: m["source"] for m in media}
    q_by = Counter(q["row_key"].split(":", 1)[0] for q in quarantine)
    flags_by = Counter(x["source"] for x in xwalk if x.get("flagged"))
    open_by = Counter(x["source"] for x in xwalk if x.get("flagged") and not x.get("decision"))
    issues_by = Counter(src_of_media.get(i.get("media_id"), "?") for i in issues)

    sources = []
    for src in sorted(set(by_src_manifest) | set(by_src_media)):
        rows = by_src_media[src]
        cells = sum(len(m.get("missing_fields") or []) for m in rows)
        missing_pct = round(100 * cells / (ANALYSIS_FIELDS * len(rows)), 1) if rows else 0.0
        status = _status(
            q_by[src],
            len(by_src_manifest[src]) or len(rows),
            open_by[src],
            sum(1 for m in rows if m["media_id"] in cross),
            missing_pct,
        )
        status = _worst(status, checks.get(src))
        sources.append(
            {
                "id": src,
                "name": SOURCE_NAMES.get(src, src),
                "files": len(by_src_manifest[src]) or len(rows),
                "missing_pct": missing_pct,
                "duplicates_removed": sum(1 for m in rows if m.get("dup_of")) + emb_dups[src],
                "name_flags": flags_by[src],
                "label_issues": issues_by[src],
                "quarantined": q_by[src],
                "licence": _licence(by_src_manifest[src] or rows),
                "status": status,
            }
        )

    ctx = report.get("context") or {}
    g = ctx.get("gbif")
    if g:
        cells = g["missing_species_key"] + g["missing_event_date"] + g["missing_uncertainty"] + g["missing_month"]
        mp = round(100 * cells / (4 * g["rows"]), 1) if g["rows"] else 0.0
        st = "warning" if g["bad_coordinates"] or g["exact_duplicates"] else "good"
        sources.append(
            {
                "id": "gbif",
                "name": SOURCE_NAMES["gbif"],
                "files": 1,
                "rows": g["rows"],
                "missing_pct": mp,
                "duplicates_removed": g["exact_duplicates"],
                "name_flags": 0,
                "label_issues": 0,
                "quarantined": g["bad_coordinates"],
                "licence": "per record (cite the download DOI)",
                "status": _worst(st, checks.get("gbif")),
            }
        )
    reg = ctx.get("registry")
    if reg and reg.get("with_gbif_key"):
        answered = reg.get("with_iucn", 0)
        missing_pct = round(100 * (1 - answered / reg["with_gbif_key"]), 1)
        sources.append(
            {
                "id": "iucn",
                "name": SOURCE_NAMES["iucn"],
                "files": 0,
                "rows": reg["with_gbif_key"],
                "missing_pct": missing_pct,
                "duplicates_removed": 0,
                "name_flags": 0,
                "label_issues": 0,
                "quarantined": 0,
                "licence": "IUCN terms (no redistribution)",
                "status": _worst(_status(0, 0, 0, 0, missing_pct), checks.get("iucn")),
            }
        )
    sites = ctx.get("sites")
    if sites is not None:
        no_elev = len(sites.get("sites_without_elevation") or [])
        total = sites["sites"] + no_elev
        sources.append(
            {
                "id": "dem",
                "name": SOURCE_NAMES["dem"],
                "files": 0,
                "rows": total,
                "missing_pct": round(100 * no_elev / total, 1) if total else 0.0,
                "duplicates_removed": 0,
                "name_flags": 0,
                "label_issues": 0,
                "quarantined": 0,
                "licence": "Copernicus DEM GLO-90 (attribute)",
                "status": _worst("warning" if no_elev else "good", checks.get("dem")),
            }
        )

    flags = [
        {
            "source_name": x["source_name"],
            "matched": x.get("matched_name") or "no match",
            "match_type": x.get("match_type") or "NONE",
            "note": x.get("note") or "",
        }
        for x in xwalk
        if x.get("flagged")
    ][:200]
    out: dict = {"sources": sources, "name_flags": flags}
    ad = data / "bronze" / "adaption" / "adaptive_report.json"
    if ad.exists():
        a = read_json(ad)
        if {"before", "after", "metric"} <= set(a):
            out["adaption_quality"] = {
                "before": _share(a["before"]),
                "after": _share(a["after"]),
                "metric": str(a["metric"]),
            }
    return out


def _share(v: float | int | str) -> float:
    """Quality scores go out as shares in [0, 1]; a report written in percent (61 → 0.61) is converted."""
    x = float(v)
    return min(1.0, max(0.0, x / 100 if x > 1 else x))


def _worst(status: str, check: str | dict | None) -> str:
    if not check:
        return status
    c = check.get("status") if isinstance(check, dict) else check
    mapped = CHECK_STATUS.get(str(c).lower())
    return max(status, mapped, key=lambda s: RANK[s]) if mapped else status
