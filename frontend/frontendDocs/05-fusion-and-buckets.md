# 05 — Bucket rules and fusion maths (Python and browser must match)

The backend (C, with A) owns the real implementation in Python. `frontend/web/src/lib/fusion.ts` re-implements the same maths so the **what-if** toggles and the **threshold slider** work instantly in the browser — and in the snapshot build with no backend. A unit test proves both give the same answers on 20 fixture cases.

> Agree these rules at H0 with C. If the Python rules change, update this file first, then both implementations.

## 1. Inputs per modality (from `ModalityOpinion` in `04`)
`present`, quality `q_m`, normalised energy uncertainty `Ũ_m`, evidence `e_m[k] ≥ 0` over the union class space (species keys), novelty `s_m`, noise probability `p_noise_m`. Global: `λ` and `Thresholds` (from `/api/metrics`).

## 2. Reliability weight (QMF idea, applied at inference)
```
w_m = 0                                   if not present
w_m = clip(q_m · (1 − λ · Ũ_m), 0, 1)     otherwise
Ũ_m = clip((E_m − E_lo) / (E_hi − E_lo), 0, 1),  E_m = −logsumexp(logits_m)   (backend computes; E_lo/E_hi = 5th/95th percentile on validation)
```
The what-if "degrade quality" slider changes `q_m`; switching a modality off sets `present = false`.

## 3. Subjective opinion from evidence (TMC)
For `K` classes, scaled evidence `ẽ_m[k] = w_m · e_m[k]`:
```
α[k] = ẽ[k] + 1,   S = Σ_k α[k],   b[k] = ẽ[k] / S,   u = K / S
```
A modality with `w_m = 0` gives `b = 0, u = 1` (a vacuous opinion) — it changes nothing when combined. That is how missing modalities "drop out".

## 4. Combining two opinions (reduced Dempster rule, as in TMC)
```
C    = Σ_{i≠j} b1[i] · b2[j]                       (conflict)
b[k] = (b1[k]·b2[k] + b1[k]·u2 + b2[k]·u1) / (1 − C)
u    = (u1 · u2) / (1 − C)
```
Combine modalities in a fixed order (audio, image, tabular). Report `conflict` as the largest pairwise `C` met while combining. Guard: if `1 − C < 1e-6`, set bucket `ambiguous`, reason `conflict`.
Fused probabilities for display: `p[k] = b[k] + u / K` (the Dirichlet expected probability), then the backend's calibration is applied server-side; the browser shows the backend `top` unless a what-if is active, in which case it shows the recomputed `p` labelled "what-if (uncalibrated)".

## 5. Fused novelty and noise
```
novelty = Σ_m w_m · s_m / Σ_m w_m           (over present modalities; 0 if none)
p_noise = min over present modalities of p_noise_m    (noise only if every present modality says noise)
```

## 6. Bucket decision (in this order)
| # | Condition | Bucket | reason |
|---|---|---|---|
| 1 | No modality present, or every present modality has `q_m < 0.15` | `ambiguous` | `low_quality` (would_resolve: second_modality / clearer_photo / longer_recording) |
| 2 | `p_noise ≥ τ_noise` | `noise` | `noise` |
| 3 | `novelty ≥ τ_novel` | `unfamiliar` | `novel` (closest_known = nearest known prototype) |
| 4 | `conflict ≥ τ_conflict` | `ambiguous` | `conflict` (co_occurrence_hint = each modality individually has `u_m < τ_uncertainty` and different top species) |
| 5 | `u ≥ τ_uncertainty` | `ambiguous` | `high_uncertainty` |
| 6 | `p_top1 − p_top2 < τ_margin` | `ambiguous` | `low_margin` |
| 7 | otherwise | `known` | `confident` |

The **ecology prior never changes the bucket**: it only adds flags and feeds the priority score (Blueprint v4: the location prior is applied after fusion, flag-only).

## 7. Threshold slider (Trust page)
`Metrics.item_scores` carries per-item `novelty`, `p_noise` and ground truth for the test set. Moving `τ_novel` (or `τ_noise`) re-runs rules 2–3 in the browser and recomputes: unknown recall, false-known rate, open-set F1 and the bucket counts. Display the default threshold as a tick; label the view "test set, recomputed in your browser".

## 8. Parity test
`frontend/web/src/lib/fusion.test.ts` loads `mocks/fixtures/fusion-cases.json` (20 cases exported by the backend's Python fusion: inputs + expected bucket, reason, conflict, u). Pass = identical bucket and reason, `|ΔC| < 1e-6`, `|Δu| < 1e-6`. Until the backend exports real cases, FE-2 writes the 20 cases by hand from this document (covering every row of § 6, missing modalities and a vacuous opinion).
