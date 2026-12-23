# Spec card: Live analysis

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-2 | P1 | 2 | 90 min (UI) + API part in `api-serving.md` | `/analyze` | `frontend/web/src/features/analyze/` |

**Goal** — judges drop an audio clip or camera-trap photo and watch the real pipeline run on the RTX 5050.

**Data** — `POST /api/analyze` → `GET /api/analyze/{job}/events` (SSE); mock: `analyze-events.json` replayed with delays.

**Layout** — drop zone (audio ≤ 60 s: wav/ogg/mp3/flac; image ≤ 10 MB: jpg/png) + optional site/time fields; three sample buttons ("Dawn chorus clip", "Blurry night photo", "Rain only"); stage timeline: received → quality → noise gate → embeddings → open-set → fusion → ecology → taxonomy → explanation → done, each with a tick, duration (ms) and one-line detail; result card with the bucket and "Open evidence board".

**States** — validation errors before upload; stage error → red stage with the server's message and "Try a sample file"; snapshot build → panel replaced by "Live analysis needs the local API" note.

**Acceptance criteria**
1. Stages appear as events arrive (no fake progress bars); `aria-live` announces each stage.
2. A 30 s clip completes and opens `/obs/{new id}`.
3. Wrong file type or size is rejected in the browser with a clear message.
4. Only one job runs at a time; a second upload shows "queued".
