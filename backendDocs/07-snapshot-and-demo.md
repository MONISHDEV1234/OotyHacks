# 07 — Snapshot fallback and demo mode

## 1. Why
If the backend, the GPU or the laptop fails on stage, the dashboard must still work. The snapshot is a **static copy of every GET response plus the media**, served by the built SPA with no Python at all. Card `specs/snapshot.md`; frontend side `../frontendDocs/specs/snapshot.md`.

## 2. `python -m api.export_snapshot`
```
python -m api.export_snapshot --out web/public/snapshot [--media subset|all] [--max-obs 2000]
```
1. Starts the app in-process (TestClient) in `gold` mode with the stub models (no GPU needed).
2. Fetches, in this order, and writes each response to `<out>/<path>.json` (query strings encoded as `__k=v` in the file name, e.g. `api/observations__bucket=unfamiliar__sort=priority.json`):
   - `/api/health` (rewritten to `mode: "snapshot"`, `models_ready: false`)
   - `/api/overview`, `/api/trends`, `/api/data-health`, `/api/metrics`, `/api/map`, `/api/clusters`, `/api/inbox`, `/api/soundscapes`, `/api/pulse`, `/api/candidates` (if enabled)
   - `/api/observations` for each **preset filter** the UI offers (all, each bucket, each modality, conflict, sort by priority) — first 3 pages each
   - `/api/observations/{id}` for: every inbox item, every cluster exemplar, every hero observation (`config/demo.yaml`), the top 200 by priority, up to `--max-obs`
   - `/api/clusters/{id}` and `/api/soundscapes/{id}` for all
   - `/api/discovery/probes/{id}` for the rehearsed probe(s), `/api/robustness` cached grid for hero observations
   - `/api/dossier/...?format=html` for hero items (PDFs pre-rendered too)
3. Copies every `/media/...` URL referenced in those responses into `<out>/media/` (`--media subset`) or the whole media folder (`all`).
4. Writes `<out>/manifest.json`: `{built_at, gold_version, git_commit, files, bytes, endpoints: [...], missing: [...]}`.
5. **Fails** if any referenced media file is missing, if total size > 2 GB, or if any response fails validation.

POST/PATCH/SSE endpoints don't exist in the snapshot: the UI shows the live-analysis and feedback actions as "available in live mode" (the frontend reads `health.mode`).

## 3. Checks before H19
- `make snapshot` then `pnpm build && pnpm preview` with the API stopped → click every route (`../frontendDocs/07-qa-checklist.md`).
- Wi-Fi off, Bluetooth off: same test.
- Copy `web/dist` (with the snapshot) to a USB stick and a second laptop; open with any static server (`python -m http.server -d dist`).

## 4. Demo mode (`config/demo.yaml`)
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
- On start with `OOTY_DEMO=1`: warm models, pre-render hero media, pre-run the rehearsed probe once (so the live click is fast and cached), check the robustness grid exists, and print a ready checklist to the console.
- The demo laptop runs: `make demo` (API in gold mode + built SPA on one port) — see `10`.
