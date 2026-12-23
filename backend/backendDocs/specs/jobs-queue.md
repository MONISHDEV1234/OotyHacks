# Spec card: GPU job queue and SSE

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P0 | H4–H7 | 2 × 60 min | `backend/api/jobs.py`, `backend/api/sse.py` |

**Goal**: One GPU worker, prioritised queue, persisted job events, SSE with replay.

**Read first**: `../06-jobs-and-live-analysis.md` §§ 1–4, 6

**Inputs**: ML interface (stub).

**Outputs**: JobRunner, `/api/jobs/{id}`, `/api/jobs/{id}/events`, DELETE cancel, warm-up.

**Steps**
1. PriorityQueue + worker thread owning the models.
2. Persist jobs and events; thread-safe fan-out to SSE subscribers.
3. Cooperative timeout/cancel; stuck detection; crash recovery on startup.
4. SSE with `id`, `retry`, keep-alive, `Last-Event-ID` replay.

**Acceptance criteria**
1. `09` § 2 jobs/SSE tests pass.
2. The worker survives an exception and an OOM-style error from the stub.

**Out of scope**: Running more than one GPU job at once.
