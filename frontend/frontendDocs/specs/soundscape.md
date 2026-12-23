# Spec card: Soundscape explorer

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-2 | P1 | 2 | 90 min | `/soundscape/:id` (list at `/soundscapes`) | `frontend/web/src/features/soundscape/` |

**Goal** — show overlapping callers in a 4-minute field recording (requirement B: overlapping signals).

**Data** — `GET /api/soundscapes`, `GET /api/soundscapes/{id}`.

**Layout** — tiled spectrogram (10 s tiles, lazy-loaded, horizontally scrollable, minimap of the whole 240 s on top); detection lanes below the spectrogram: one lane per species/bucket, bars at `t0–t1` so simultaneous callers stack visibly; playhead synced to the global player; click a detection → its observation drawer.

**Acceptance criteria**
1. Scrolling the 240 s soundscape stays smooth (only visible tiles loaded).
2. Two overlapping detections are always visually separable (separate lanes).
3. Lane colours follow buckets; species names only for Known detections (copy rules).
