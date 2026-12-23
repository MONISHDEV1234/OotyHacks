# Spec card: Read endpoints

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P0 | H2–H6 | 3 × 60 min | `backend/api/routes/` |

**Goal**: Every GET in `../04-api.md` § 4 (health to metrics) with filters, paging, ETags and errors.

**Read first**: `../04-api.md` §§ 3–4

**Inputs**: DataStore.

**Outputs**: Routers: health, overview, observations, clusters, map, soundscapes, inbox (GET), trends, data_health, metrics.

**Steps**
1. One router per resource; query models with validation.
2. Keyset cursor; ETag/304.
3. Summary builder enforces `headline_species = null` for unfamiliar/ambiguous.

**Acceptance criteria**
1. All `09` § 2 endpoint tests pass on both stores.
2. Performance targets in `09` § 3.
3. FE runs against it with zero zod errors.

**Out of scope**: Writes, jobs.
