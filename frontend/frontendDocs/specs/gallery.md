# Spec card: component gallery

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P0 | 0 | 60 min | `/dev/gallery` | `frontend/web/src/components/` + `frontend/web/src/features/gallery/` |

**Goal** — build every shared component from `03` § 4 and show all variants on one page, so humans review agent output in seconds and screen agents reuse instead of reinventing.

**Data** — `mocks/fixtures/observations.json` (pick one of each bucket, one with a missing image, one with a long species name, one Tamil explanation).

**Layout** — sections per component; each shows: all buckets, sizes, missing/edge cases, light and dark side by side.

**Components to build** — `BucketBadge`, `Confidence`, `ClosestKnown`, `ModalityIcon`, `WeightBar`, `ConflictMeter`, `ScoreBreakdown`, `PriorityPill`, `EvidenceLink`, `MissingModality`, `SpectrogramView` (static, with regions + attribution toggle + playhead prop), `AudioPlayer` (global store + mini player bar), `ImageWithBoxes`, `Skeleton`, `EmptyState`, `PanelError`, `MockRibbon`.

**Acceptance criteria**
1. Every component has a typed props interface exported from `src/components/<group>/index.ts`.
2. `BucketBadge` always shows icon + label; text is primary ink; tinted background per `03`.
3. `SpectrogramView` places a region at the right pixels using the formula in `04` § 4 (unit test with two known frequencies).
4. `Confidence` renders "86% · High" and set chips; never a bare number.
5. Dark column uses the dark token values; contrast of text ≥ 4.5:1 (spot-check 3 components).
6. Route only exists in dev builds.

**Out of scope** — page layouts, data fetching.
