# Spec card: Ecosystem Pulse

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P2 | H14–H17 | 60 min | `backend/api/routes/pulse.py`, `backend/ooty_data/gold/indices.py` |

**Goal**: Per-site health: richness, unknown rate, acoustic indices, human-noise alerts.

**Read first**: `../04-api.md` § 4 (Ecosystem Pulse); `../../../docs/STRATEGY.md` (★7)

**Inputs**: Observations, soundscape audio.

**Outputs**: NDSI/ACI in gold; `GET /api/pulse`.

**Steps**
1. Compute NDSI and ACI per soundscape in gold.
2. Aggregate per site with DuckDB.
3. Alerts from noise sub-classes.

**Acceptance criteria**
1. NDSI in [−1, 1]; unit test on synthetic bands.
2. Labelled as supporting indicators in the response.

**Out of scope**: Any new model.
