# Spec card: Inbox and feedback writes

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P1 | H6–H8 | 60 min | `backend/api/routes/inbox.py`, `feedback.py`, `backend/api/state.py`, `backend/api/migrations/` |

**Goal**: Scientists' triage actions persist in SQLite and survive gold rebuilds.

**Read first**: `../04-api.md` § 4 (inbox and feedback), `../05-storage-media-state.md` § 2

**Inputs**: SQLite schema `001_init.sql`.

**Outputs**: PATCH/POST inbox, POST feedback, migrations runner, `python -m api.state reset`.

**Steps**
1. Migrations runner with `PRAGMA user_version`.
2. PATCH inbox with validation; manual lasso items (P2).
3. Feedback storage and the retrain trigger (disabled in demo mode).

**Acceptance criteria**
1. Status persists across an API restart and a gold rebuild.
2. 422 for invalid status, too-long note, relabel without species.

**Out of scope**: The retrain itself (ML function).
