# backend/backendDocs — the backend, everything except the ML models

Ooty Hacks 2026 · Mission 02 "Beyond the Canopy". These docs describe the backend. The ML models (encoders, heads, calibration, open-set scores, fusion maths, clustering, Discovery Loop probe training) belong to the ML owner and are **out of scope**: they are only reached through the boundary in `03-ml-boundary.md`.

## Scope boundary
```
             ┌──────────────── BACKEND (these docs) ────────────────────┐
 bronze ───► │ ooty_data silver/gold pipeline ──► gold Parquet + media   │
 (dataExtr.) │        ▲                                   │              │
             │        │ ML exports (files)                ▼              │
             │  ┌─────┴──────────┐   Python calls   backend/api/ (FastAPI)  ────┼──► frontend/web/ (React, frontend/frontendDocs)
             │  │ ooty_models    │◄─────────────────  jobs · SSE · state  │
             │  │ (ML owner)     │                    media · snapshot    │
             └──┴────────────────┴──────────────────────────────────────┘
```
| Area | Owner | Docs |
|---|---|---|
| Bronze extraction (downloads, manifests) | A | `../../docs/dataExtraction/` |
| **Silver/gold data pipeline (non-ML)** | BE (+ A for splits) | `02-data-pipeline.md` |
| **ML boundary** (what ML must deliver and how the backend calls it) | BE + ML owner (both sign) | `03-ml-boundary.md` |
| **API, jobs, storage, media, snapshot, ops** | BE | `04`–`10` |
| ML models themselves | ML owner (B/C) | `../ooty_audio`, `../ooty_photo`, `../ooty_ghost` |
| Data contract types | BE owns `backend/api/schemas.py`; shapes documented in `../../frontend/frontendDocs/04-data-contract.md` | — |
| Fusion and bucket rules | C | `../../frontend/frontendDocs/05-fusion-and-buckets.md` |
| Dashboard | FE-1, FE-2 | `../../frontend/frontendDocs/` |

## Read in this order
| # | File | What it answers |
|---|---|---|
| 01 | `01-architecture.md` | Components, process, modes, stack, folders |
| 02 | `02-data-pipeline.md` | Every non-ML silver/gold step, schemas, gold tables, organiser intake |
| 03 | `03-ml-boundary.md` | Files and functions the ML side provides; the stub; contract test |
| 04 | `04-api.md` | Every endpoint: source, query, validation, errors, performance |
| 05 | `05-storage-media-state.md` | DuckDB views, SQLite state, media rendering |
| 06 | `06-jobs-and-live-analysis.md` | GPU job queue, SSE, uploads |
| 07 | `07-snapshot-and-demo.md` | Backend-free fallback, demo mode |
| 08 | `08-config-logging-security.md` | Config, logs, security, privacy |
| 09 | `09-testing-and-performance.md` | Tests, contract tests, performance targets |
| 10 | `10-runbook.md` | Commands, event-day timeline, failure playbook |

## Rules that matter most here
1. The backend **never** contains model code and **never** re-implements fusion rules: it calls `ooty_models` and reads its exports.
2. The backend **never writes into gold files produced by ML**; app state lives in SQLite.
3. Every response matches `backend/api/schemas.py`; every change follows `../../frontend/frontendDocs/04-data-contract.md` § 6.
