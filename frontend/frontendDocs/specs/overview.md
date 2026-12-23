# Spec card: Overview

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P0 | 1 | 75 min | `/observations` and `/sites` (split from the old overview; the landing page `/` is `src/features/home/`) | `frontend/web/src/features/observations/`, `frontend/web/src/features/sites/` |

**Goal** — in 10 seconds, show the scale of the problem and where the interesting things are (§5: trends, confidence, priorities).

**Data** — `GET /api/overview`, `GET /api/trends` (lite fields only).

**Layout**
1. KPI row (`data-story=kpi-row`): observations processed · Unfamiliar count · new clusters · recording sites (the top priority lives in the Inbox, data health on its own page). Hero numbers, proportional figures.
2. Bucket split per modality: horizontal stacked bars (audio / image / tabular), 2 px gaps, direct labels, legend = bucket badges.
3. Site map: MapLibre with the offline PMTiles basemap + hillshade; circles sized by count, coloured neutral (not by bucket); click → feed filtered by site.
4. Trends strip: elevation band × month heatmap (sequential blue ramp) and activity by hour (line, 2 px).
5. Top 5 priorities: list of `InboxItem` with `PriorityPill` → links to the item.
6. Intake card: organiser-data status when present.

**States** — skeletons per tile; empty map → "No sites yet"; intake absent → card hidden.

**Acceptance criteria**
1. All numbers come from the API (none hard-coded); units on every number.
2. Charts follow `03` § 6 (one axis, tooltips, table toggle).
3. Map works with the network unplugged.
4. Clicking a bucket segment opens `/feed?bucket=<b>&modality=<m>`.
