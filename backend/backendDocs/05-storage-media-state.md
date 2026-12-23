# 05 — Storage, media and app state

## 1. DuckDB over gold (read-only)
`GoldStore` opens one in-memory DuckDB database per gold version and defines views; it never writes Parquet.

```sql
-- backend/api/store/gold_views.sql   ({gold} is replaced with the absolute path of data/gold/app)
CREATE VIEW observations          AS SELECT * FROM read_parquet('{gold}/observations.parquet');
CREATE VIEW clusters              AS SELECT * FROM read_parquet('{gold}/clusters.parquet');
CREATE VIEW cluster_members       AS SELECT * FROM read_parquet('{gold}/cluster_members.parquet');
CREATE VIEW map_points            AS SELECT * FROM read_parquet('{gold}/map.parquet');
CREATE VIEW soundscapes           AS SELECT * FROM read_parquet('{gold}/soundscapes.parquet');
CREATE VIEW soundscape_detections AS SELECT * FROM read_parquet('{gold}/soundscape_detections.parquet');
CREATE VIEW inbox_base            AS SELECT * FROM read_parquet('{gold}/inbox.parquet');
CREATE VIEW species               AS SELECT * FROM read_parquet('{gold}/species.parquet');
CREATE VIEW sites                 AS SELECT * FROM read_parquet('{gold}/sites.parquet');
CREATE VIEW robustness_grid       AS SELECT * FROM read_parquet('{gold}/robustness_grid.parquet');  -- optional
```
- Connection settings: `threads = 4`, `memory_limit = '2GB'` (leave RAM for the models), one cursor per request from a small pool (`duckdb.connect().cursor()`).
- Hot columns (`bucket, site_id, recorded_at, priority_score, p, cluster_id`) stay flat (not JSON) so filters are cheap; the gold builder sorts `observations.parquet` by `recorded_at` and writes row groups of 10k.
- Parameters are always bound (`?`), never string-formatted — the only formatted value is `{gold}`, set at startup from config.
- JSON files (`trends.json`, `data_health.json`, `metrics.json`) are loaded once per gold version into memory.

## 2. SQLite app state (`data/app_state.sqlite`)
Everything a user changes during the demo. WAL mode, `foreign_keys = ON`, one writer (the API process). Migrations are plain SQL files in `backend/api/migrations/` applied in order at startup; the applied version lives in `PRAGMA user_version`.

```sql
-- backend/api/migrations/001_init.sql
CREATE TABLE inbox_status (
  item_id     TEXT PRIMARY KEY,                  -- inbox item id (obs_… or clu_… or man_…)
  status      TEXT NOT NULL CHECK (status IN ('new','investigating','confirmed_known','candidate_new','artefact')),
  note        TEXT CHECK (length(note) <= 2000),
  updated_by  TEXT,                              -- display name typed in the UI, optional
  updated_at  TEXT NOT NULL                      -- ISO 8601 IST
);
CREATE TABLE manual_items (                      -- lasso-created clusters (P2)
  item_id TEXT PRIMARY KEY, title TEXT NOT NULL, note TEXT, obs_ids TEXT NOT NULL,  -- JSON array
  created_at TEXT NOT NULL
);
CREATE TABLE feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  obs_id TEXT NOT NULL, action TEXT NOT NULL CHECK (action IN ('confirm','relabel','noise')),
  species_key TEXT, created_at TEXT NOT NULL, used_in_retrain TEXT          -- job id once consumed
);
CREATE TABLE probes (
  probe_id TEXT PRIMARY KEY, name TEXT NOT NULL, positives TEXT NOT NULL, negatives TEXT NOT NULL,
  threshold REAL, val_auc REAL, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE probe_detections (
  probe_id TEXT NOT NULL REFERENCES probes(probe_id), obs_id TEXT NOT NULL, score REAL NOT NULL,
  PRIMARY KEY (probe_id, obs_id)
);
CREATE TABLE registered_classes (
  species_key TEXT PRIMARY KEY, probe_id TEXT NOT NULL REFERENCES probes(probe_id),
  display_name TEXT NOT NULL, registered_at TEXT NOT NULL
);
CREATE TABLE jobs (
  job_id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL,
  params TEXT NOT NULL, result_ref TEXT, error TEXT,
  created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT
);
CREATE TABLE job_events (
  job_id TEXT NOT NULL REFERENCES jobs(job_id), seq INTEGER NOT NULL, event TEXT NOT NULL,  -- AnalyzeEvent JSON
  PRIMARY KEY (job_id, seq)
);
CREATE TABLE live_observations (                 -- results of analyze / robustness jobs
  obs_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL   -- Observation JSON
);
```
- Live analysis results get IDs `obs_live_<n>` and are served by `/api/observations/{id}` from `live_observations` (checked after gold).
- **Keyed by stable IDs** (`03` § 2.2), so status and notes survive a gold rebuild.
- Reset for rehearsals: `python -m api.state reset --keep-jobs=false` (asks for confirmation; never runs automatically).

## 3. Media (backend renders everything the UI shows)
Layout:
```
data/media/
  spec/<media_id>_<hash8>.webp          full spectrogram of a clip
  spec_mini/<media_id>_<hash8>.webp     160×48 thumbnail for feed rows
  tiles/<soundscape_id>/<t0>_<hash8>.webp   10 s soundscape tiles
  clip/<media_id>_<hash8>.ogg|mp3       playable audio (Opus 64 kbps, or MP3 if Opus fails)
  iso/<obs_id>_<hash8>.ogg              isolated call (mask inverted)
  img/<media_id>_<hash8>.jpg            display image (long side ≤ 1600 px, quality 85)
  thumb/<media_id>_<hash8>.webp         320 px long side
  heat/<obs_id>_<hash8>.png             heatmap overlay (from ML heatmaps/, recoloured, alpha)
  ref/<media_id>_<hash8>.*              reference clips and photos
```
`<hash8>` = first 8 hex chars of the source sha256 + render-settings hash → URLs are immutable and cache forever. Rendering is idempotent: existing files are skipped.

### 3.1 Spectrograms (must match `../../frontend/frontendDocs/04-data-contract.md` § 4 exactly)
| Setting | Value |
|---|---|
| Resample | 32 kHz mono |
| STFT | `n_fft = 1024`, `hop = 320` (= 100 frames/s), Hann |
| Mel | 128 bands, **HTK** formula, `f_min = 50`, `f_max = 16000` |
| Scale | power → dB, `ref = max`, clip to [−80, 0] dB |
| Image | width = `duration_s × 100` px, height **256** px (mel bins resized, low frequencies at the bottom), colormap **magma**, WebP quality 80 |
| `spec_meta` | `{px_per_s: 100, height_px: 256, f_min: 50, f_max: 16000, scale: 'mel_htk', colormap: 'magma'}` written with every audio object |

Overlay maths the frontend relies on: `x = t·100`; `y = 256·(1 − (mel(f) − mel(50)) / (mel(16000) − mel(50)))` with HTK `mel(f) = 2595·log10(1 + f/700)`. A golden-file test (`09`) renders a 1 kHz + 4 kHz test tone and checks the two lines land on the expected rows ±1 px.

### 3.2 Soundscape tiles
Long recordings are cut into 10 s tiles with the same settings (no overlap); each tile listed in `Soundscape.tiles` with `t0, t1, url`. The 30 demo soundscapes are rendered in full; others on demand (first request renders, ≤ 300 ms per tile).

### 3.3 Images
EXIF orientation applied, EXIF stripped (removes GPS of organiser photos from public files), resized as above. Boxes are kept in **original pixel coordinates** and `width/height` in the response refer to the original, so the UI scales them. Frames that contain a `person` box are **never** rendered to media; their observation shows a placeholder and the item is excluded from demo views.

### 3.4 Isolated audio (from ML masks)
1. Load `gold/ml/masks/<obs_id>.npz` (mask on the STFT grid of § 3.1, values 0–1).
2. STFT of the original clip with the same settings → multiply magnitudes by the mask, keep the original phase → inverse STFT.
3. Normalise to −16 LUFS (fallback: peak −1 dBFS), encode Opus. Store as `iso/…`; set `AudioEvidence.isolated_url`.
The mask itself is ML output; inversion and encoding are backend work.

### 3.5 Limits
Max media folder size for the demo: 15 GB (checked by `make health`). Single clip render ≤ 2 s, spectrogram of a 60 s clip ≤ 1 s, thumbnail ≤ 50 ms.

## 4. The rule
`data/bronze` and `data/silver` are written only by `ooty_data`; `data/gold/ml` only by `ooty_models`; `data/gold/app` and `data/media` only by `ooty_data gold`; `data/app_state.sqlite` and `data/uploads` only by the API. A test (`09`) asserts the API process opens gold files read-only.
