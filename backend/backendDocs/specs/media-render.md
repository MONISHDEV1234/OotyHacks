# Spec card: Media rendering

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P0 | H2–H5 | 2 × 60 min | `backend/ooty_data/gold/media.py` |

**Goal**: Every spectrogram, tile, clip, thumbnail, heatmap and isolated call the UI shows, rendered to the exact spec so overlays line up.

**Read first**: `../05-storage-media-state.md` § 3; `../../../frontend/frontendDocs/04-data-contract.md` § 4

**Inputs**: Silver media, ML regions/masks/heatmaps.

**Outputs**: `data/media/**` with content-hashed names; URLs in gold tables.

**Steps**
1. Spectrogram per § 3.1 (golden test first).
2. Tiles, clips (Opus), images and thumbnails, heatmaps.
3. Isolated audio from masks (§ 3.4).
4. Skip frames with person boxes; strip EXIF.

**Acceptance criteria**
1. Golden spectrogram test ±1 px.
2. Isolation tests pass.
3. No media file for any frame with a person box.

**Out of scope**: Computing masks or heatmaps (ML).
