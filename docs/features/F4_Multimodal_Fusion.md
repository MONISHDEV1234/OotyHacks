# F4 — Multimodal Fusion & Ecological Plausibility

**PS2 section:** 4C · **Research basis:** FINCH, ARL, TaxaBind, BioVITA → [01_Multimodal_Fusion](../research/01_Multimodal_Fusion.md)

## Goal
Combine audio, image and context into one decision per event. It must work with any subset of modalities and expose conflicts.

## Fusion rule (Blueprint v4 — source of truth)
```
evidence_m   = Dirichlet evidence from each modality's calibrated output   (TMC, ICLR 2021)
w_m          = q_m · (1 − λ · Ũ_m)   data quality × QMF energy reliability (ICML 2023; ARL idea at inference)
combined     = Dempster–Shafer combination of w_m-weighted evidence
missing m    → zero (vacuous) evidence, drops out automatically
conflict mass > τ → AMBIGUOUS
location prior → applied AFTER fusion, flag-only ("out-of-range / possible range shift"), never deletes
```
λ is fitted on SmartWilds + simulated species-level pairs of the species known in both modalities (Asian common toad, wild boar, muntjac, sambar, palm squirrel; Dataset Plan v5). Reptiles are image-only, so their audio evidence is always vacuous. ARL and the gradient-balancing methods are not used: they need paired, jointly trained encoders.
*Optional ablation:* a FINCH-style gate for how strongly the location prior re-ranks.

## Components
| Component | Details |
|---|---|
| Context prior | GBIF Nilgiris density per class (mammals, reptiles, amphibians, insects) × month × elevation band (DEM); SINR (all iNaturalist taxa) as stretch |
| Reliability weights | QMF energy-based uncertainty × quality features (SNR, clipping, rain/wind energy; blur, brightness, IR, box coverage) |
| Conflict detector | Dempster–Shafer conflict mass; > τ → ambiguous |
| Taxonomy corroboration | BioCLIP 2 and AnimalCLAP/BioLingual family predictions agree → extra support (Blueprint v4 §6.11) |
| Plausibility flag | Confident sensor prediction with very low `p_ctx` → "unusual observation", raises priority |

## Acceptance — ablation table (key demo slide)
| Setting | Macro-F1 | Unknown AUROC |
|---|---|---|
| Audio only | | |
| Image only | | |
| Static average | | |
| QMF-weighted | | |
| TMC | | |
| TMC + QMF | | |
| Each of the above with one modality removed | | |

Evaluated on SmartWilds + simulated pairs; also report ECE and Ambiguous rate (Blueprint v4 §7).

## MVP / stretch
- MVP: TMC + QMF fusion, quality weights, flag-only location prior, conflict → ambiguous.
- Stretch: SINR mammal prior, FINCH-gate ablation.
