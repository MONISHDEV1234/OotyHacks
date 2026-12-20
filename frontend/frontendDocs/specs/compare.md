# Spec card: Compare mode

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P2 | 3 | 60 min | `/obs/:id/compare/:refId` | `frontend/web/src/features/compare/` |

**Goal** — a counterfactual explanation: the unfamiliar signal next to its closest known species.

**Data** — the observation + the reference (`references[]` or `closest_known`); feature deltas from the backend if available (`peak_hz`, `duration_s`, `active_hours`), else computed from regions.

**Layout** — two synchronised spectrogram panels (same scale), play A / play B / alternate; delta table: "peak frequency +1.8 kHz · call 0.4 s shorter · active 2 h earlier".

**Acceptance criteria** — identical axes on both panels; deltas show sign and unit; works for image references (side-by-side photos with boxes).
