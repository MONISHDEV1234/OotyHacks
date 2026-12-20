# Spec card: Model & evaluation (Trust)

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-2 | P1 | 2 | 90 min | `/trust` | `frontend/web/src/features/trust/` |

**Goal** — the judging criteria as honest numbers, plus one interactive proof (the threshold slider).

**Data** — `GET /api/metrics`.

**Layout**
1. Metric tiles (`data-story=metric-tiles`): known macro-F1 · AUROC near / far · FPR@95 · open-set F1 · false-known rate · GCD ACC All/Old/New · AMI · ECE. Each tile names its test set on hover.
2. Reliability diagram (bars + diagonal), ROC curves near vs far (two lines, direct-labelled), robustness vs SNR (line).
3. Ablation table (pseudo-labels, chunk filter, outlier exposure, fusion variants, location prior, GCD vs HDBSCAN).
4. **Threshold slider** for `τ_novel` (and `τ_noise`): recomputes unknown recall, false-known rate, open-set F1 and bucket counts in the browser from `item_scores` (rules in `05` § 7); default marked with a tick; caption "test set, recomputed in your browser".
5. Leakage note: "Unknown = unknown to our trained heads; the pretrained encoders may have seen these species."

**Acceptance criteria**
1. Slider updates within 50 ms; values at the default threshold equal the API's reported metrics.
2. One y-axis per chart; table view for every chart.
3. Every metric has a one-line plain-language definition.
