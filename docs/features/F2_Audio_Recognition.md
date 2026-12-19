# F2 — Acoustic Species Recognition

**PS2 section:** 4B · **Research basis:** NatureLM-audio, AnimalCLAP, MAST, TaxaBind → [02_Bioacoustics](../research/02_Bioacoustics.md)

> **Targets (Dataset Plan v5):** frogs/toads, terrestrial mammals (no bats) and insects (crickets, katydids, cicadas). Birds are non-target biological (auxiliary). Reptiles are image-only (almost silent).

## Goal
For each audio window: is there a biological signal? Where is it in time and frequency? Which known species (possibly several)?

## Components
| Step | Method | Output |
|---|---|---|
| Noise gate | Bio/non-bio classifier + SNR + **periodicity/pulse-rate** features (insect choruses are broadband like rain, so flatness alone would discard them) | `p_bio`, noise type (rain/wind/engine/silence) |
| Event regions | Spectrogram energy/onset boxes (MAST-inspired) | time-frequency boxes, supports overlaps |
| Embedding | **Perch 2.0** (14,597 species incl. amphibians, mammals, insects) vs **AnimalCLAP** embeddings, A/B on the val split | vector per region |
| Known classifier | Multi-label sigmoid head on frozen embeddings, class-balanced | `p_audio(species)` |
| Calibration | Temperature scaling | calibrated probabilities |
| Pseudo-labelling | Confident unlabelled regions → extra training data (MAST self-training lite; BirdCLEF 2024 winners' recipe) | larger training set |
| Test-time augmentation | Time shift + gain jitter, averaged (BirdCLEF 2024) | more stable scores under domain shift |

## Acceptance metrics
- Macro-F1 and mAP on known species.
- Noise-gate precision/recall.
- Robustness curve: accuracy vs added noise at SNR 20/10/0 dB.

## MVP / stretch
- MVP: noise gate, embedding + head, calibration, energy-box regions.
- Stretch: full MAST-style detector, source separation, NatureLM-audio captions in the loop.
