# Spec card: Snapshot export

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE (FE-2 tests in the browser) | P1 | H8–H10, again at H19 | 60 min | `backend/api/export_snapshot.py` |

**Goal**: A static copy of every GET and the media it references, so the demo works with no backend.

**Read first**: `../07-snapshot-and-demo.md`; `../../../frontend/frontendDocs/specs/snapshot.md`

**Inputs**: Running app (in-process), `backend/config/demo.yaml`.

**Outputs**: `frontend/web/public/snapshot/**` + manifest.

**Steps**
1. Endpoint list from `07` § 2.
2. Media copy and missing-file check.
3. Size and validation checks.

**Acceptance criteria**
1. Offline test passes (`07` § 3).
2. Manifest lists zero missing files.

**Out of scope**: POST/SSE in snapshot mode.
