# Spec card: Snapshot build (backend-free fallback)

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-2 | P1 | 3 | 45 min | all | `backend/api/export_snapshot.py`, `frontend/web/src/lib/api.ts` |

**Goal** — if the backend dies on stage, the whole story still runs.

**Build** — `python -m api.export_snapshot` writes every GET response to `frontend/web/public/snapshot/<path>.json` (observations and clusters one file each) and copies the needed media; `pnpm build:snapshot` makes `api.ts` read from `/snapshot/…` instead of `/api/…`. Live analysis shows its offline note; what-if and the threshold slider still work (browser maths).

**Acceptance criteria**
1. With the API stopped, `pnpm preview` of the snapshot build runs the full story.
2. Snapshot is copied to a USB drive and tested on a second laptop.
3. No mock data in the snapshot (MOCK ribbon absent; `mode: snapshot` in the status pill).
