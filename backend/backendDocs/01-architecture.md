# 01 — Architecture

## 1. Components
| Component | Package / folder | Job |
|---|---|---|
| Extractor (bronze) | `backend/ooty_data/sources/*` (exists as spec in `../../docs/dataExtraction/08`) | Downloads, manifests |
| **Silver pipeline** | `backend/ooty_data/silver/*` | Validate, normalise, match names, de-duplicate, compute signal-quality features, build events |
| **Gold builder** | `backend/ooty_data/gold/*` | Join ML exports with silver tables, ecology tables, priorities' non-ML inputs; render media; build Data Health |
| **ML package** (not ours) | `backend/ooty_models/` | Embeddings, heads, open-set, fusion, clustering, Discovery Loop; exports files + exposes functions (`03`) |
| **ML stub** | `backend/ooty_models_stub/` | Deterministic fake of the ML interface, so everything runs before the models exist |
| **API** | `backend/api/` | FastAPI: read endpoints, writes to app state, jobs, SSE, media, SPA hosting, snapshot export |
| App state | `data/app_state.sqlite` | Inbox status, notes, feedback, probes, registered classes, jobs |
| Frontend | `frontend/web/` | React SPA (`../../frontend/frontendDocs/`); built files served by the API |

## 2. Data flow
```
data/bronze/<source>/            raw, read-only                       (docs/dataExtraction E0–E12)
   │  python -m ooty_data silver
   ▼
data/silver/*.parquet            validated, normalised, names matched, de-duplicated, quality features, events
   │  ML owner: python -m ooty_models export   (reads silver, writes ↓)
   ▼
data/gold/ml/*                   embeddings, results, clusters, map, soundscape detections, metrics, registry
   │  python -m ooty_data gold
   ▼
data/gold/app/*.parquet|json     what the API serves (joined, typed, priority inputs, data health)
data/media/**                    spectrograms, tiles, thumbnails, clips, isolated audio
   │  uvicorn api.main:app
   ▼
/api/*  /media/*  /             → React dashboard
```

## 3. Process model (demo)
- **One process:** `uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1`.
- Inside it: the FastAPI app (async), **one GPU worker thread** that owns `ooty_models` (models loaded once at startup), a DuckDB connection pool (read-only), one SQLite connection (WAL mode).
- Static: `/media/*` from `data/media/`; `/` and unknown non-`/api` paths serve `frontend/web/dist/index.html` (SPA fallback).
- `--workers 1` is deliberate: models live in one process and one GPU (RTX 5050, 8 GB).

## 4. Modes (`OOTY_API_MODE`)
| Mode | Data source | Models | Use |
|---|---|---|---|
| `fixtures` | `frontend/web/src/mocks/fixtures/*.json` + `data/mock_media/` | `ooty_models_stub` | Before real data exists; frontend integration |
| `gold` | `data/gold/app/*` + `data/media/` | `ooty_models` (or stub if `OOTY_MODELS=stub`) | Normal and demo |
| `snapshot` | No API at all: `frontend/web/public/snapshot/*` written by `export_snapshot` | none | Fallback if the backend fails on stage (`07`) |

All three implement one `DataStore` interface (`04` § 2), so endpoint code never branches on mode.

## 5. Stack (pin exact versions in `backend/requirements.lock` at H0)
| Need | Choice | Why |
|---|---|---|
| Language | Python 3.12 | Same as ML side |
| Web | FastAPI + Pydantic v2 + uvicorn | Typed contract → OpenAPI → TS types |
| SSE | FastAPI `StreamingResponse` (`text/event-stream`) | No extra dependency |
| Analytics queries | DuckDB over Parquet | Fast filtering of 100k rows without a server |
| Tables | pyarrow, pandas (only in pipeline) | Parquet I/O |
| Schemas | pandera (pipeline), Pydantic (API) | Validation at both ends |
| App state | SQLite (stdlib `sqlite3`) | Zero setup |
| Audio (display/quality only) | soundfile, numpy, librosa (STFT, mel) | Spectrograms, SNR, band energy — **not** model input |
| Images | Pillow, numpy, imagehash | Thumbnails, blur/brightness/IR, perceptual hash |
| Names | rapidfuzz + GBIF species match (cached) | Typos and synonyms |
| HTTP (tests, GBIF) | httpx | Async-friendly, test client |
| Templates + PDF (Dossier, P2) | Jinja2 HTML templates; PDF via Playwright print (already used by FE) | No extra PDF library |
| Tests | pytest, pytest-asyncio | — |
| Lint | ruff | — |

## 6. Folder layout
```
backend/api/
  main.py              app factory, lifespan (load store, warm models, start worker), routers, static mounts
  schemas.py           Pydantic models = THE contract (mirrors frontend/frontendDocs/04)
  deps.py              get_store(), get_state(), get_jobs(), settings
  store/base.py        DataStore protocol
  store/fixtures.py    FixtureStore
  store/gold.py        GoldStore (DuckDB views, 05)
  state.py             SQLite access + migrations/
  jobs.py              GPU worker, queue, job records (06)
  sse.py               event formatting, heartbeats
  routes/              health, overview, observations, clusters, map, soundscapes, inbox, feedback,
                       trends, data_health, metrics, analyze, discovery, robustness, dossier, pulse, candidates
  dossier/templates/   Jinja2 HTML templates (en, ta)
  export_snapshot.py
  migrations/          001_init.sql, …
backend/ooty_data/
  (extractor modules from docs/dataExtraction/08)
  silver/              validate.py, names.py, dedup.py, quality.py, events.py, schemas.py
  gold/                joins.py, priority_inputs.py, media.py, data_health.py, organiser.py
backend/ooty_models_stub/      __init__.py implementing the 03 interface
backend/config/                sources.yaml, splits.yaml, organiser_map.yaml, api.yaml
backend/tests/                 see 09
```

## 7. Lanes (RULES.md § 0.5)
Backend engineers work in `backend/` and `docs/dataExtraction/`. They never edit `backend/ooty_models/` (ML owner) or `frontend/web/` (frontend). Anything needed from those sides goes in `REQUESTS.md`. Only someone assigned to integration may change both.
