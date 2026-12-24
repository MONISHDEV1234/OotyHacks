# 08 — Config, logging, security and privacy

## 1. Config
Precedence: environment variable > `backend/config/api.yaml` > defaults in `backend/api/settings.py` (Pydantic `BaseSettings`, prefix `OOTY_`).

```yaml
# backend/config/api.yaml
mode: gold                    # fixtures | gold     (snapshot needs no API)
models: stub                  # stub | real
host: 127.0.0.1
port: 8000
paths:
  gold_app: data/gold/app
  gold_ml: data/gold/ml
  media: data/media
  state_db: data/app_state.sqlite
  uploads: data/uploads
  web_dist: frontend/web/dist
  models_dir: models
limits:
  upload_mb: 25
  audio_max_s: 60
  image_max_mb: 10
  queue_max: 5
  page_max: 200
events:
  window_min: 10
  burst_gap_s: 10             # team decision at H0 (F1 proposes 3)
duckdb:
  threads: 4
  memory_limit: 2GB
writer:                       # the local language model (06 § 6); it must be on this machine
  enabled: true
  url: http://127.0.0.1:11434
  model: qwen3.5:4b
  trained_with_adaption: false
  timeout_s: 25
  keep_alive: -1
dev_cors: false               # true only while running the Vite dev server
log_level: INFO
```
| Env var | Meaning |
|---|---|
| `OOTY_API_MODE`, `OOTY_MODELS` | Override `mode`, `models` |
| `OOTY_HOST`, `OOTY_PORT` | Bind address |
| `OOTY_DEMO=1` | Demo mode (`07` § 4) |
| `OOTY_WRITER` | The whole `writer` block as JSON, e.g. `{"model": "qwen3.5:2b"}` (missing keys take the defaults) |
| `OOTY_WORKERS` | Pipeline CPU workers |
| `OOTY_OFFLINE` | Default 1: the pipeline uses caches only, and the API stops the model libraries from going online |
Secrets (GBIF, Kaggle, HF, Adaption) are read only from `.env` by the pipeline jobs that need them (`../../docs/dataExtraction/02-credentials-and-setup.md`). **The API needs no secrets.** AI agents never open `.env`; they read `.env.example`.

## 2. Logging
- JSON Lines to `data/logs/api.jsonl` (rotating, 10 MB × 5) and human-readable to the console.
- Every request: `{ts, level, request_id, method, path, status, ms, store_version}`. The `X-Request-ID` header is echoed back (generated if absent).
- Every job: `{ts, job_id, kind, status, stage, ms, error?}`.
- Pipeline steps: `data/logs/<step>.jsonl` with counts in/out and quarantine reasons.
- **Redaction:** never log request bodies, upload contents, coordinates of uploads at full precision (round to 0.01°), tokens or headers like `Authorization`/`Cookie`. Exceptions are logged with a stack trace in the log file only; the client gets `internal` + request ID.
- Slow-request warning when `ms > 500`.

## 3. Security (local demo, threat model: a shared venue network and curious visitors)
| Risk | Control |
|---|---|
| Others on the venue Wi-Fi reach the API | Bind `127.0.0.1` by default. LAN only with `OOTY_HOST=0.0.0.0` for a teammate's laptop, and then only for the session |
| Path traversal via `/media/../../.env` | `SafeStaticFiles`: resolve the path, require it to stay inside `data/media`, reject symlinks and dotfiles (404) |
| Malicious uploads | Magic-byte checks, size/duration/pixel limits (`06` § 3), files stored under server-chosen names, never executed, decoded with soundfile/Pillow only, upload folder outside `frontend/web/` and `media/` |
| SQL injection | Bound parameters only; the sort column chosen from an allow-list |
| XSS through notes or names | API returns JSON; the frontend renders text, never HTML. Dossier templates autoescape (Jinja2 `autoescape=True`) |
| Resource exhaustion | Queue limit + 429, page limits, request body limit, job timeouts |
| No authentication | Accepted for a local single-user demo and stated in the README. Writes are low-risk (inbox notes). If LAN mode is used, set `OOTY_WRITE_TOKEN` and require `X-Write-Token` on POST/PATCH/DELETE |
| Dependency risk | Pinned `backend/requirements.lock`; no new dependency without the owner (RULES § 10.6) |

## 4. Privacy and data protection
- Organiser data stays local (`data/bronze/organiser/`), is never uploaded to outside services by the backend, and is excluded from public screenshots unless the organisers allow it.
- Person/vehicle detections are filtered before media rendering (`05` § 3.3); EXIF GPS is stripped from rendered images.
- Uploads are deleted after 24 h; live observations stay in SQLite only for the session (`python -m api.state reset`).
- Licences and attribution are carried into every `Reference` and Dossier.
