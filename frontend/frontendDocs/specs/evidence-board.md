# Spec card: Evidence board (hero screen)

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P0 | 1 | 3 × 90 min (3 sessions: audio panel · image panel · reasoning column) | `/obs/:id` | `frontend/web/src/features/observation/` |

**Goal** — show *why* the system decided what it did for one observation, with every claim linked to evidence (§5: spectrograms, camera traps, confidence; requirements B, C, E, F).

**Data** — `GET /api/observations/{id}` (`Observation`).

**Layout** — 12-column grid.
- **Header**: ID (mono), site, time, elevation, `BucketBadge lg`, `PriorityPill`; actions: Confirm · Relabel · Mark noise · Send to inbox · Compare (P2).
- **Left, 8 columns**
  - *Audio panel* (`data-story=spectrogram`): `SpectrogramView` with kHz axis and time axis, detection regions (SVG), attribution toggle; waveform (wavesurfer) synced to the same playhead; controls: play/pause, loop selected region, 0.5×/1× speed, **Raw ↔ Isolated** toggle (only if `isolated_url`); badges: SNR dB, rain, wind.
  - *Image panel*: `ImageWithBoxes` with zoom/pan, box labels, quality badges (blur, brightness, IR, occlusion), heatmap toggle.
  - Missing modality → `MissingModality` card in its place ("No image for this observation — fusion weight 0").
- **Right, 4 columns** (`data-story=decision-card` on the first card)
  1. Decision card: bucket + one-line reason from `fusion.reason`; `ClosestKnown` for Unfamiliar; candidates + "would resolve" for Ambiguous; co-occurrence hint when set.
  2. Per-modality cards: top-3 `Confidence` bars, prediction set chips, `WeightBar` (w_m) with "quality × reliability" tooltip.
  3. `ConflictMeter` with threshold tick and a plain sentence ("Audio and image disagree strongly").
  4. Ecology card: elevation of this observation drawn against the species' known range (thin range bar), month prior, nearby GBIF records, IUCN badge, flags.
  5. Taxonomy card: family/genus with probabilities, trait chips (source label: AnimalCLAP / BioLingual).
  6. Nearest known references: 3 items, playable/thumbnail, similarity.
  7. Explanation (`data-story=explanation`): EN/தமிழ் toggle, text with evidence links (clicking one highlights the region/box), label "Written with Adaption, checked against the data".

**States** — each panel has its own skeleton and error boundary; 404 → "Observation not found" with link back to the feed.

**Interactions** — URL params: `audio=isolated`, `autoplay=1`, `lang=ta`, `whatif=image_off` (P2); keyboard `Space` play, `l` loop, `i` toggle isolated; evidence link click scrolls and pulses the referenced region or box.

**Acceptance criteria**
1. Regions and boxes line up with the media to ±2 px (test with fixture regions at known frequencies).
2. Playhead on the spectrogram and the waveform stay in sync within 1 frame while playing.
3. Copy rules hold for all 4 buckets (gallery fixture of each).
4. Missing audio or image never shows an error — only `MissingModality`.
5. Lighthouse accessibility ≥ 90; every control keyboard-reachable.
6. Page usable at 1366×768: the reasoning column scrolls independently.
