# Ghost Population: results

Research model (`ooty_ml/ghost`). The dashboard serves another model, `backend/ooty_ghost`; its numbers are in
`data/gold/ghost/metrics.json` and on the Ghost Population page.

All CAL numbers are out-of-fold over held-out sites: no fit sees the sites it is scored on. The chosen method,
the tuned occupancy threshold and tau were picked on these same out-of-fold predictions, so the accuracy at the
tuned threshold and Best F1 are slightly optimistic. Acc@0.5 and F1@0.5 use a fixed cut: quote those.

## Occupancy (CAL, site-grouped CV)

| Method | Acc@0.5 | AUC | Log-loss | Brier | ECE |
|---|---|---|---|---|---|
| naive_any_detection | 0.7417 |  |  |  |  |
| naive_two_detections | 0.8246 |  |  |  |  |
| p_prior | 0.6804 | 0.7252 | 0.6287 | 0.215 | 0.0634 |
| p_agg_gbm | 0.8533 | 0.9274 | 0.3555 | 0.1081 | 0.0472 |
| p_hmm | 0.8604 | 0.9319 | 0.3352 | 0.1022 | 0.0309 |
| p_stack_lr | 0.8696 | 0.9353 | 0.3247 | 0.099 | 0.023 |
| p_stack_gbm | 0.8917 | 0.9559 | 0.2717 | 0.0813 | 0.0261 |
| p_stack_ctx | 0.8992 | 0.9607 | 0.2626 | 0.0773 | 0.037 |

Chosen: **p_stack_ctx** (keep-if-better, margin 0.005 log-loss). Accuracy at tuned threshold 0.52: 0.9.

## Local losses W0 -> W3 (CAL)

| Scorer | AUC | F1@0.5 | Best F1 | tau |
|---|---|---|---|---|
| hmm_path | 0.8733 | 0.6169 | 0.6327 | 0.54 |
| marginals_p_hmm | 0.8768 | 0.6108 | 0.6327 | 0.54 |
| marginals_p_stack_ctx | 0.9316 | 0.7016 | 0.7059 | 0.4 |
| marginals_p_agg_gbm | 0.8929 | 0.6273 | 0.64 | 0.46 |

## Trend labels on CAL vs truth

| Label | n | true loss rate | true gain rate |
|---|---|---|---|
| genuine_loss | 103 | 0.699 | 0.01 |
| misleading_loss | 50 | 0.04 | 0.06 |
| genuine_gain | 64 | 0.016 | 0.578 |
| misleading_gain | 68 | 0.0 | 0.118 |
| uncertain | 60 | 0.2 | 0.233 |
| stable | 255 | 0.055 | 0.027 |

## Regions (all sites)

| region | expected_losses | weighted_expected_losses | genuine_losses | misleading_losses | misleading_gains | uncertain | mean_loss_uncertainty_bits | naive_trend_w0_w3 | corrected_trend_w0_w3 | naive_W0 | corrected_W0 | naive_W3 | corrected_W3 | priority_score |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CENTRAL | 89.9892 | 226.5912 | 96 | 30 | 35 | 40 | 0.2779 | -0.07 | -0.1236 | 0.7075 | 0.5478 | 0.6375 | 0.4241 | 289.5642 |
| NORTH | 72.1971 | 170.8474 | 77 | 45 | 29 | 50 | 0.3242 | -0.1175 | -0.071 | 0.67 | 0.5251 | 0.5525 | 0.4541 | 226.2277 |
| SOUTH | 60.6132 | 154.5174 | 60 | 12 | 55 | 37 | 0.2229 | 0.1325 | -0.024 | 0.6675 | 0.5398 | 0.8 | 0.5158 | 188.9583 |

## Field verification (BLIND, budget used 30.0)

The per-site list is written locally to `field_verification.csv` and is not committed (organiser data).

CAL check of the selection rule: {'errors_caught_by_selection': 77, 'errors_caught_random_mean': 39.97, 'errors_caught_random_p95': 52.049999999999955, 'sites': 17, 'cost': 30.0}

## BLIND trend labels

| trend | count |
|---|---|
| stable | 254 |
| genuine_loss | 130 |
| uncertain | 67 |
| genuine_gain | 61 |
| misleading_gain | 51 |
| misleading_loss | 37 |

## Data issues repaired

```json
{
  "habitat.site_id.noncanonical_text": 16,
  "habitat.wave.noncanonical_text": 9,
  "habitat.canopy_fraction.null_tokens": 6,
  "habitat.fragmentation.null_tokens": 14,
  "habitat.disturbance_index.null_tokens": 10,
  "habitat.water_availability.null_tokens": 15,
  "habitat.canopy_fraction.out_of_[0,1]": 5,
  "habitat.disturbance_index.out_of_[0,1]": 5,
  "habitat.water_availability.out_of_[0,1]": 6,
  "habitat.exact_duplicates_dropped": 12,
  "habitat.values_imputed": 59,
  "surveys.survey_id.noncanonical_text": 103,
  "surveys.site_id.noncanonical_text": 100,
  "surveys.wave.noncanonical_text": 88,
  "surveys.firmware.noncanonical_text": 113,
  "surveys.modality.noncanonical_text": 89,
  "surveys.time_of_day.noncanonical_text": 55,
  "surveys.active_minutes.null_tokens": 57,
  "surveys.noise_index.null_tokens": 130,
  "surveys.obstruction_index.null_tokens": 155,
  "surveys.rain_index.null_tokens": 143,
  "surveys.noise_index.out_of_[0,1]": 37,
  "surveys.obstruction_index.out_of_[0,1]": 39,
  "surveys.rain_index.out_of_[0,1]": 35,
  "surveys.active_minutes.negative_set_nan": 19,
  "surveys.active_minutes.over_scheduled_clipped": 16,
  "surveys.exact_duplicates_dropped": 104,
  "detections.survey_id.noncanonical_text": 667,
  "detections.species_id.noncanonical_text": 728,
  "detections.reported_detection.word_booleans": 213,
  "detections.reported_detection.null": 4799,
  "detections.model_score.null_tokens": 5184,
  "detections.model_score.percent_strings": 263,
  "detections.event_count.null_tokens": 4788,
  "detections.model_score.out_of_[0,1]_set_nan": 200,
  "detections.event_count.negative_set_nan": 138,
  "detections.exact_duplicates_dropped": 1037,
  "detections.flag_filled_from_score": 269,
  "detections.flag_disagrees_with_score": 916,
  "detections.detected_but_zero_events": 4,
  "surveys.dead_sessions_zero_active_minutes": 443
}
```
