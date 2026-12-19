# F5 — Open-Set Recognition & Novelty Detection

**PS2 section:** 4E · **Research basis:** AnimalCLAP, NatureLM-audio, BioVITA, TaxaBind → [04_Open_Set_Novelty](../research/04_Open_Set_Novelty.md)

## Goal
Assign every observation to **known species / unknown biological / environmental noise / ambiguous**, never forcing unknowns into a known class.

## Components
| Component | Details |
|---|---|
| Prototype bank | Mean (and covariance) embedding per known species per modality |
| Novelty scores | Candidates (Blueprint v4): calibrated MSP, cosine kNN, relative Mahalanobis (**audio only**, it degrades on CLIP-pretrained BioCLIP 2), NCM-Agreement. Pick per modality on **validation unknowns** |
| Outlier exposure | Extra "other" target trained on ≤ 60 genus-disjoint auxiliary species (Open-Insect) |
| Decision rules | Thresholds set on validation unknowns; **never tuned on test unknowns**. Report near and far unknowns separately |
| **Conformal prediction sets** | Split-conformal on a held-out calibration set: {1 species} → known, {2+} → ambiguous, ∅ → unknown; report empirical coverage (see STRATEGY ★2) |
| Taxonomic fallback | Score genus/family/order prompts; report the deepest level above threshold |
| Second opinion | NatureLM-audio zero-shot on top-N unknown audio clips |
| Unknown pool | Unknown-biological observations → F6 clustering |

## Acceptance metrics
- AUROC, FPR@95 %TPR, OSCR on held-out "unknown" species.
- Known-class accuracy kept within ~2 % of the closed-set model.
- Taxonomic fallback accuracy at genus/family.

## MVP / stretch
- MVP: prototype + energy scores, tuned thresholds, four-way output, leave-classes-out report.
- Stretch: taxonomic fallback with AnimalCLAP weights (if released), NatureLM second opinion.
