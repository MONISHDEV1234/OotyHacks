# Spec card: Live analysis

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P0 | H6–H9 | 90 min | `backend/api/routes/analyze.py` |

**Goal**: Drop a file in the UI and watch it pass every stage, ending with a full observation.

**Read first**: `../06-jobs-and-live-analysis.md` §§ 3, 5; `../04-api.md` § 4 (live analysis)

**Inputs**: JobRunner, media renderer, ecology lookup.

**Outputs**: `POST /api/analyze`, `GET /api/analyze/{job}/events`, `live_observations`.

**Steps**
1. Upload validation table from `06` § 3.
2. Forward stage events; fill skipped stages.
3. Backend post-steps (quality, ecology, priority, media, template explanation).
4. Store and serve `obs_live_<n>`.

**Acceptance criteria**
1. Stub: all 10 stages in order, < 3 s total.
2. Real models: 30 s clip ≤ 30 s.
3. Bad files get the right 413/415/422.

**Out of scope**: Calling Adaption live.
