# Spec card: Triage feed

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-2 | P0 | 1 | 90 min | `/feed` | `frontend/web/src/features/feed/` |

**Goal** — triage thousands of observations fast, bucket first (§5: species results, camera-trap observations).

**Data** — `GET /api/observations` (cursor pages of `ObservationSummary`).

**Layout** — filter row on top (one row: bucket multi-select, modality, site, date range presets, confidence min, "missing modality", "conflict only", species search, sort); below, a list/gallery toggle.
- List row (64 px): mini spectrogram or thumbnail · `BucketBadge` · headline per `03` § 5 · `Confidence` · `ModalityIcon`s (absent ones dimmed) · conflict flag · site + time · `PriorityPill`. First row has `data-story=feed-first-row`.
- Gallery: camera-trap thumbnails in a grid with badge overlay; audio items show the mini spectrogram.

**States** — loading skeleton rows; empty → "No observations match — clear filters"; error → `PanelError`.

**Interactions** — all filters in the URL; `j`/`k` move, `Enter` opens `/obs/:id`, `Space` plays the row's clip through the global player; infinite scroll with TanStack Virtual.

**Acceptance criteria**
1. 5,000 rows scroll smoothly (virtualised; DOM rows < 60).
2. Copy rules respected: Unfamiliar/Ambiguous rows never show a species as the headline.
3. Reloading the page restores the exact filters and scroll target from the URL.
4. Changing filters never repaints bucket colours (colour follows the entity).
