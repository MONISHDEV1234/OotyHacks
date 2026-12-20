# F3 — Camera-Trap Species Recognition

**PS2 section:** 4B · **Research basis:** BioVITA / BioCLIP 2, TaxaBind, PanAf-FGBG → [03_Vision_CameraTrap](../research/03_Vision_CameraTrap.md)

> **Targets (Dataset Plan v5):** Western Ghats mammals, reptiles and amphibians. Note: standard PIR camera traps trigger poorly on cold-blooded animals, so herp known classes come from iNat photos and are tested on real herp trap frames (LILA Small Animals, SWG Bengal monitor).

## Goal
For each image/burst: animals present? How many? Which known species? How trustworthy?

## Components
| Step | Method | Output |
|---|---|---|
| Detection | MegaDetector v6 via PyTorch-Wildlife (**MIT/Apache variant**, not AGPL); SpeciesNet raw scores as a baseline | boxes; empty → noise bin |
| Crop + quality | Blur, brightness, IR, box size, truncation | `quality_score` per crop |
| Embedding | BioCLIP 2 / TaxaBind image encoder | vector per crop |
| Known classifier | Linear/MLP head + zero-shot text prompts for unseen names | `p_image(species)` |
| Burst aggregation | Quality-weighted mean over frames of one event | one prediction per animal event |
| Background check | Grad-CAM mass inside box; optional empty-frame mean subtraction | `background_driven` flag |

## Acceptance metrics
- Macro-F1 on known species; detection precision/recall for empty frames.
- Accuracy split by quality bucket (good / blurred / night / occluded).

## MVP / stretch
- MVP: detection, crops, embeddings + head, quality score, burst aggregation.
- Stretch: latent background normalisation (PanAf-FGBG), individual counting across bursts.
