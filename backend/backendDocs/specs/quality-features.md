# Spec card: Silver: signal-quality features

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE (C agrees formulas) | P0 | H2–H4 | 60 min | `backend/ooty_data/silver/quality.py` |

**Goal**: Non-ML quality numbers per file (SNR, clipping, rain/wind, blur, brightness, IR) and the q_m scores fusion uses.

**Read first**: `../02-data-pipeline.md` §§ 1 (`quality.parquet`), 2.4

**Inputs**: `media.parquet`, ESC-50 rain/wind clips for normalisation.

**Outputs**: `data/silver/quality.parquet`.

**Steps**
1. Implement each formula in `02` § 1 exactly; constants in config.
2. Vectorise; multiprocessing.
3. Write normalisation constants into the step log so results are reproducible.

**Acceptance criteria**
1. Synthetic SNR test: monotonic and within ±2 dB.
2. Blurred image scores lower than the sharp original.
3. All values in their stated ranges.

**Out of scope**: Box coverage (gold), any model-based quality.
