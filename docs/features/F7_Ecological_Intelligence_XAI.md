# F7 — Ecological Intelligence & Explainability

**PS2 section:** 4F · **Research basis:** Grad-CAM, PanAf-FGBG, FINCH, AnimalCLAP traits → [06_Explainability](../research/06_Explainability.md)

## Goal
Explain every decision, check it against ecology, and rank what scientists should look at first.

## Components
| Component | Details |
|---|---|
| Biodiversity analytics | Species richness / Shannon index per site, activity by hour, detections over time, species co-occurrence |
| Anomaly analytics | Species outside the usual site/season/hour, sudden activity changes |
| Plausibility check | Range, season, time of day, habitat, traits (nocturnal etc.) vs observation |
| Saliency | Grad-CAM on image crops and spectrograms |
| Shortcut check | Grad-CAM mass inside the box (PanAf-FGBG) |
| Exemplars | Top-3 nearest labelled examples |
| Evidence card | Decision, calibrated confidence, modality weights, gate value, saliency, plausibility, taxonomy level, cluster |
| Priority score | novelty × P(bio) × recurrence × unusualness × quality, with per-factor bars |
| Calibration report | ECE + reliability diagram |

## Acceptance
- Every observation in the dashboard has an evidence card.
- The priority queue's top 10 can be justified from the displayed factors alone.

## MVP / stretch
- MVP: analytics, plausibility, Grad-CAM, exemplars, evidence card, priority score.
- Stretch: NatureLM-audio captions, trait inference from audio.
