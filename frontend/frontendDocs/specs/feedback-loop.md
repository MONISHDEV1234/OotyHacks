# Spec card: Feedback loop

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-2 | P2 | 3 | 60 min (+ ML-side retrain function from A/C) | evidence board actions, `/trust` | `frontend/web/src/features/feedback/` |

**Goal** — show the system adapting: a scientist's confirmation or relabel retrains the linear heads on cached embeddings in seconds.

**Data** — `POST /api/feedback` → `{ retrain_job }`; progress via `/api/analyze/{job}/events`-style SSE; refreshed `/api/metrics`.

**Behaviour** — after Confirm/Relabel/Mark noise, a toast "Learning from your label… (n labels this session)"; when retrain finishes, Trust tiles show the delta ("+0.8 macro-F1") with before/after.

**Acceptance criteria** — retrain never blocks the UI; failures show a clear message and keep the label stored; labels persist in `app_state.sqlite`.
