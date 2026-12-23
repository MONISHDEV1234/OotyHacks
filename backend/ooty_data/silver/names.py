"""Silver step 2: name matching (backend/backendDocs/02 § 2.2, docs/dataExtraction/04 § 1).

Order: keep a key the source already gave → organiser reference / registry exact (scientific or common,
case-insensitive) → local fuzzy (rapidfuzz token_sort_ratio ≥ 92, flagged) → GBIF match (cache, or online
with --online at ≤ 3 req/s). Flagged matches go to a review sheet; none is auto-accepted."""

from __future__ import annotations

import csv
import json
import re
import time
from pathlib import Path

from rapidfuzz import fuzz, process

FUZZY_MIN = 92
UA = "ooty-hacks-research/0.1"


def norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


class GbifCache:
    def __init__(self, cache_dir: Path, online: bool = False):
        self.dir, self.online, self._last = cache_dir, online, 0.0
        cache_dir.mkdir(parents=True, exist_ok=True)

    def match(self, name: str) -> dict | None:
        f = self.dir / (re.sub(r"[^a-z0-9]+", "_", norm(name)) + ".json")
        if f.exists():
            return json.loads(f.read_text())
        if not self.online:
            return None
        import httpx

        wait = 1 / 3 - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        r = httpx.get(
            "https://api.gbif.org/v1/species/match",
            params={"name": name, "verbose": "false"},
            headers={"User-Agent": UA},
            timeout=20,
        )
        r.raise_for_status()
        f.write_text(r.text)
        return r.json()


def match_names(
    media: list[dict], registry: list[dict], reference: list[dict] | None = None, gbif: GbifCache | None = None
) -> tuple[list[dict], list[dict]]:
    """Fills species_key / label_level in `media` (in place). Returns (xwalk rows, flagged rows)."""
    by_sci = {norm(r["scientific"]): r for r in registry}
    by_common = {norm(r["display_name"]): r for r in registry}
    for ref in reference or []:  # organiser table is the authority for their data
        k = by_sci.get(norm(ref.get("scientific")))
        if k and ref.get("common"):
            by_common[norm(ref["common"])] = k
    choices = {**{n: r for n, r in by_sci.items()}, **{n: r for n, r in by_common.items()}}
    by_gbif = {r.get("gbif_key"): r for r in registry if r.get("gbif_key")}
    xwalk: dict[tuple[str, str], dict] = {}

    for m in media:
        raw = m.get("label_raw")
        if m.get("species_key"):
            m["label_level"] = "species"
            continue
        if not raw:
            m["label_level"] = "none"
            continue
        key = (m["source"], raw)
        if key not in xwalk:
            n = norm(raw)
            hit, mtype, conf, flagged, note = None, "NONE", 0.0, True, "no match"
            if n in by_sci:
                hit, mtype, conf, flagged, note = by_sci[n], "EXACT_LOCAL", 100.0, False, ""
            elif n in by_common:
                hit, mtype, conf, flagged, note = by_common[n], "COMMON_NAME", 100.0, False, "mapped via common name"
            else:
                best = process.extractOne(n, list(choices), scorer=fuzz.token_sort_ratio)
                if best and best[1] >= FUZZY_MIN:
                    hit, mtype, conf, note = choices[best[0]], "FUZZY_LOCAL", float(best[1]), "typo? needs review"
                elif gbif:
                    g = gbif.match(raw)
                    if g and g.get("matchType") not in (None, "NONE"):
                        acc = g.get("acceptedUsageKey") or g.get("usageKey")
                        hit = by_gbif.get(acc)
                        mtype, conf = f"GBIF_{g['matchType']}", float(g.get("confidence", 0))
                        flagged = g["matchType"] != "EXACT" or g.get("status") not in ("ACCEPTED", None)
                        note = (
                            "synonym, accepted name used"
                            if g.get("status") == "SYNONYM"
                            else ("" if hit else "matched in GBIF but not in our registry")
                        )
            xwalk[key] = {
                "source": m["source"],
                "source_name": raw,
                "matched_name": hit["scientific"] if hit else None,
                "accepted_key": hit["accepted_key"] if hit else None,
                "match_type": mtype,
                "confidence": conf,
                "flagged": flagged,
                "note": note,
                "display_name": hit["display_name"] if hit else None,
                "decision": None,
            }
        x = xwalk[key]
        if x["accepted_key"] and not x["flagged"]:
            m["species_key"], m["label_level"] = x["accepted_key"], "species"
        else:
            m["label_level"] = "none"
    rows = list(xwalk.values())
    return rows, [r for r in rows if r["flagged"]]


def write_review_sheet(path: Path, flagged: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=["source", "source_name", "matched_name", "match_type", "confidence", "note", "decision"]
        )
        w.writeheader()
        for r in flagged:
            w.writerow({k: r.get(k) for k in w.fieldnames})
