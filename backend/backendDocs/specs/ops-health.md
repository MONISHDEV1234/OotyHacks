# Spec card: Ops: logging, health, safety

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P1 | H3–H5 | 45 min | `backend/api/main.py`, `backend/api/static.py`, `backend/api/logging.py` |

**Goal**: Logs you can debug from, a health endpoint that tells the truth, and safe static serving.

**Read first**: `../08-config-logging-security.md`; `../10-runbook.md` § 4

**Inputs**: —

**Outputs**: JSONL logging with redaction, full `/api/health`, `SafeStaticFiles`, SPA fallback, `make health`.

**Steps**
1. Request-ID and timing middleware; rotating JSONL.
2. Health fields from `04` § 4.
3. Path-traversal-safe static files; SPA fallback for non-`/api` paths.

**Acceptance criteria**
1. Media safety tests pass.
2. Health reports stub/real, gold version, ML export status, queue, VRAM.

**Out of scope**: Authentication beyond the optional LAN write token.
