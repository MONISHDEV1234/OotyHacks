# Spec card: Silver: validate and normalise

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE (A reviews) | P0 | H1–H3 | 60 min | `backend/ooty_data/silver/validate.py`, `schemas.py` |

**Goal**: Turn bronze manifests into a typed `media.parquet` plus a quarantine table, without losing a row silently.

**Read first**: `../02-data-pipeline.md` §§ 1, 2.1; `../../../docs/dataExtraction/05-layout-and-manifests.md`

**Inputs**: `data/manifests/*.parquet`, bronze files.

**Outputs**: `data/silver/media.parquet`, `data/silver/quarantine.parquet`, step log.

**Steps**
1. pandera models for all silver tables (`02` § 1).
2. Blocking and non-blocking rules exactly as `02` § 2.1.
3. Modality from magic bytes; timestamps to IST; `missing_fields` list.
4. Multiprocessing over files; resumable (skips rows whose sha256 is unchanged).

**Acceptance criteria**
1. Every manifest row ends up in media or quarantine (counts add up).
2. A corrupt wav and a missing-licence row are quarantined with the right rule.
3. Runs on 8k files in ≤ 5 min.

**Out of scope**: Name matching, de-dup (separate cards).
