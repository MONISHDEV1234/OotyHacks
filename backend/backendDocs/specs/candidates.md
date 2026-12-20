# Spec card: Cross-modal candidate taxa

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P3 | H16–H18 | 45 min | `backend/api/routes/candidates.py` |

**Goal**: Link audio and image unknown clusters that keep appearing at the same sites and hours.

**Read first**: `../04-api.md` § 4 (candidate taxa); `../../../docs/STRATEGY.md` (★4)

**Inputs**: Clusters, members, observation site/hour.

**Outputs**: `GET /api/candidates`.

**Steps**
1. Per cluster pair: (site, hour) overlap, Jaccard ≥ 0.3 and ≥ 3 shared site-nights.
2. Attach family agreement from taxonomy placement.

**Acceptance criteria**
1. Deterministic on the stub export.
2. Shown only as candidates (never as a species).

**Out of scope**: Claiming a match is the same species.
