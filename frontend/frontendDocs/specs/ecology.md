# Spec card: Ecology & trends

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-2 | P1 | 2 | 75 min | `/ecology` | `frontend/web/src/features/ecology/` |

**Goal** — biodiversity trends and ecological correlations (§5).

**Data** — `GET /api/trends`.

**Layout** — richness vs elevation (line + points); month × elevation-band heatmap (sequential blue); activity by hour per species or cluster (small multiples, max 6, one hue each from the bucket of the item); rain/wind energy vs detection rate (two separate scatter charts — never a dual axis); range-anomalies table (links to observations); IUCN breakdown (bar).

**Acceptance criteria**
1. Every chart passes the `03` § 6 rules (one axis, ≤ 3 hues in scatter, tooltips, table view).
2. Filters (site, date range) sit in one row above all charts and apply to all.
3. Anomaly rows open the evidence board.
