# Spec card: Discovery map + cluster detail

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-2 | P0 | 1 | 2 × 90 min | `/discover`, `/discover/:cid` | `frontend/web/src/features/discover/` |

**Goal** — explore the embedding space and the unfamiliar clusters (§5: unknown biological clusters; requirement D).

**Data** — `GET /api/map`, `GET /api/clusters`, `GET /api/clusters/{id}`.

**Layout** — left 2/3: ECharts scatter (`large: true`); right 1/3: cluster cards list or the selected cluster's detail.
- Colour modes (toggle): **By bucket** (Known/Unfamiliar/Ambiguous hues; Noise grey, drawn first, 50% opacity, smaller) · **Highlight cluster** (selected cluster violet, all else grey). No colour-by-hour: use the hour range filter instead (`03` § 6).
- Known-species anchors: labelled dots (primary ink labels, collision-avoided, max 15 labels).
- Artefact-like clusters (`artefact_p ≥ 0.5`) drawn hatched/grey with an "artefact?" tag.
- Hover a point: tooltip with mini spectrogram/thumbnail, bucket, site, time. Click: drawer with the observation's decision card + "Open evidence board".
- Brush/lasso: selection summary (count by bucket, sites, nights) — "Create candidate cluster" button appears in P2.
- Cluster card (`data-story=cluster-card`): size, sites × nights, recurrence sparkline (per night), purity, artefact probability, taxonomy placement, traits, `PriorityPill`.
- Cluster detail: exemplar spectrogram grid (up to 12), **Listen to the cluster** (plays exemplars in sequence through the global player, highlighting each), hour-of-day histogram, site mini-map, members table, "Send to inbox".

**States** — map loading skeleton; zero clusters → "No unfamiliar clusters yet"; huge map → progressive render.

**Acceptance criteria**
1. 20,000 points: pan/zoom and lasso stay responsive (no frame > 50 ms on the demo laptop).
2. Never more than 3 hues on the scatter; legend present; table view lists the clusters.
3. `/discover/:cid` deep link opens with the cluster highlighted and the detail panel open.
4. "Listen to the cluster" plays all exemplars in order and can be stopped.
