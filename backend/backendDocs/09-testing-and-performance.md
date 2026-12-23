# 09 — Testing and performance

## 1. Layout
```
backend/tests/
  conftest.py              tmp data dirs, fixture gold export (from the stub), TestClient, frozen clock
  pipeline/                test_validate.py, test_names.py, test_dedup.py, test_quality.py, test_events.py,
                           test_gold_joins.py, test_data_health.py, test_organiser_map.py
  contract/                test_ml_boundary.py (03 § 5), test_openapi_snapshot.py, test_fixture_parity.py
  backend/api/                     one file per router + test_errors.py, test_paging.py, test_media_safety.py
  jobs/                    test_queue.py, test_sse.py, test_timeouts.py
  media/                   test_spectrogram_golden.py, test_isolation.py, test_images.py
  perf/                    test_latency.py (marked `perf`, not in the default run)
  data/                    tiny wav/jpg/png/csv fixtures (< 2 MB total, committed)
```
Rules: no network (a `socket` guard fixture fails any test that opens a connection), deterministic (seed 2026, frozen clock), each test < 2 s except `perf`. Command: `make test` (= `pytest -q -m "not perf"`).

## 2. What must be tested
| Area | Tests |
|---|---|
| Schemas | Every silver/gold table validates with pandera; a broken fixture row lands in quarantine with the right rule |
| Name matching | Typos, synonyms, common names, trap-list species; cache-only offline mode |
| De-dup | Exact, pHash (identical image re-encoded at quality 70 is caught; different frames are not), audio fingerprint (same clip with 0.5 s offset is caught), cross-split duplicate raises |
| Quality | Known SNR test signals (tone + noise at 0/10/20 dB give monotonic `snr_db`); a blurred image has lower `blur` |
| Events | Window boundaries, burst gap, undated media |
| Organiser intake | The example `organiser_map.yaml` maps a synthetic organiser folder; group split never puts one site in both parts; sealed unknowns never in `organiser_adapt` |
| ML boundary | `03` § 5 with the stub (and real when installed); export validation rejects a wrong split hash, a missing file and an out-of-range probability |
| API contract | `/openapi.json` matches the committed snapshot (`backend/tests/contract/openapi.json`); any diff fails until the snapshot and `../../frontend/frontendDocs/04` are updated together |
| Fixture parity | Each JSON fixture in `frontend/web/src/mocks/fixtures/` validates against the Pydantic models, so mocks and API cannot drift |
| Endpoints | Filters, sort, keyset paging (no duplicates or gaps across pages), 404/422 shapes, ETag/304, review overlay, `headline_species` is null for unfamiliar and ambiguous |
| Product rules | No response for an unfamiliar item contains a species in `headline_species`; ecology flags never change `bucket` |
| Media safety | `/media/../../.env`, encoded `%2e%2e`, symlinks and dotfiles → 404 |
| Uploads | Wrong magic bytes 415, too long 422, too big 413, decompression bomb 422 |
| Jobs and SSE | Order of stages, replay with `Last-Event-ID`, keep-alive, cancel, timeout, queue full 429, worker survives an exception |
| Spectrogram golden | 1 kHz and 4 kHz tones land on the expected rows ±1 px; width = 100 px/s; height 256 |
| Isolation | Mask of ones returns the original (correlation > 0.99); mask of zeros returns near-silence |
| Read-only gold | `backend/tests/api/test_gold_readonly.py`: gold made read-only on disk (a stronger check than patching `open`: DuckDB's own file I/O is covered too), every read and write endpoint plus a robustness job exercised, then every file under `data/gold/` compared by sha256 |
| End-to-end rehearsal | `backend/tests/pipeline/test_rehearsal.py`: synthetic bronze (manifests, real WAV/JPEG files, a messy GBIF TSV, DEM, IUCN, `splits.yaml`) → silver (incl. `context`) → rehearsal export → gold → API: registry, sites, nearby, Data Health numbers, a paired audio + image observation, the ecology record and a Robustness run checked against hand-computed values |
| Gold refinements | `backend/tests/pipeline/test_refine.py`: box coverage formula, blockwise cosine pairs equal brute force, embedding de-dup keep order and cross-split report |
| Mixed-row Parquet | Rows with different keys (audio + image quality) keep every column (`backend/ooty_data/io.py` writes the union of keys; pyarrow alone keeps only the first row's) |

## 3. Performance targets (demo laptop, gold mode, warm)
| Operation | Target (p95) |
|---|---|
| `GET /api/observations` (100k rows, any filter) | ≤ 100 ms fixtures · ≤ 300 ms gold (cold) · ≤ 100 ms gold (warm) |
| `GET /api/observations/{id}` | ≤ 40 ms |
| `GET /api/map` (20k points) | ≤ 30 ms cached, ≤ 1.2 MB gzip |
| `GET /api/overview`, `/api/clusters` | ≤ 80 ms |
| Spectrogram render, 60 s clip | ≤ 1 s |
| `POST /api/analyze` → `done`, 30 s clip (real models) | ≤ 30 s; first stage event ≤ 500 ms |
| Robustness cached / live | ≤ 50 ms / ≤ 5 s |
| Discovery train + scan | ≤ 20 s |
| API startup to `models_ready` | ≤ 90 s |
| Gold build (5k audio + 3k images) | ≤ 15 min |

Measure with `pytest -m perf` (uses `time.perf_counter`, 50 runs, reports p50/p95) on a gold export of the target size generated by the stub (`python -m ooty_models_stub export --n-obs 100000`). Record results in `progress.md` at checkpoints.

**Measured 2026-12-20 on the dev laptop** (`backend/tests/perf/test_latency.py`, stub data, warm unless marked). A native 100k stub build needs ~4.4 GB RAM (20k: 885 MB peak), so the test builds 20k observations without media and scales `observations.parquet` to 100k rows in DuckDB for the list target:

| Operation | Measured | Target |
|---|---|---|
| `GET /api/observations`, 100k rows, 8 filter/sort presets, page 1 and 2 | worst p95 23.6 ms, worst cold 26.6 ms | ≤ 100 ms warm, ≤ 300 ms cold |
| `GET /api/observations/{id}` | p95 25.9 ms | ≤ 40 ms |
| `GET /api/map`, 40k points (20k obs + 20k background) | p95 8.2 ms (cold 96 ms), 0.34 MB gzip | ≤ 30 ms, ≤ 1.2 MB |
| `GET /api/overview` · `/api/clusters` | p95 22.9 · 5.6 ms | ≤ 80 ms |

The map met its target only after caching the encoded body per gold version (`backend/api/http.py::respond_cached`); before that, re-encoding and hashing 40k points took 98 ms p95. **Event-size build with media, measured 2026-12-20** (stub export, 6,500 observations from 7,947 media files: 5 s audio clips and camera frames; 4 render workers; files on disk, not tmpfs):

| Step | Measured | Target |
|---|---|---|
| Stub export (writes 1.8 GB of WAV/JPEG + silver + ML export) | 72 s, peak 477 MB RAM | — |
| `ooty_data gold` with media rendering (spectrograms, clips, images, thumbnails) | 263 s (4.4 min), peak 543 MB RAM; 20,446 media files, 686 MB; app tables 4.3 MB | ≤ 15 min |
| API on that gold: start-up to ready · list · detail · map (p95, warm) | 0.6 s · 6.7 ms · 6.7 ms · 1.7 ms | — · ≤ 100 · ≤ 40 · ≤ 30 ms |

Real recordings longer than 5 s render proportionally slower (spectrogram width and clip length scale with duration). Not yet measured: analyze on real models.
