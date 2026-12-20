# Spec card: Scientist inbox

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P0 | 2 | 75 min | `/inbox` | `frontend/web/src/features/inbox/` |

**Goal** — a ranked worklist of what deserves a scientist's attention, with a transparent score (§5: investigation priorities; requirement F).

**Data** — `GET /api/inbox`, `PATCH /api/inbox/{id}`.

**Layout** — table (TanStack Table): rank · thumbnail/mini spectrogram · title · kind (observation/cluster) · `ScoreBreakdown` (six one-hue bars, fixed order: novelty, recurrence, ecological anomaly, signal clarity, cross-modal support, IUCN) + total · status · note. Row 1 has `data-story=inbox-rank-1`. Detail drawer: "Why this rank" (the `why` text + the six components with their weights from Blueprint v4), links to the observation or cluster.

**Interactions** — `j`/`k` move, `s` cycles status (New → Investigating → Confirmed known / Candidate new / Artefact), `n` edits note; status changes PATCH immediately with optimistic update and rollback on error; CSV export of the current view.

**Acceptance criteria**
1. Ranking matches the API order; changing status never re-sorts silently (show a "re-rank" button).
2. ScoreBreakdown uses one hue only; components always in the same order with labels on hover and in the drawer.
3. CSV opens in a spreadsheet with correct columns and escaped text.
