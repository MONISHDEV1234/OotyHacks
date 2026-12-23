# Spec card: API serving layer

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| ~~FE-2~~ **BE** | P0 | 0–1 | 2 × 60 min | `/api/*`, `/media/*`, `/` | `backend/api/` |

> **Moved to the backend.** The API is now built by the backend owner (BE) and fully specified in `../../../backend/backendDocs/` (cards `api-read-endpoints`, `jobs-queue`, `analyze`, `snapshot`). FE-2 consumes it. This card is kept as a summary; where it differs, `backend/backendDocs/` wins.

**Goal** — one FastAPI process that serves the contract from `04` over either fixtures or the real gold data, serves media and the built SPA, and runs live analysis on the RTX 5050.

**Structure**
```
backend/api/main.py            app, routers, static SPA (frontend/web/dist) + /media
backend/api/schemas.py         Pydantic v2 models = the contract
backend/api/store.py           DataStore interface; FixtureStore (JSON) and GoldStore (DuckDB over Parquet)
backend/api/routes/*.py        one router per resource (observations, clusters, map, inbox, ...)
backend/api/analyze.py         job runner + SSE
backend/api/export_snapshot.py writes every GET response to frontend/web/public/snapshot/
```

**Modes** — `OOTY_API_MODE=fixtures|gold`. `gold` reads `data/gold/` (agreed with A): `observations.parquet` (nested fields as JSON columns), `clusters.parquet`, `map.parquet`, `soundscapes.parquet`, `inbox.parquet`, `metrics.json`, `data_health.json`; trends are computed with DuckDB queries over `observations.parquet`.

**Live analysis** — B/C provide `ooty_models.analyze(path: str, meta: dict) -> Iterator[AnalyzeEvent | Observation]` (yields one event per stage, then the final `Observation`). The API: validates file type and size (audio ≤ 60 s, image ≤ 10 MB), runs **one job at a time** on the GPU worker (queue others), 60 s timeout, streams events over SSE, stores the resulting observation so `/obs/{id}` works. Models load at startup; `/api/health` reports `models_ready`.

**Writes** — `PATCH /api/inbox/{id}` and `POST /api/feedback` persist to `data/app_state.sqlite` (never to gold files).

**Acceptance criteria**
1. `uvicorn api.main:app` serves every endpoint in `04` § 3 in fixtures mode; `/openapi.json` generates types with no errors.
2. Response time < 100 ms for list endpoints on 600 fixtures; < 300 ms in gold mode on real data.
3. `python -m api.export_snapshot` writes all GET responses (including every observation and cluster detail) and the snapshot build runs the story with the API stopped.
4. A 30 s audio file through `/api/analyze` emits every stage and finishes; a corrupt file returns a clear `error` event.
5. CORS only for `localhost:5173` in dev.
