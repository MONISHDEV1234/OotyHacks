# Spec card: Pydantic contract (`backend/api/schemas.py`)

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE (agreed with FE-2, C) | P0 | H0–H1 | 60 min | `backend/api/schemas.py`, `backend/tests/contract/` |

**Goal**: Every type in `../../../frontend/frontendDocs/04-data-contract.md` as Pydantic v2 models, published as OpenAPI so the frontend generates its types.

**Read first**: `../../../frontend/frontendDocs/04-data-contract.md`, `../04-api.md` § 3

**Inputs**: The TypeScript types in frontend/frontendDocs/04 (plus the new Discovery, Robustness, Pulse and candidate types).

**Outputs**: `backend/api/schemas.py`; `backend/tests/contract/openapi.json` snapshot.

**Steps**
1. Translate each TS type 1:1 (same field names, optional fields `| None = None`, literals as `Literal[...]`).
2. Validators: probabilities in [0, 1], priority 0–100, IDs match their patterns, no NaN.
3. `Page[T]` generic for paged lists; `ErrorBody` for errors.
4. Commit the OpenAPI snapshot; tell FE-2 to run `pnpm gen:types`.

**Acceptance criteria**
1. Every fixture in `frontend/web/src/mocks/fixtures/` validates (`test_fixture_parity.py`).
2. OpenAPI snapshot test passes.
3. Field names identical to frontend/frontendDocs/04 (checked by a script comparing names).

**Out of scope**: Changing field names without the change process in frontend/frontendDocs/04 § 6.
