# Spec card: Robustness Lab API

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P1 | H10–H14 | 60 min | `backend/api/routes/robustness.py` |

**Goal**: Move noise/blur/drop sliders and see the bucket and weights change — instantly for hero items, within 5 s otherwise.

**Read first**: `../04-api.md` § 4 (Robustness Lab); `../03-ml-boundary.md` § 3 (`perturb_and_score`)

**Inputs**: `robustness_grid.parquet` (ML), JobRunner.

**Outputs**: `POST /api/robustness`, `GET /api/robustness/results/{id}`.

**Steps**
1. Cached lookup; live job fallback.
2. Allowed grid validation.
3. Response with baseline and result.

**Acceptance criteria**
1. Cached ≤ 50 ms; live ≤ 5 s.
2. `drop: [image]` gives image weight 0 in the result.

**Out of scope**: Implementing perturbations (ML).
