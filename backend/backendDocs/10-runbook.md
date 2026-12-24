# 10 — Runbook

## 1. Setup (once per laptop)
```bash
cd ~/Projects/WORK/ooty
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.lock    # pinned at H0
export PYTHONPATH=$PWD/backend              # Python packages live in backend/ (make sets this itself)
cp .env.example .env                        # fill in your own keys
python -m ooty_data doctor                  # checks Python, disk, GPU driver ≥ 570, CUDA 12.8 torch, keys present (not printed)
```

## 2. Make targets
Run every command from the **repo root**: `data/` lives there, the Python packages in `backend/`. `make` sets `PYTHONPATH=backend`; for a bare `python -m …` command, export it once (§ 1).

| Target | Runs |
|---|---|
| `make api` | `uvicorn api.main:app --reload --host 127.0.0.1 --port 8000` (dev, `OOTY_API_MODE` from config) |
| `make api-fixtures` | Same with `OOTY_API_MODE=fixtures OOTY_MODELS=stub` |
| `make api-real` | Same with `OOTY_API_MODE=fixtures OOTY_MODELS=real`: the real models answer in Live analysis, every other page shows made-up sample data. Needs only `make models` |
| `make pipeline` | `python -m ooty_data silver && python -m ooty_data gold` |
| `make models` | `python backend/get_models.py`: downloads the models named in `backend/config/models.lock.json` (networks from their publishers, our trained files from a GitHub release). Run after cloning and after every pull; only changed files are downloaded, and files you trained yourself are kept |
| `make models-check` | Which model files are missing, old or changed on this computer (exit 1 if any) |
| `make models-pack`, `make models-publish` | After training (`make train` packs by itself): bundle our trained files and update the lock file, then upload the bundle as a release. Commit the lock file with the code that needs it. The repository is public: never add organiser data (Ghost Population) to the bundle |
| `make train` | `python -m ooty_photo fit`, `python -m ooty_audio fit`, `ooty_audio fit-noise`, then `ooty_place fit` and `ooty_taxon fit`, which depend on the first two (every choice on val), `python -m ooty_ghost run` (GPU laptop, downloads in `data/`) |
| `make eval` | `python -m ooty_photo evaluate`, `ooty_audio evaluate`, `ooty_ghost evaluate`, then `python -m ooty_models export` → `data/gold/ml/metrics.json`. The only source of reported numbers (RULES § 7.3); makes no choices, so a re-run gives the same numbers |
| `python -m ooty_models archive` | Held-out photos and recordings of the region, with public facts on places and species → `data/manifests`, `data/bronze` (needs the network once) |
| `python -m ooty_models export` | Results of the trained models → `data/gold/ml/`; run after `ooty_data silver`, before `ooty_data gold` |
| `corepack pnpm run build:api` (in `frontend/web`) | The pages for the real API; start it with `OOTY_API_MODE=gold OOTY_MODELS=real` |
| `make stub-export` | `python -m ooty_models_stub export` → fake `data/gold/ml/` |
| `make rehearse` | `python -m ooty_data silver && python -m ooty_models_stub rehearse && python -m ooty_data gold`: the whole pipeline on A's real downloads with stub results (labels, not a model) |
| `make health` | A's `python -m ooty_data verify` (when built) + `python -m api.demo`: gold manifest, media folder size, models, heroes and their media, measured numbers, trained heads, Ghost results, snapshot freshness, Chromium (exit 1 on any ✘) |
| `make demo-check` | Same checklist with `--models real`, without serving |
| `make test` / `make perf` | `pytest -q -m "not perf"` / `pytest -q -m perf` |
| `make snapshot` | Offline copy in `frontend/web/dist-offline`: `pnpm run build:offline`, then `python -m api.export_snapshot` |
| `make demo` | Build web, then `OOTY_DEMO=1 OOTY_MODELS=real uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1` |
| `make lint` | `ruff check . && ruff format --check .` |

### Getting the demo laptop ready (the RTX 5050 laptop, with the downloads in `data/`)
1. `git pull` on `main`; `make test` green.
2. `make train` (only if model code, config or data changed since the last run), then `make eval`.
3. `make pipeline`: silver, then gold, with the new export.
4. Pick the hero observations and the rehearsed probe together; write them into `backend/config/demo.yaml` (`07` § 4).
5. `make snapshot` (offline fallback).
6. `make demo-check`: every line ✔, or a ! that the team has read and accepted. "measured numbers" must be ✔ before any number goes on a slide.

## 3. Event-day timeline (backend)
| When | Backend does | Done when |
|---|---|---|
| H0–H1 | Scaffold, `backend/api/schemas.py` from `../../frontend/frontendDocs/04`, sign `03` with the ML owner, agree `burst_gap_s` | `make api-fixtures` serves every GET; OpenAPI snapshot committed |
| H1–H3 | Stub + contract test; DataStore (fixtures + gold); silver `validate`, `names` | `make test` green; silver tables for public data |
| H3–H6 | `dedup`, `quality`, `context`, `events`, media rendering, read endpoints on gold (stub export) | Dashboard runs on gold from the stub |
| H6 (as soon as A has public data) | `make rehearse` on the real downloads | Gold from real media, real Data Health; mismatched fields found before 12:00 |
| H4–H7 | Job queue, SSE, analyze with stub, Data Health | Live analysis works end to end with stub |
| H6–H10 | Inbox/feedback, snapshot, ops/health; gold joins ready for the first real export | Snapshot builds |
| **H10** | **First real ML export → `make pipeline` → gold mode** | Dashboard shows real results |
| **12:00** | **Organiser intake: copy → inventory → profile → map → silver (2 h box)** | Organiser data in silver; zero-shot export from ML rebuilt into gold |
| H10–H14 | Discovery Loop and Robustness endpoints | Rehearsed probe works |
| H14–H17 | Real models in the worker (`OOTY_MODELS=real`); Dossier, Pulse | Analyze on GPU ≤ 30 s |
| H17 | Hero observations chosen → `backend/config/demo.yaml` | Robustness grid exported by ML |
| **H19** | **Freeze**; `make snapshot`; USB copy; offline test | Snapshot passes the QA list |

## 4. Failure playbook
| Symptom | Likely cause | Do this |
|---|---|---|
| `/api/health` `models_ready: false` for > 2 min | Weights missing, driver/CUDA mismatch, VRAM full | Check `data/logs/api.jsonl`; `nvidia-smi`; restart with `OOTY_MODELS=stub` so the dashboard keeps working (GPU features show "unavailable") |
| `ml_export: "rejected: …"` | ML export doesn't match the contract or splits | API keeps serving the previous gold; send the message to the ML owner; re-run `make pipeline` after their fix |
| Analyze job `error: GPU ran out of memory` | Long clip or another GPU process | Close other GPU jobs (one at a time); use a shorter clip |
| `gpu_worker: "stuck"` | A model call hung | Restart the API (state is in SQLite; nothing is lost) |
| Lists slow (> 500 ms warnings) | Cold DuckDB or unsorted Parquet | Hit the endpoint once to warm; check the gold builder sorted `observations.parquet` |
| Media 404 | Gold rebuilt but media not rendered | `python -m ooty_data gold --only media` |
| Organiser files in an unexpected layout | — | Extend `backend/config/organiser_map.yaml` (globs, CSV joins); never rename their files |
| Wi-Fi down | — | Everything keeps working (§ 6); the header shows "Offline" |
| An upload's explanation says "template" | Ollama stopped or the model missing | `/api/health` → `writer.detail` says which; `ollama serve`, `ollama pull qwen3.5:4b` |
| Laptop dies on stage | — | Second laptop: `frontend/web/dist-offline` from USB, `pnpm exec vite preview --outDir dist-offline` (07 § 3) |
| SQLite "database is locked" | A second process opened it | Run only one API process; stop the other |

## 5. Who to call
Backend owner (BE) for anything in `backend/api/`, `backend/ooty_data/` silver/gold, media, snapshot. ML owner for model loading, export contents and GPU memory inside models. A for splits and extraction. FE-2 for anything the UI shows wrongly after the API response is correct.

## 6. The whole app with no internet
**Once, online:**
1. `make writer`: downloads the text writer's model into Ollama and prints 12 samples with the pass rate. Also `ollama pull qwen3.5:2b`, the smaller spare. Start Ollama with `OLLAMA_NO_CLOUD=1`.
2. `corepack pnpm run build:api` in `frontend/web`. Plain `pnpm build` is the mock-data demo.
3. With the models warm, `nvidia-smi` stays under 7 GB (RULES § 7.5). If not, set `writer.model: qwen3.5:2b`.

Stored observations show the Adaption texts; the local model writes for new uploads. A writer trained by Adaption replaces the stock model only if it does better: `docs/dataExtraction/sources/D8-adaption-corpora.md`.

**Then:**
1. `make offline-check`: the whole app with every outside connection from the API process refused. All ✔ needed.
2. Wi-Fi off, Bluetooth off, **restart the laptop**, `make demo`, and click through the demo path. The restart matters: it proves nothing was left over in memory or a cache.
3. Record the backup video.

In Docker, run with `--network host` so the container reaches Ollama on 127.0.0.1; Chromium is not in the image, so dossiers print from the browser.
