# Spec card: Data Health builder

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE (D adds Adaption numbers) | P0 | H5–H7 | 45 min | `backend/ooty_data/gold/data_health.py` |

**Goal**: One JSON that proves we handled messy data: per-source counts, flags, quarantine, before/after.

**Read first**: `../02-data-pipeline.md` § 5; `../../../docs/dataExtraction/06-acceptance-checks.md`

**Inputs**: Manifests, silver, quarantine, xwalk, ML label issues, Adaption report.

**Outputs**: `data/gold/app/data_health.json` (`DataHealth`).

**Steps**
1. Aggregate per source.
2. Status rule from `02` § 5.
3. Include intake stages when present.

**Acceptance criteria**
1. Every number traceable to a file (RULES § 1.8).
2. Validates against the schema.

**Out of scope**: Running Adaption (D).
