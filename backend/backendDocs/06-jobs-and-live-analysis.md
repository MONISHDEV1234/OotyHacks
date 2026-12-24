# 06 — Jobs, GPU worker and live analysis

## 1. Why a queue
One RTX 5050 (8 GB). Two model calls at once risk out-of-memory and make both slow. So: **exactly one GPU worker thread** owns the `ooty_models` instance, and every GPU task goes through one queue.

## 2. Job model
| Field | Values |
|---|---|
| `kind` | `analyze` · `robustness` · `discovery` (train + scan) · `discovery_register` · `retrain` · `warmup` |
| `status` | `queued` → `running` → `done` \| `error` \| `cancelled` \| `timeout` |
| priority | `analyze` = `robustness` = 0 (interactive, FIFO) < `discovery*` = 1 < `retrain` = 2 (background) |
| timeout | analyze 60 s · robustness 10 s · discovery 30 s · register 10 s · retrain 120 s · warmup 90 s |
| cache | robustness results are stored with `cache_key = sha1(gold_version + normalised request)`; `POST /api/robustness` answers a cached key at once (`cached: true`) instead of queueing a job. A new gold version means new keys |
| queue limit | 5 queued interactive jobs → further submissions get 429 `busy` with `Retry-After: 5` |

Jobs and their events are written to SQLite (`05` § 2) as they happen, so SSE replays and `/api/jobs/{id}` work after a page reload. On startup, jobs left `running` from a crash are marked `error` ("server restarted").

```python
# backend/api/jobs.py (sketch)
class JobRunner:
    def __init__(self, settings):
        self.q = queue.PriorityQueue()
        self.models = load_models(settings)        # ooty_models or ooty_models_stub (03 § 4)
        self.subscribers: dict[str, list[asyncio.Queue]] = {}
        self.thread = threading.Thread(target=self._loop, name="gpu-worker", daemon=True); self.thread.start()

    def submit(self, kind, params) -> str: ...      # validates, persists 'queued', puts (priority, seq, job)
    def _loop(self):
        while True:
            _, _, job = self.q.get()
            if job.cancelled: continue
            self._run_with_timeout(job)              # cooperative: checks deadline/cancel between stages
    def _emit(self, job_id, event):                  # persist to job_events, then fan out to SSE subscribers
        ...                                          # via loop.call_soon_threadsafe(queue.put_nowait, event)
```
- **Timeout/cancel are cooperative:** checked between stages (each `StageEvent` from `analyze`). A stage that hangs past the job deadline + 15 s makes `/api/health` report `gpu_worker: "stuck"`; the runbook (`10`) says restart.
- **CUDA OOM** inside a job → job `error` with "The GPU ran out of memory; try a shorter clip", then `torch.cuda.empty_cache()` is called by the ML side's error handler; the worker keeps running.
- Retrain jobs yield the GPU between steps if an interactive job is waiting (the ML side's `retrain_heads` accepts a `should_yield` callback — add it to `03` if the ML owner agrees; until then retrain is disabled during the live demo).

## 3. Upload validation (`POST /api/analyze`)
| Check | Rule | Error |
|---|---|---|
| Size | ≤ 25 MB request (`Content-Length` and streamed count) | 413 |
| Type | Magic bytes: RIFF/WAVE, OggS, fLaC, ID3/MPEG frame sync; JPEG FFD8, PNG 89504E47. Extension ignored | 415 |
| Audio duration | Decode header with soundfile (or ffprobe for mp3): ≤ 60 s, ≥ 1 s | 422 |
| Image | Pillow `verify()` then reopen; ≤ 10 MB; ≤ 40 megapixels (decompression-bomb guard) | 422 |
| Metadata | `lat` −90..90, `lon` −180..180, `recorded_at` ISO, `site_id` must exist if given | 422 |
| Models | `models_ready` | 503 |
Stored at `data/uploads/<job_id>/input.<ext>` (filename from us, never the client's). Upload folders older than 24 h are deleted at startup.

## 4. SSE
`GET /api/analyze/{job}/events` (also used for discovery/robustness jobs via `GET /api/jobs/{job}/events`).
```
retry: 2000

id: 1
event: stage
data: {"job":"job_7f…","stage":"received","status":"done","ms":3}

id: 2
event: stage
data: {"job":"job_7f…","stage":"quality","status":"started"}

: keep-alive                      ← comment line every 15 s

id: 11
event: stage
data: {"job":"job_7f…","stage":"done","status":"done","observation_id":"obs_live_4"}
```
- `id` = event sequence; on reconnect the browser sends `Last-Event-ID` and the server replays later events from SQLite.
- Stream closes after `done` or an `error` event. Unknown job → 404 before streaming starts.
- Headers: `Cache-Control: no-cache`, `X-Accel-Buffering: no`, `Content-Type: text/event-stream`.
- For non-analyze jobs the final event carries `detail` = JSON string `{result_ref}`.

## 5. What `analyze` does (backend side)
1. Validate (§ 3), persist job, return 202.
2. Worker: emit `received`; call `models.analyze(path, meta | {"work_dir": uploads/<job>})`; forward each `StageEvent` as an `AnalyzeEvent`.
3. On `ObservationResult`: run the backend's own steps synchronously in the worker (still < 1 s): quality features (`02` § 2.4) if the ML side didn't supply them, ecology lookup (`02` § 4) from `lat/lon/recorded_at`, priority inputs, media rendering (`05` § 3) for the uploaded file, template explanation (Adaption is not called live; a cached explanation exists only for archive items).
4. Store the merged `Observation` in `live_observations` and emit `explanation: started` with `observation_id`: the page shows the answer at once. The text follows (stored again, `explanation: done`), then `done` with `observation_id`.
5. Stage order guaranteed to the UI: `received, quality, noise_gate, embeddings, open_set, fusion, ecology, taxonomy, explanation, done`. Stages the ML side doesn't emit (e.g. `taxonomy` when the head is cut) are emitted by the backend as `done` with `detail: "skipped"`, so the UI timeline is always complete.

## 6. Warm-up and readiness
- At startup the worker runs `models.load(...)` then a `warmup` job (one 5 s silent clip + one 224×224 grey image) so the first real request isn't slow.
- `/api/health.models_ready` becomes true only after warm-up succeeds. During warm-up, read endpoints work normally; GPU endpoints return 503 `models_unavailable` with `"message": "Models are warming up (≈ 40 s)"`.

## 6. The local writer (explanations with no internet)
`api/writer.py` asks a small language model in Ollama, on this machine, to word what our models decided.

`observation → facts → model → check → shown`, or the template text when anything goes wrong.

- **It decides nothing.** `ooty_data/explain.py::facts` is all it sees: outcome, names, chances, evidence, flags, already rounded.
- **The check** rejects a number, species, animal or place that is not in the facts, an outcome that differs, a closest known species not called "not a match", one candidate named without the others, "confirmed" or "new species", and any word outside the facts and a short plain word list. One more try with the problems listed, then the template.
- **Uploads:** the `explanation` stage, in the same single worker, at most `writer.timeout_s`. A writer failure never fails the job.
- **Stored observations:** `make explain` (heroes, inbox, top 200), which then rebuilds gold.
- **Only this machine:** another address is refused, and so is a cloud model that Ollama would forward.
- **See it work:** `python -m api.writer try --n 24 [--model NAME]` prints the texts, the rejected ones and the pass rate.
