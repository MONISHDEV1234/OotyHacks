# Spec card: Silver: name matching

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE (A reviews flagged names) | P0 | H1–H3 | 60 min | `backend/ooty_data/silver/names.py` |

**Goal**: Map every label to an accepted GBIF key with its match type, catching typos, synonyms and common names.

**Read first**: `../02-data-pipeline.md` § 2.2; `../../../docs/dataExtraction/04-names-and-splits.md` § 1

**Inputs**: `media.parquet` labels, organiser species reference (when available), registry.

**Outputs**: `name_xwalk.parquet`; `species_key`, `label_level` filled in media; review sheet `data/review/names_flagged.csv`.

**Steps**
1. Organiser reference table first, then local fuzzy (rapidfuzz ≥ 92), then GBIF match (cached, ≤ 3 req/s).
2. Flags per docs/dataExtraction/04; trap list.
3. Offline mode uses cache only.

**Acceptance criteria**
1. Typos and synonyms in the test fixtures resolve correctly.
2. Every flagged match appears in the review sheet; none auto-accepted.
3. No network in tests (cache fixtures).

**Out of scope**: Choosing training species (A's split plan).
