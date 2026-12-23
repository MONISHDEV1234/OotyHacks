# Spec card: Silver: de-duplication

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P0 | H2–H4 | 60 min | `backend/ooty_data/silver/dedup.py` |

**Goal**: Find exact and near duplicates so they never leak between splits or inflate counts.

**Read first**: `../02-data-pipeline.md` § 2.3

**Inputs**: `media.parquet`.

**Outputs**: `dup_of` filled; duplicate counts by level for Data Health; cross-split report.

**Steps**
1. sha256 exact groups.
2. pHash (64-bit) with Hamming ≤ 4 via BK-tree or banding.
3. Audio fingerprint per `02` § 2.3, Jaccard ≥ 0.8.
4. Keep rule: role priority, source, item_id.
5. Cross-split duplicates → error report to A, never auto-fixed.

**Acceptance criteria**
1. Tests in `09` § 2 (de-dup row) pass.
2. Runs on 5k images + 5k clips in ≤ 10 min.

**Out of scope**: Embedding de-dup (done in gold after ML export).
