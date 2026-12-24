# 02 — Data pipeline (silver and gold, non-ML)

Input: bronze files + manifests from `../../docs/dataExtraction/` (and organiser data via E12). Output: typed silver tables that ML reads, and gold app tables the API serves. **Every step is a function `run(cfg) -> StepResult`, re-runnable, deterministic (seed 2026), logged to `data/logs/<step>.jsonl`, and listed in the run record.**

CLI (extends the extractor CLI from `../../docs/dataExtraction/08`):
```
python -m ooty_data silver [--only validate,names,dedup,quality,events] [--online] [--reference <parquet>] [--no-verify-hash]
python -m ooty_data gold   [--split-hash H] [--no-render] [--workers N]
python -m ooty_data organiser --stage copy --path <usb dir>
python -m ooty_data organiser --stage inventory|profile|verify
python -m ooty_data organiser --stage map [--map backend/config/organiser_map.yaml]
python -m ooty_data organiser --stage split --split zero_shot|adapt [--frac 0.25] [--group location_id] [--sealed names.txt]
```

## 1. Silver tables and schemas
Defined once in `backend/ooty_data/silver/schemas.py` as pandera `DataFrameModel`s; written as Parquet under `data/silver/`.

### `media.parquet` — one row per audio or image file
| Column | Type | Rule |
|---|---|---|
| media_id | str | `aud_…` / `img_…`, stable (hash of source + item_id) |
| source | str | `birdclef`, `animalclap`, `insectset`, `esc50`, `wcs`, `swg`, `small_animals`, `inat`, `smartwilds`, `organiser` |
| item_id | str | Source's own ID |
| modality | str | `audio` \| `image` |
| path | str | Relative to repo root, exists |
| sha256 | str | 64 hex |
| bytes | int | > 0 |
| duration_s, sample_rate, channels | float, int, int | Audio only; duration > 0 |
| width, height, is_greyscale | int, int, bool | Image only |
| recorded_at | timestamp (tz) | Nullable; parsed to IST |
| site_id, device_id | str | Nullable; organiser/WCS location, recorder or camera |
| lat, lon | float | Nullable; in range |
| label_raw | str | Nullable; exactly as in the source |
| species_key | str | Nullable; after name matching |
| label_level | str | `species` \| `genus` \| `family` \| `none` |
| role, split, group_id | str | From the frozen split plan (`../../docs/dataExtraction/04`) |
| licence, attribution | str | Required |
| dup_of | str | Nullable; media_id of the kept copy |
| missing_fields | list[str] | Explicit list of null required-for-analysis fields |
| quarantined | bool | True if any blocking rule failed (row kept, excluded downstream) |

### `quality.parquet` — signal-quality features (one row per media_id)
| Column | Modality | How (non-ML) |
|---|---|---|
| snr_db | audio | 5 s windows: 90th-percentile frame energy vs 10th percentile, in dB (median over windows) |
| clipping_ratio | audio | Share of samples with \|x\| ≥ 0.999 |
| rain_energy | audio | Mean band energy 1–8 kHz with low spectral flatness variance, normalised 0–1 against the ESC-50 rain clips |
| wind_energy | audio | Mean energy < 300 Hz relative to total, normalised 0–1 against ESC-50 wind clips |
| spectral_flatness | audio | librosa mean |
| blur | image | Variance of Laplacian on greyscale, mapped to 0–1 (1 = sharp) with the 5th/95th percentile of WCS frames |
| brightness | image | Mean luminance 0–1 |
| ir | image | Mean absolute channel difference < 3 (greyscale/IR) |
| q_audio, q_image | both | **Data-quality score q_m in [0,1]** used by fusion: audio `clip((snr_db − 0)/20, 0, 1)·(1 − clipping_ratio)`; image `blur·brightness_ok` where `brightness_ok = 1 − |brightness − 0.5|` (0.5 for black or white frames, 1 for mid-grey). Box coverage is added in gold once the detector's boxes exist (§ 4) |

Formulas are **defaults**; C may tune them, but they stay deterministic and documented here.

### `events.parquet` — site × time windows (the multimodal join, F1)
| Column | Rule |
|---|---|
| event_id | `ev_<site>_<YYYYMMDDHHmm>` |
| site_id, window_start, window_end | 10-minute windows (configurable `events.window_min`) |
| media_ids | list of media in the window |
| modalities_present | subset of `audio`, `image`, `tabular` |
| image_sequences | list of sequences: frames from the same camera with gaps ≤ **10 s** (Blueprint § 8). F1 says "< 3 s": **team picks one at H0**, set in `backend/config/api.yaml → events.burst_gap_s` |

An **observation** (what the dashboard shows) = one audio window with detections, or one image sequence, or a pairing of both inside one event when the ML side fuses them. The observation ID scheme is fixed in `03` § 2.

### `name_xwalk.parquet` — name matching
`source, source_name, source_common, matched_name, canonical_name, usage_key, accepted_key, rank, status, match_type, confidence, class, order, family, genus, flagged, decision, reviewer, note, display_name`.

### `registry.parquet` — the regional species registry
`accepted_key, display_name, scientific, class, family, genus, gbif_key, gbif_records_box, elev_min_m, elev_max_m (DEM, uncertainty ≤ 1 km only), elev_n, month_records (12 ints: GBIF records per month; the month prior needs counts, not bools), iucn_code, endemic_wg (bool), in_training (bool), source (media | gbif)`. Built by the `context` step (§ 2.5).

### `sites.parquet`, `nearby.parquet`, `soundscapes.parquet` — context for gold (§ 2.5)
- `sites`: `id, name, lat, lon, elevation_m` — median coordinates of the site's media, elevation from the DEM.
- `nearby`: `species_key, site_id, records` — GBIF records of the species within 5 km.
- `soundscapes`: `soundscape_media_id, site_id, start, duration_s, path` — long recordings for the soundscape view.

### `quarantine.parquet`
`table, row_key, rule, value, detail, at` — every rejected row with its reason. Never silently dropped.

## 2. Silver steps

### 2.1 `validate` (card `specs/silver-validate.md`)
- Input: bronze manifests (`data/manifests/*.parquet`) + organiser inventory.
- Blocking rules (→ `quarantined = true` + quarantine row): file missing; sha256 mismatch; audio not decodable or duration ≤ 0; image not decodable; licence or attribution missing.
- Non-blocking rules (→ `missing_fields`): no timestamp, no coordinates, no site, no label.
- Normalise: timestamps to IST ISO; lat/lon floats; labels stripped; `modality` inferred from content (magic bytes), not extension.
- Output: `media.parquet` (without species_key, dup_of), `quarantine.parquet`.

### 2.2 `names` (card `specs/name-matching.md`)
Reuses the algorithm in `../../docs/dataExtraction/04-names-and-splits.md` § 1 (GBIF match, flags, trap list) and adds:
- **Typos before GBIF:** rapidfuzz `token_sort_ratio ≥ 92` against the registry's scientific and common names; matches ≥ 92 are proposed with `match_type = FUZZY_LOCAL` and flagged.
- **Common names:** map common → scientific through the organiser's species reference table first (it is the authority for their data), then eBird/IUCN names.
- Cache every GBIF call (`data/bronze/names/match/`); ≤ 3 requests/s; offline mode uses the cache only.
- Output: `name_xwalk.parquet`; fills `media.species_key`, `label_level`.

### 2.3 `dedup` (card `specs/dedup.md`)
| Level | Method | Threshold | Action |
|---|---|---|---|
| Exact | sha256 | equal | Keep the first by (role priority, source, item_id); others `dup_of` |
| Image near-dup | pHash (imagehash, 64-bit) | Hamming ≤ 4 within the same species or unlabelled | Same |
| Audio near-dup | Fingerprint: 8 kHz mono, 32-band log spectrum, binarised 2-D difference → 64-bit hash per 5 s window (0.5 s hop); candidates found through equal 16-bit chunks | ≥ 80 % of the shorter clip's windows have a counterpart within Hamming distance 6 (exact-hash Jaccard was too strict: one flipped bit broke matches) | Same |
| Embedding near-dup | Cosine > 0.98 on ML embeddings | — | **Applied in gold** after ML exports (§ 4) |
| Cross-split | Any duplicate pair spanning train and test | — | Reported as an error to A (split owner); never auto-fixed |
- Tabular rows: duplicates by declared key or by all columns.

### 2.4 `quality` (card `specs/quality-features.md`)
Computes `quality.parquet` as defined in § 1. Vectorised, multiprocessing over files (`OOTY_WORKERS`). Runs in < 10 min for 5k audio + 3k images on the laptop CPU.

### 2.5 `context` (card `specs/gold-joins.md`) — `backend/ooty_data/silver/context.py`
Builds the reference tables gold joins, from A's bronze (`../../docs/dataExtraction/sources/D3`, `D6`, `D7`). Every input is optional: a missing one leaves its columns empty and shows up in Data Health, never an invented value.

| Table | Rule |
|---|---|
| `registry` | Species = every `species_key` in silver media, plus GBIF-only species in the box (Animalia; Mammalia/Amphibia/Reptilia/Insecta/Aves; ≥ 5 records) as `gbif_<key>` with `source = gbif`. Display name: organiser reference → existing registry → most common raw label → scientific. Taxonomy = most common class/family/genus of the GBIF records. Elevation range = DEM elevation of records with uncertainty ≤ 1 km: 5th–95th percentile when ≥ 20 records, else min–max (`elev_n` = how many). IUCN code from `bronze/iucn/categories.parquet` (or per-key JSON), missing → `NE`. `endemic_wg` from `backend/config/splits.yaml` `endemics`. `in_training` = any media with role `known` and split `train` |
| `sites` | Media with a `site_id` and coordinates: median lat/lon. Media with coordinates but no site get a **grid site** `grid_<lat>_<lon>` (0.01°, ≈ 1 km). Elevation = exact DEM cell (0.001°) or the nearest DEM point within 1 km; sites without either go to `data/review/sites_without_elevation.json` (A runs the DEM step for them). Media that can't be placed are counted (`unplaceable_media`); gold drops their results and records how many |
| `nearby` | Bounding box, then haversine ≤ 5 km, in DuckDB over the GBIF CSV |
| `soundscapes` | Audio with role `soundscape_demo`, or organiser audio ≥ 120 s, with a site and a start time |

GBIF is read once as text (`read_csv(delim='\t', quote='', all_varchar=true)`) and typed with `TRY_CAST`, so the messy rows are counted, not crashed on: missing species key, event date, uncertainty, month; bad coordinates; exact duplicates (same species, coordinates, date, recorder). These counts feed the GBIF card on Data Health. If no registry existed when `names` ran, `names` is re-run once against the new registry.

### 2.6 `events` (card `specs/event-builder.md`)
Builds `events.parquet`: groups media by `site_id` (fallback `device_id`, then `source`) and window; builds image sequences by camera and gap; records `modalities_present`. Media with no timestamp go to a single `ev_<site>_undated` event and are listed in Data Health.

## 3. Organiser data (12:00) — runtime path (card `specs/organiser-intake.md`)
Plan and timing: `../../docs/dataExtraction/sources/O1-organiser-data.md`. Backend specifics:
1. `--stage copy`: copy to `data/bronze/organiser/<YYYYMMDD-HHMM>/`, chmod read-only, manifest with hashes.
2. `--stage inventory`: file types by magic bytes, counts and sizes by category → `data/review/organiser_inventory.md` and `/api/overview.intake`.
3. `--stage profile`: per table: columns, inferred types, missing %, duplicates, candidate keys, columns that look like species / time / lat / lon / site / elevation; per audio/image folder: sample rates, durations, sizes, EXIF times → `data/review/organiser_profile.md`.
4. `--stage map`: apply `backend/config/organiser_map.yaml` (example below) → bronze manifest rows for every file and table row.
5. Silver: `python -m ooty_data silver --reference data/silver/organiser_reference.parquet` (all manifests, organiser rows included; the organiser's species table is the name authority for their data). `--stage verify` re-hashes the raw copy to prove it is unchanged.
6. **Splits for organiser data** (DATA_FETCH B1/B2): `--split zero_shot` marks everything `organiser_test` for the zero-shot run; `--split adapt --frac 0.25 --group location_id` (the manifest's site column) marks ~25 % of groups `organiser_adapt` and the rest `organiser_test`, grouped (never random files). Species the team marks unknown (`--sealed`, one name per line) never enter `organiser_adapt`; the split hash and any group found in both splits are written to `data/review/organiser_split.json`.
7. Every stage updates `data/review/intake_stages.json` (stage, status, seconds; failed stages keep their error); the API serves it as `data_health.intake_stages` and `overview.intake`, which the dashboard polls.

```yaml
# backend/config/organiser_map.yaml (copy backend/config/organiser_map.example.yaml; filled at 12:10–12:50 from the profile)
# specs: path_part[i] · csv:<file>:<key col>-><value col> · exif:<tag> · const:<value>
audio:
  - glob: "wildlife_audio/**/*.wav"
    role: organiser
    label_from: path_part[-2]            # folder name = label
    site_from: "csv:metadata.csv:file->site"
    time_from: "csv:metadata.csv:file->timestamp"
noise_audio:
  - glob: "environmental_noise/**/*"
    role: noise
images:
  - glob: "camera_traps/**/*.jpg"
    label_from: "csv:labels.csv:image->species"
    site_from: "exif:camera_id"
    time_from: "exif:DateTimeOriginal"
tables:
  acoustic_features:
    file: "acoustic_features.csv"
    key: recording_id
    join_to: audio                      # recording_id ↔ audio file stem → media_id column in silver/organiser_acoustic_features.parquet
  species_reference:
    file: "species_reference.csv"
    scientific: scientific_name
    common: common_name
  metadata:
    file: "metadata.csv"
    key: site_id
```

## 4. Gold builder
Runs after ML exports exist (`data/gold/ml/`, defined in `03`). Card `specs/gold-joins.md`.

| Step | Input | Output | Notes |
|---|---|---|---|
| `joins` | silver + `gold/ml/results.parquet` | `gold/app/observations.parquet` | One row per observation, nested fields as JSON columns matching `Observation` |
| box coverage → q_image | ML boxes + silver quality | updated `quality` columns in the app table | `coverage = Σ animal box area (pixels) / frame area`, capped 0–1; `q_image = blur·brightness_ok·(0.5 + 0.5·min(coverage/0.05, 1))`. Only when `boxes.parquet` exists (then no animal box = coverage 0). Display and priority only: the ML fusion weights are not recomputed (`backend/ooty_data/gold/refine.py`) |
| embedding de-dup | `gold/ml/emb/*` | dropped observations + `data/review/embedding_duplicates.json` + Data Health count | Mean embedding per media, L2-normalised, cosine > 0.98 within a modality, blockwise; kept item by silver's keep order; an observation is dropped only when **all** its media are duplicates; cross-split pairs → `review/cross_split_duplicates_embedding.json` for A, never auto-fixed |
| unplaceable results | results + silver sites | dropped, count in `manifest.json` (`dropped_unplaceable`) | A result whose first media has no placed site can't be mapped or checked for ecology |
| ecology tables | registry, DEM, GBIF density | `gold/app/ecology.parquet` | Non-ML: elevation range check, month prior from GBIF counts (records in month ÷ max month), nearby records within 5 km (haversine on the GBIF table). **Flags only** |
| priority inputs | ML novelty/cluster/conflict + ecology + IUCN | `priority` JSON per observation and cluster | Formula from docs/research.md § P12 and `../../frontend/frontendDocs/04` `PriorityBreakdown`; recurrence and IUCN parts are computed here, novelty and cross-modal support come from ML |
| media | silver media + ML regions/masks | `data/media/**` | `05` § 3 |
| inbox seed | priorities | `gold/app/inbox.parquet` | Top 50 observations + all clusters ranked by score |
| map, soundscapes, clusters | `gold/ml/*` | `gold/app/*.parquet` | Typed, IDs checked, media URLs filled |
| trends | app tables | `gold/app/trends.json` | DuckDB queries (`04` § trends) |
| data health | manifests, silver, quarantine, xwalk, Adaption report | `gold/app/data_health.json` | Card `specs/data-health.md` |

### Gold app tables (what the API reads)
| File | Grain | Key columns |
|---|---|---|
| `observations.parquet` | observation | `id, site_id, lat, lon, elevation_m, recorded_at, bucket, headline_species_key, p, band, conflict, priority_score, cluster_id, modalities_json, audio_json, image_json, tabular_json, fusion_json, ecology_json, taxonomy_json, priority_json, explanation_json, references_json, thumb_url, mini_spec_url` |
| `clusters.parquet` | cluster | `id, size, sites, nights, recurrence, bio_purity, artefact_p, centroid_x, centroid_y, taxonomy_json, exemplar_ids, hour_histogram, priority_json` |
| `cluster_members.parquet` | (cluster, obs) | `cluster_id, obs_id` |
| `map.parquet` | point | `id, x, y, bucket, cluster, site, hour` (+ `anchors.json`) |
| `soundscapes.parquet` | soundscape | `id, site_id, start, duration_s, clip_url, tiles_json, spec_meta_json` |
| `soundscape_detections.parquet` | detection | `soundscape_id, t0, t1, f0, f1, species_key, bucket, p, obs_id` |
| `inbox.parquet` | item | `id, kind, ref_id, rank, priority_json, title, thumb_url, why` |
| `species.parquet` | species | `key, common, scientific, gbif_key, iucn` |
| `sites.parquet` | site | `id, name, lat, lon, elevation_m` |
| `trends.json`, `data_health.json`, `metrics.json`, `overview_static.json` | — | Shapes = `Trends`, `DataHealth`, `Metrics` in `../../frontend/frontendDocs/04` |

Every gold write is atomic (write `*.tmp`, then rename) and the builder writes `gold/app/manifest.json` (`built_at, git_commit, ml_registry_hash, split_hash, row_counts`). The API reloads when this file changes (`04` § 2).

## 5. Data Health (card `specs/data-health.md`)
Built from: extraction checks (`../../docs/dataExtraction/06`), silver counts (missing %, duplicates by level, quarantined by rule), name flags, ML label-issue counts (cleanlab output, if exported), Adaption Adaptive Data before/after (`data/bronze/adaption/adaptive_report.json`; sent as shares in [0, 1], a report in percent is converted), intake stages. Status per source: `good` all pass · `warning` any WARN · `serious` FAIL with fallback · `critical` FAIL without fallback. Shape: `DataHealth`.

As built (`backend/ooty_data/gold/data_health.py`). The gold build uses it whenever a real silver run exists (`silver_report.json` has `validate`); only stub exports fall back to the stub's mock numbers, and `manifest.json` says which (`data_health: pipeline | stub mock`).

| Field | From |
|---|---|
| `files` | Manifest rows with an audio/image content type for that source |
| `missing_pct` | Empty cells among the 5 analysis fields (time, lat, lon, site, label) ÷ (5 × media), in % |
| `duplicates_removed` | Silver `dup_of` (exact, pHash, fingerprint) + gold embedding duplicates |
| `name_flags` / `label_issues` / `quarantined` | `name_xwalk.flagged` · `gold/ml/label_issues.parquet` (optional, ML) · quarantine rows |
| `status` | `serious` if > 20 % quarantined; `warning` if any quarantine, open name flag, cross-split duplicate or `missing_pct` > 25; else `good`; then the worse of that and A's `data/review/checks.json` (`pass`/`warn`/`fail_fallback`/`fail`) if present |
| GBIF card | The `context` step's table facts: rows, missing cells over 4 fields, exact duplicates, bad coordinates (as quarantined) |
| IUCN card | Registry species with a GBIF key; missing % = share without an IUCN answer (`NE`) |
| DEM card | Sites; missing % = sites without elevation |
