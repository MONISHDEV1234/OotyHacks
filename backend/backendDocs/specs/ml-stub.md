# Spec card: ML stub and contract test

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE (ML owner reviews) | P0 | H1–H2 | 60 min | `backend/ooty_models_stub/`, `backend/tests/contract/test_ml_boundary.py` |

**Goal**: A deterministic fake of the whole ML interface and export, so backend and frontend never wait for the models.

**Read first**: `../03-ml-boundary.md` (all)

**Inputs**: The interface in `03` § 3 and file list in `03` § 2.

**Outputs**: Stub package with `export` CLI; contract test parametrised over stub/real.

**Steps**
1. Implement every `Models` method with seeded outputs (`03` § 4 rules: `rain` → noise, `unknown` → unfamiliar, `blurry` → ambiguous).
2. `python -m ooty_models_stub export --n-obs N` writes a full valid `data/gold/ml/` including `registry.json` with the current split hash.
3. Contract test from `03` § 5.

**Acceptance criteria**
1. Contract test passes for the stub.
2. `make stub-export && make pipeline` yields a gold export the API serves.
3. Same input → identical output across runs.

**Out of scope**: Any real model or training code.
