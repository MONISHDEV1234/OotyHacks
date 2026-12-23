# 04 — API

FastAPI app in `backend/api/`. **Types** are the shapes in `../../frontend/frontendDocs/04-data-contract.md`, implemented as Pydantic v2 models in `backend/api/schemas.py` (BE owns it). This doc defines **server behaviour**: where each response comes from, how it is queried, what is validated, which errors are returned and how fast it must be.

## 1. App structure
```python
# backend/api/main.py (sketch)
def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="Shola API", version=settings.contract_version, lifespan=lifespan)
    app.add_middleware(RequestIdMiddleware); app.add_middleware(TimingLogMiddleware)
    if settings.dev_cors: app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"])
    for r in routers: app.include_router(r, prefix="/api")
    app.mount("/media", SafeStaticFiles(directory=settings.media_dir), name="media")
    app.mount("/", SPAStaticFiles(directory=settings.web_dist, html=True), name="spa")
    return app

@asynccontextmanager
async def lifespan(app):
    app.state.store = make_store(settings)        # FixtureStore | GoldStore
    app.state.state = AppState(settings.state_db) # SQLite, runs migrations
    app.state.jobs  = JobRunner(settings)          # starts GPU worker thread, loads models (06)
    app.state.watcher = start_gold_watcher(app)    # reload store when gold/app/manifest.json changes
    yield
    app.state.jobs.shutdown(); app.state.state.close()
```

## 2. DataStore interface
```python
class DataStore(Protocol):
    def overview(self) -> Overview: ...
    def list_observations(self, q: ObsQuery) -> Page[ObservationSummary]: ...
    def get_observation(self, obs_id: str) -> Observation | None: ...
    def list_clusters(self) -> list[Cluster]: ...
    def get_cluster(self, cid: str) -> ClusterDetail | None: ...
    def map_points(self) -> MapPoints: ...
    def list_soundscapes(self) -> list[Soundscape]: ...
    def get_soundscape(self, sid: str) -> Soundscape | None: ...
    def inbox_base(self) -> list[InboxItem]: ...          # ranks from gold; status/notes merged from SQLite
    def trends(self, f: TrendFilter) -> Trends: ...
    def data_health(self) -> DataHealth: ...
    def metrics(self) -> Metrics: ...
    def pulse(self, site: str | None) -> list[SitePulse]: ...
    def candidates(self) -> list[CandidateTaxon]: ...
    def version(self) -> str: ...                          # gold manifest hash → ETag
```
- `FixtureStore`: loads JSON fixtures into memory; filtering in Python.
- `GoldStore`: DuckDB views over `data/gold/app/*.parquet` (`05` § 1); filtering in SQL; JSON columns parsed into Pydantic models.
- **Hot reload:** when `gold/app/manifest.json` changes, a new store is built in the background and swapped atomically; in-flight requests finish on the old one.
- **Review overlay:** observation `review`, inbox `status`/`note` and cluster `status` always come from SQLite and are merged in at response time.

## 3. Conventions
- Prefix `/api`. JSON only (except SSE, media, Dossier HTML/PDF).
- **Paging:** `limit` (default 50, max 200) + opaque `cursor` = base64url of `{"k": <sort key>, "id": <last id>}` (keyset paging, stable under inserts). Response `{items, next_cursor, total}`.
- **Filters** validated by Pydantic; unknown query params → 422.
- **Errors:** `{ "error": { "code": "not_found", "message": "Observation obs_123456 not found", "detail": {...} } }`. Codes: `bad_request` 400, `not_found` 404, `conflict` 409, `payload_too_large` 413, `unsupported_media` 415, `validation_error` 422, `busy` 429 (job queue full), `models_unavailable` 503, `internal` 500 (message generic, detail only in logs).
- **Caching:** GET responses carry `ETag: <store.version()>-<hash(query)>`; `If-None-Match` → 304. Media: `Cache-Control: public, max-age=86400, immutable` (file names include a content hash).
- **Times** in IST ISO 8601. **Numbers** never NaN/Infinity (replaced by `null` and logged).
- OpenAPI at `/openapi.json`; FE runs `pnpm gen:types` from it.

## 4. Endpoints — behaviour
Performance targets: p95 on the demo laptop, gold mode, warm cache.

### Health and overview
| Endpoint | Source | Behaviour | Target |
|---|---|---|---|
| `GET /api/health` | runtime | `{ok, mode, models_ready, models: 'stub'|'real', gold_version, ml_export, queue_length, gpu: {vram_used_mb, vram_total_mb}}`. Never fails: reports problems in fields | 20 ms |
| `GET /api/overview` | `observations`, `clusters`, `inbox`, `sites`, `data_health.json`, intake state | Counts per modality×bucket (`GROUP BY`), new clusters (`status = 'new'`), top 5 inbox items, data-health score (share of sources `good`, 0–100), sites with counts, intake status | 80 ms |

### Observations
`GET /api/observations` — query model:
| Param | Type | SQL |
|---|---|---|
| `bucket` | multi enum | `bucket IN (...)` |
| `modality` | `audio`/`image`/`tabular` | `json_extract(modalities_json, '$.<m>.present') = true` |
| `missing` | modality | `... = false` |
| `site` | multi | `site_id IN (...)` |
| `from`, `to` | ISO | `recorded_at BETWEEN` |
| `conf_min` | 0–1 | `p >= ?` |
| `conflict` | bool | `conflict >= tau_conflict` |
| `q` | text ≤ 64 | `headline_species_key` / common / scientific `ILIKE` via `species` join |
| `cluster` | id | `cluster_id = ?` |
| `sort` | `time`\|`priority`\|`confidence` | `ORDER BY recorded_at DESC, id` / `priority_score DESC, id` / `p DESC, id` |
| `cursor`, `limit` | — | keyset `WHERE (key, id) < (?, ?)` |
Returns `Page<ObservationSummary>` (summary columns only — never the JSON blobs). `total` from a `COUNT(*)` with the same filters (cached per filter set until reload). Target 100 ms for 100k rows.

`GET /api/observations/{id}` — one row, JSON columns → `Observation`; merges `review` from SQLite and `explanation` from `explanations/<id>.json` (fallback: template text built from the fields, `source: 'template'`). 404 if absent. Target 40 ms.

### Clusters, map, soundscapes
| Endpoint | Behaviour | Target |
|---|---|---|
| `GET /api/clusters` | All clusters sorted by `priority.score` DESC; exemplars = up to 12 summaries (highest novelty first); status from SQLite | 80 ms |
| `GET /api/clusters/{id}` | Cluster + `members` (summaries, paged internally to 500) | 80 ms |
| `GET /api/map` | Columnar `MapPoints` built once per gold version and cached in memory (≈ 1 MB for 20k points); gzip | 30 ms cached |
| `GET /api/soundscapes`, `/{id}` | Soundscape rows + detections ordered by `t0` | 50 ms |

### Inbox and feedback
| Endpoint | Behaviour | Errors |
|---|---|---|
| `GET /api/inbox` | Gold ranking + SQLite status/note overlay; items with status `artefact` move to the end; manual items (lasso) included | — |
| `PATCH /api/inbox/{id}` | Body `{status?, note?}` (note ≤ 2,000 chars). Writes SQLite `inbox_status` with `updated_at`; returns the merged item | 404, 422 |
| `POST /api/inbox` | (P2, lasso) Body `{title, note?, obs_ids[1..5000]}` → manual cluster item `kind: 'cluster'`, tag `manual` | 422 if any obs_id unknown |
| `POST /api/feedback` | Body `{obs_id, action: confirm|relabel|noise, species_key?}`; stores in `feedback`; if ≥ 5 new labels since the last retrain and `retrain_enabled`, enqueues a `retrain` job and returns `{accepted, retrain_job}` | 404, 422 (relabel without species_key) |

### Trends, data health, metrics
| Endpoint | Behaviour |
|---|---|
| `GET /api/trends?site&from&to` | DuckDB aggregations: richness by elevation band (250 m bands) × month; activity by hour × bucket; richness by elevation (100 m bins); weather vs detections (if organiser metadata has weather; else empty list); anomalies = observations with any ecology flag, top 50 by priority; IUCN counts of detected known species. Cached per filter |
| `GET /api/data-health` | `gold/app/data_health.json` + live intake stages |
| `GET /api/metrics` | `gold/ml/metrics.json` passed through (validated) |
| `GET /api/ghost` | Ghost Population report from `gold/ghost/*.json` (`python -m ooty_ghost run`, then `evaluate`); 404 until built |

### Live analysis (`06` for the queue)
| Endpoint | Behaviour |
|---|---|
| `POST /api/analyze` | `multipart/form-data`: `file` (one recording, one photo, or one of each: two files of the same moment are judged together by the fusion rules) + optional `site_id, lat, lon, recorded_at`. Validates (§ 06.3), stores to `data/uploads/<job>/`, enqueues `analyze`, returns `202 {job, position}`. 413/415/422 on bad input, 429 if the queue holds ≥ 5 jobs, 503 if models not ready |
| `GET /api/analyze/{job}/events` | SSE (`06` § 4). Replays past events of the job first, so reconnects never miss stages |
| `GET /api/jobs/{job}` | `{job, kind, status, position, created_at, started_at, finished_at, error?, result_ref?}` |
| `DELETE /api/jobs/{job}` | Cancel if queued; running jobs are cancelled at the next stage boundary |

### Discovery Loop (STRATEGY ★1, TRAINING_STEPS T14) — card `specs/discovery-loop-api.md`
| Endpoint | Behaviour |
|---|---|
| `POST /api/discovery/probes` | Body `{name (1–80 chars), positive_ids (3–50 obs_ids), negative_ids (0–200)}`. Validates IDs exist and positives are not test-unknown items in eval mode (`metrics.item_scores` marks them; refuse with 409 `sealed_test_item`). Enqueues `discovery_train` then `discovery_scan` as one job; returns `202 {job, probe_id}` |
| `GET /api/discovery/probes/{probe_id}` | `{probe, status, detections: [{obs: ObservationSummary, score}], by_site: [{site_id, count}], by_day: [{date, count}]}` — map/timeline data for the "23 past detections" moment |
| `POST /api/discovery/probes/{probe_id}/register` | Calls `discovery_register` (GPU job); stores `registered_classes`; returns `{species_key}`. Later analyze calls treat it as known; archive results are **not** rewritten (the UI shows "registered after export") |
| `GET /api/discovery/probes` | List of probes in this session |

### Robustness Lab (★6) — card `specs/robustness-api.md`
`POST /api/robustness` body `{obs_id, snr_db?: 20|10|5|0, noise_kind?: rain|wind, blur_sigma?: 0|1|2|4, drop?: [modality], remove_location?: bool}`.
- **Cached path first:** `gold/app/robustness_grid.parquet` (precomputed by the ML side for the hero observations over the full grid) → instant answer `{observation: Observation, cached: true}`.
- **Live path:** otherwise enqueue `perturb_and_score` (≤ 5 s) and return `202 {job}`; result via `GET /api/jobs/{job}` → `result_ref` → `GET /api/robustness/results/{id}`.
- Response always includes `baseline` (the stored observation) so the UI can show before → after.
- 404 unknown obs; 422 for values outside the allowed grid (keeps the cache useful).

### Dossier (★5, P2) — card `specs/dossier.md`
`GET /api/dossier/{kind}/{id}?lang=en|ta&format=html|pdf` with `kind` = `observation` | `cluster` | `probe`.
- **Template-first:** Jinja2 template fills only structured fields (evidence gallery URLs, prediction set, deepest confident taxonomic level, ecology flags, map snapshot, activity clock, nearest relatives, priority breakdown, licences of every media shown).
- Optional summary paragraph = the cached Adaption explanation for that item (never generated at request time).
- `format=pdf`: headless Chromium `--print-to-pdf` (A4 from the template's `@page`), called as a subprocess so no Python dependency is added (Playwright is not in the lock file). Media are loaded from `data/media` on disk, so the PDF never depends on the server's own address. Cached in `data/cache/dossier/` by `(kind, id, lang, gold_version, review status)`. Chromium missing → `501 pdf_unavailable` (the HTML prints from the browser). Binary: `OOTY_CHROMIUM` (default `chromium`). Measured on the dev laptop: first PDF 1.1 s, cached 0.01 s.
- Licences: a gold side table `licences.json` (`obs_id → [{media_id, modality, licence, attribution}]`), built from silver media; the dossier lists every media item it shows.
- Tamil: `lang=ta` uses the stored Tamil explanation when present; labels fall back to English with a note until D supplies them (`REQUESTS.md`).

### Ecosystem Pulse (★7, P2) — card `specs/pulse.md`
`GET /api/pulse?site=` → `[{site_id, name, richness_known, unknown_rate, noise_rate, ndsi?, aci?, anthrophony_alerts: [{at, kind: chainsaw|engine|other, obs_id}]}]`.
- Richness/rates: DuckDB over observations per site.
- NDSI / ACI: soundscape indices computed by the backend in gold from soundscape audio (non-ML: NDSI = (B − A)/(B + A) with A = 1–2 kHz, B = 2–8 kHz band energy; ACI per Pieretti et al. on the spectrogram); shown as "supporting indicators".
- Anthrophony alerts: noise observations whose optional ML `noise_class` is `chainsaw`/`engine` (`03 § 2.1`; empty until ML exports it). Newest first.
- Computed once in gold (`backend/ooty_data/gold/pulse.py` → `pulse.json`); NDSI per Kasten et al. 2012 (A = 1–2 kHz, B = 2–8 kHz, mean power spectrum, n_fft 1024, Hann, 50 % overlap); ACI per Pieretti et al. 2011 on the magnitude spectrogram with 5 s steps, **reported per minute** so soundscapes of different length compare. Site values are means over that site's soundscapes; a site with no soundscape omits `ndsi`/`aci`. `?site=` unknown → 404.

### Candidate taxa (★4, P3) — card `specs/candidates.md`
`GET /api/candidates` → audio and image unknown clusters linked when they co-occur at the same sites and hours more than chance (backend: for each pair, overlap of `(site, hour)` sets, Jaccard ≥ 0.3 and ≥ 3 shared site-nights) plus the ML `taxonomy_json` family agreement. Returns `[{id, audio_cluster, image_cluster, shared_site_nights, jaccard, family_agreement?, priority}]`.
- Jaccard is over `(site, hour of day)` sets; shared site-nights over `(site, night)` (a night runs noon to noon). Cluster modality: optional ML `clusters.modality`, else inferred (`03 § 2.1`). Priority: the § P12 formula with `P_bio = min(bio_purity × (1 − artefact_p))` of the pair, cross-modal support = Jaccard, the other components averaged (recurrence and IUCN weight: max). Precomputed in gold → `candidates.json`. On the stub world the hidden audio and image taxa never share sites and hours, so the list is empty there; the logic is unit-tested on a constructed case.

## 5. What the API must never do
- Run model code in a request handler (only the worker does).
- Write to `data/gold/**` or `data/silver/**`.
- Return a species name as the headline of an unfamiliar/ambiguous item (the response shapes already prevent it: `headline_species` is null for those buckets — enforce in the summary builder and test it).
- Leak file-system paths, stack traces or secrets in responses.
