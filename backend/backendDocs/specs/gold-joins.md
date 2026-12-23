# Spec card: Gold builder: joins, ecology, priority inputs

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P0 | H4–H6 | 2 × 60 min | `backend/ooty_data/gold/` |

**Goal**: Turn ML exports + silver into the app tables the API serves.

**Read first**: `../02-data-pipeline.md` § 4; `../03-ml-boundary.md` §§ 2, 2.3

**Inputs**: `data/gold/ml/*`, silver tables, registry, DEM, GBIF, IUCN.

**Outputs**: `data/gold/app/*` + `manifest.json`.

**Steps**
1. Validate the ML export (`03` § 2.3); refuse on mismatch.
2. Build observations with nested JSON columns matching `Observation`.
3. Box coverage → q_image; embedding de-dup.
4. Ecology table (flags only) and priority inputs (formula from docs/research.md § P12).
5. Inbox seed, map, soundscapes, clusters, trends.
6. Atomic writes and manifest.

**Acceptance criteria**
1. Stub export → gold → every API response validates.
2. A rejected export leaves the previous gold untouched.
3. Ecology never changes `bucket` (test).

**Out of scope**: Changing any ML output value (bucket, scores) — pass through only.
