# 07 — Snapshot fallback and demo mode

## 1. Why
If the backend, the GPU or the laptop fails on stage, the dashboard must still work. The snapshot is a **static copy of every GET response plus the media**, served by the built SPA with no Python at all. Card `specs/snapshot.md`; frontend side `../../frontend/frontendDocs/specs/snapshot.md`.

## 2. `python -m api.export_snapshot`
```
python -m api.export_snapshot --out frontend/web/public/snapshot [--media subset|all] [--max-obs 2000]
```
1. Starts the app in-process (TestClient) in `gold` mode with the stub models (no GPU needed).
2. Fetches, in this order, and writes each response to `<out>/<path>.json`, where `<path>` is the API path **without** `/api/` and the query keys are sorted and encoded as `__k=v` (e.g. `observations__bucket=unfamiliar__sort=priority.json`, `observations/obs_000123.json`). That way the frontend's snapshot build only swaps the `/api/` prefix for `/snapshot/`. Observation pages use snapshot-local cursors `s2`, `s3` (real cursors are base64url and may contain `__`); the UI sends `next_cursor` back unchanged, so it asks for exactly the right file. Every `/media/…` URL in the JSON and in the dossier HTML is rewritten to `/snapshot/media/…`:
   - `/api/health` (rewritten to `mode: "snapshot"`, `models_ready: false`)
   - `/api/overview`, `/api/trends`, `/api/data-health`, `/api/metrics`, `/api/map`, `/api/clusters`, `/api/inbox`, `/api/soundscapes`, `/api/pulse`, `/api/candidates` (if enabled)
   - `/api/ghost` when the Ghost Population results exist; before `python -m ooty_ghost run` + `evaluate` it answers 404, which is recorded in the manifest as `absent` (the page shows the same "not run yet" state offline), not as an error
   - `/api/observations` for each **preset filter** the UI offers (all, each bucket, each modality, conflict, sort by priority) — first 3 pages each
   - `/api/observations/{id}` for: every inbox item, every cluster exemplar, every hero observation (`backend/config/demo.yaml`), the top 200 by priority, up to `--max-obs`
   - `/api/clusters/{id}` and `/api/soundscapes/{id}` for all
   - `/api/discovery/probes` and `/api/discovery/probes/{id}` for every probe in app state (run the rehearsed probe before exporting). The Robustness Lab is a POST, so it is not in the snapshot: the UI's what-if uses browser maths offline.
   - `/api/dossier/observation/{id}` (HTML) for hero observations and `/api/dossier/cluster/{id}` for every cluster; `--pdf` also pre-renders hero PDFs (needs Chromium).
3. Copies every `/media/...` URL referenced in those responses into `<out>/media/` (`--media subset`) or the whole media folder (`all`).
4. Writes `<out>/manifest.json`: `{built_at, gold_version, store, git_commit, files, bytes, endpoints: [...], media_files, missing: [...], errors: [...], absent: [...]}`. `frontend/web/public/snapshot/` is git-ignored (it holds dataset media that must not be re-hosted).
5. **Fails** (exit 1) if any referenced media file is missing, if total size > 2 GB, or if any request does not return 200. `--mode fixtures` builds a snapshot from fixtures for frontend work; measured: 100 fixture observations → 524 files, 16 MB, 27 s.

POST/PATCH/SSE endpoints don't exist in the snapshot: the UI shows the live-analysis and feedback actions as "available in live mode" (the frontend reads `health.mode`).

## 3. Checks before H19
- The live app offline: `10` § 6 (`make offline-check`, then the Wi-Fi off). For the static copy: `make snapshot` (the frontend's `build:snapshot` does not exist yet) → click every route (`../../frontend/frontendDocs/07-qa-checklist.md`).
- Wi-Fi off, Bluetooth off: same test.
- Copy `frontend/web/dist` (with the snapshot) to a USB stick and a second laptop; open with any static server (`python -m http.server -d dist`).

## 4. Demo mode (`backend/config/demo.yaml`)
```yaml
hero_observations: [obs_000123, obs_000456, obs_000789]   # chosen together at H17
rehearsed_probe:
  name: "Unknown cluster clu_007"
  positive_ids: [obs_001001, obs_001002, obs_001003, obs_001004]
robustness_grid:                     # precomputed by ML for hero observations
  snr_db: [20, 10, 5, 0]
  blur_sigma: [0, 1, 2, 4]
  drop: [[], [image], [audio]]
warm_on_start: true
retrain_enabled: false               # no background retrain during the live demo
upload_samples: [data/demo/frog_call.wav, data/demo/blurry_trap.jpg, data/demo/rain_only.wav]
```
- On start with `OOTY_DEMO=1` (`backend/api/demo.py`), a background thread waits for the models to be warm, then:
  1. checks: gold data (fixtures → warn), gold manifest, media folder size, models (stub → warn, not ready after 120 s → fail), each hero exists **and every media file it references is on disk**, **measured numbers** (every model card on Trust has a `make eval` run record that was clean and whose model code and config are unchanged in what is served; fixtures → warn), **trained heads** (`head.npz` in the photo and audio `work` folders), **Ghost results**, Chromium for PDFs, the snapshot (`paths.snapshot`, default `frontend/web/public/snapshot`) was built from this gold version, upload samples exist, background retrain off;
  2. pre-runs the rehearsed probe once through the GPU queue (fails if it has < 3 positives or unknown ids);
  3. pre-computes **one-axis-at-a-time robustness sweeps** for each hero from `robustness_grid` (baseline, each SNR, each non-zero blur, each drop: 1 + 4 + 3 + 2 = 10 requests per hero with the grid above). Any robustness result is cached in SQLite under `sha1(gold_version + normalised request)` (migration `002`), so these clicks answer from the cache with `cached: true` (tested < 50 ms); combinations that were not swept run live (≤ 5 s). The ML side need not export a grid file;
  4. prints a ✔ / ! / ✘ checklist to the console and writes `data/cache/demo_ready.json`. Any ✘ means NOT READY.
  Demo jobs never crowd out a user: when the queue is full the prep waits.
- `demo.yaml`'s `retrain_enabled` overrides `backend/config/api.yaml` in demo mode.
- `python -m api.demo [--models real]` runs the same checklist in-process and exits 1 on any ✘: `make health` (configured models) and `make demo-check` (real models).
- The demo laptop runs: `make demo` (API in gold mode + built SPA on one port) — see `10`.
