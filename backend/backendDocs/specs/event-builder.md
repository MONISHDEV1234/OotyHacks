# Spec card: Silver: event builder

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P0 | H3–H5 | 45 min | `backend/ooty_data/silver/events.py` |

**Goal**: Group media into site × time windows and image sequences, the multimodal join the ML side and the dashboard use.

**Read first**: `../02-data-pipeline.md` §§ 1 (`events.parquet`), 2.6

**Inputs**: `media.parquet` (deduplicated).

**Outputs**: `data/silver/events.parquet`.

**Steps**
1. Group by site (fallback device, source) and `events.window_min`.
2. Image sequences by camera with gap ≤ `events.burst_gap_s`.
3. Undated media → `ev_<site>_undated`.

**Acceptance criteria**
1. Boundary tests (a file at exactly the window edge, a 9 s vs 11 s gap).
2. Every non-quarantined media row is in exactly one event.

**Out of scope**: Pairing audio with images for fusion (ML side decides).
