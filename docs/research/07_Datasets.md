# Topic 7 — Datasets

The hackathon will provide its own data (PS2 section 3). The datasets below are for **development, pretraining reference and fallback testing** until the official data arrives, and for justifying design choices.

| Dataset | From | Modalities | Size | Why useful for PS2 | Licence / access |
|---|---|---|---|---|---|
| **SmartWilds** | SmartWilds (NeurIPS 2025 D&B) | Camera traps + bioacoustics + drone, **time/GPS-synchronised** | 101 GB first release: 20,014 camera-trap files (49 GB), 311 audio files (6 GB), 20 drone videos (46 GB); 4 days, ~220-acre pasture, The Wilds, Ohio | Only public set here with *synchronised* audio + image → tests real fusion and ARL-style training | HF, CC0-1.0 |
| AnimalCLAP data | AnimalCLAP | Audio + taxonomy + 22 traits | ~4,225 h, 6,823 species, rare-species test split | Unseen-species and trait evaluation | Announced on project page |
| BioVITA data | BioVITA | Image + audio + text, 34 traits | 1.3 M audio, 2.3 M images, ~14k species | Cross-modal retrieval, unseen split | HF retrieval benchmarks |
| TaxaBench-8k / iSoundNat | TaxaBind | 6 modalities incl. location, satellite, env | 8k benchmark | Ecological prior + multimodal eval | GitHub `mvrl/TaxaBind` |
| BEANS-Zero | NatureLM-audio | Audio + text | — | Zero-shot bioacoustic benchmark | Released with model |
| PanAf-FGBG | PanAf-FGBG | Camera-trap video, paired fg/bg | 20–21 h, ~350–389 locations | Background-shortcut test | Public |

## v5 additions (camera-visible wildlife + insects; see DATASET_PLAN_v5_Wildlife.md)
| Dataset | Modalities | Size (live) | Use |
|---|---|---|---|
| AnimalCLAP audio (frogs/mammals/insects) | Audio + taxonomy | Amphibia 42,139 rec / 557 spp · Mammalia 11,322 / 350 · Insecta 18,970 / 298 · Reptilia 114 / 16 | Main audio training source |
| InsectSet459 | Insect audio | 26,298 files, 459 spp (Orthoptera + cicadas), CC-BY/CC0 | Insect targets |
| SWG Camera Traps | Camera traps (Vietnam/Laos) | 2.04 M images; Bengal monitor + Asian mammals | Asian mammals, monitor lizard |
| California / Ohio / Indiana Small Animals | Camera traps | 83 / 17 / 9 reptile and 12 / 4 / 5 amphibian classes | Herps in real trap frames |
| iNaturalist India (GBIF) | Photos | 16–8,487 photos per Western Ghats mammal/reptile/amphibian | Known + unknown herps, endemics |
| AMI / Open-Insect (stretch) | Light-trap insect images | AMI-Traps 2,893 images, 52,948 insects | Insect image tab |

## Notes on SmartWilds (from our handwritten notes)
- Species in the pasture: Père David's deer, Sichuan takin, Przewalski's horse, plus native Ohio wildlife.
- Synchronisation flights calibrated timestamps across modalities.
- Only **4 days** and few species. Good for a **fusion demo**, too small for training a species classifier.

## Handling the official dataset (PS2 warnings)
| Warning in PS2 | Our handling |
|---|---|
| Incomplete records | Missing-modality flags; FINCH gate / zero weights |
| Inconsistent formats | One loader per type → common `Observation` schema |
| Unlabelled observations | SSL/pseudo-labelling + clustering pool |
| Imbalanced species | Class-balanced sampling, macro-F1, per-class thresholds |
| Misleading environmental signals | Noise gate + artefact-cluster tests + weather correlation |
