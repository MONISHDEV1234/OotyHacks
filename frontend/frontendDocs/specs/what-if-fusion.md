# Spec card: What-if fusion

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 (uses FE-2's `lib/fusion.ts`) | P2 | 3 | 60 min | `/obs/:id?whatif=…` | `frontend/web/src/features/observation/whatif/` |

**Goal** — prove requirement 4C live: switch a modality off or degrade its quality and watch the decision recompute.

**Data** — the observation's `ModalityOpinion`s + `Metrics.thresholds` and `lambda`; maths in `05`.

**Layout** — panel under the decision card (`data-story=whatif-panel`): per modality a toggle (on/off) and a quality slider (0–1); live readout of weights, conflict, uncertainty, novelty and the resulting bucket with reason; "Reset" button. Label: "What-if (recomputed in your browser, uncalibrated)".

**Acceptance criteria**
1. Recompute < 16 ms per change; results equal the backend's on the parity fixtures.
2. Turning off the only present modality gives Ambiguous `low_quality`, never a crash.
3. URL param `whatif=image_off` pre-sets the panel (used by the story).
