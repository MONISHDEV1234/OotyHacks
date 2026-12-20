# Spec card: Discovery Loop API

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE (ML owner provides the functions) | P1 | H10–H14 | 90 min | `backend/api/routes/discovery.py` |

**Goal**: Confirm 3–5 examples of an unknown cluster, train a probe, find every past detection, register the new class.

**Read first**: `../04-api.md` § 4 (Discovery Loop); `../03-ml-boundary.md` § 3; `../../../docs/STRATEGY.md` (★1)

**Inputs**: JobRunner; `discovery_train/scan/register`.

**Outputs**: Probe endpoints; `probes`, `probe_detections`, `registered_classes` rows.

**Steps**
1. Validation incl. sealed test items (409).
2. One job: train then scan; store detections.
3. Detail endpoint with by-site and by-day aggregates.
4. Register as a separate GPU job.

**Acceptance criteria**
1. Stub round trip < 3 s; real ≤ 20 s.
2. Archive results never rewritten.
3. Sealed test items refused.

**Out of scope**: Probe training code (ML).
