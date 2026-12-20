# Spec card: Lasso → candidate cluster

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-2 | P2 | 3 | 45 min | `/discover` | `frontend/web/src/features/discover/` |

**Goal** — a scientist groups points the algorithm missed and sends them for investigation.

**Behaviour** — after a lasso selection, "Create candidate cluster" → name + note → creates an inbox item (`POST /api/inbox` — additive contract change via FE-2) with the selected observation IDs; the new item appears in the inbox with kind `cluster` and a "manual" tag.

**Acceptance criteria** — selections of 1–5,000 points work; the item links back to the same selection on the map.
