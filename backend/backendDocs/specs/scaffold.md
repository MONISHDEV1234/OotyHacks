# Spec card: Backend scaffold

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P0 | H0 | 45 min | `backend/api/`, `backend/ooty_data/silver`, `backend/ooty_data/gold`, `backend/tests/`, `Makefile` |

**Goal**: An empty but runnable backend: app factory, settings, folders, Makefile, lint and test setup.

**Read first**: `../01-architecture.md` §§ 3–6, `../08-config-logging-security.md` § 1, `../10-runbook.md` § 2

**Inputs**: Pinned stack (`01` § 5).

**Outputs**: Folder layout from `01` § 6; `backend/requirements.lock`; `backend/config/api.yaml`; `Makefile` targets; `GET /api/health` returning `{ok: true}`.

**Steps**
1. Create the folders and empty modules from `01` § 6.
2. `backend/api/settings.py` (Pydantic `BaseSettings`, prefix `OOTY_`, reads `backend/config/api.yaml`).
3. `backend/api/main.py` `create_app()` with lifespan, request-ID and timing middleware, `/api/health`.
4. Makefile targets from `10` § 2 (stubs where the target's module doesn't exist yet).
5. pytest config with the no-network guard; ruff config.

**Acceptance criteria**
1. `make api-fixtures` starts and `/api/health` returns 200.
2. `make test` and `make lint` pass.
3. No secrets read by the API; `.env` untouched.

**Out of scope**: Endpoints beyond health; any model code.
