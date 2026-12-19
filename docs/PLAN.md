# Build Plan — Mission 02 "Beyond the Canopy"

> **Source of truth for data, splits, training and evaluation:** the team's *Data & Training Blueprint v4* and *Data Extraction Plan* (E0–E12). See [ALIGNMENT_Blueprint_v4.md](ALIGNMENT_Blueprint_v4.md) for how this plan maps onto them and for open review items.

> **Species scope (v5):** mammals, reptiles and amphibians (camera-visible) plus insects (audio). Birds are non-target. See [DATASET_PLAN_v5_Wildlife.md](DATASET_PLAN_v5_Wildlife.md).

## Guiding decisions
1. **Frozen foundation encoders + light heads.** No large-model training during the hackathon: Perch 2.0 (audio), MegaDetector v6 + BioCLIP 2 (image), DINOv3 (clustering), TaxaBind (cross-modal + location).
2. **Late, gated fusion** (FINCH + ARL-style reliability weights). Robust to missing modalities and explainable.
3. **Open-set is the product,** not an add-on. Four-way decision + leave-classes-out evidence.
4. **Precompute, then visualise.** The dashboard reads stored results; a live upload path proves it works end to end.

## Phases
| Phase | Work | Features | Exit check |
|---|---|---|---|
| 0. Setup | Accounts/keys, RTX 5050 driver ≥ 570 + PyTorch cu128, venv, **E0 doctor**, E10 model weights (pre-event) | — | All ✓ in E0 |
| 1. Data | Extraction E1–E9 → bronze/silver/gold, name matching + split sign-off (E1b), Data Health v0; organiser data at 12:00 via E12 | F1 | Acceptance checks (Extraction Plan §7) pass |
| 2. Unimodal | Audio noise gate + head; image detector + head; calibration | F2, F3 | Macro-F1 per modality |
| 3. Open-set | Prototypes, novelty scores, leave-classes-out thresholds | F5 | AUROC / OSCR numbers |
| 4. Fusion | Context prior, gate, reliability weights, conflict detector, ablations | F4 | Ablation table filled |
| 5. Discovery | UMAP + HDBSCAN, cluster profiles, artefact rules | F6 | V-measure + cluster gallery |
| 6. XAI & ecology | Grad-CAM, evidence card, plausibility, priority score, analytics | F7 | Every observation explained |
| 7. Dashboard | 8 pages + upload demo | F8 | Demo runs start to finish |
| 7b. Differentiators | Discovery Loop, conformal sets, Robustness Lab (P1); soft-prior flags, Dossier (P2); candidate taxa, Ecosystem Pulse (P3) — see [STRATEGY.md](STRATEGY.md) | F5–F8 | Each works in the demo |
| 8. Pitch | Follow the demo script in [STRATEGY.md §6](STRATEGY.md) | — | 5-min rehearsed demo + backup video |

Phases 2–3 and 5–6 can run in parallel once Phase 1 is done.

## Team split
| Member | Owns |
|---|---|
| A — Data / evaluation | F1 (E0–E1b, E6–E9), splits, evaluation protocol, fusion λ fitting |
| B — Audio | F2, E2–E3, audio side of F5/F6, AnimalCLAP vs BioLingual A/B |
| C — Vision | F3, E4–E5, E10 weights, image side of F5/F6, saliency |
| D — Adaption / UI | E11 Adaption corpora (sponsor track, Tamil), F8 dashboard, Dossier, slides |

(Matches the owners in the Data Extraction Plan §6.)

## Proposed repo layout
```
OotyHacks/
├── docs/            # analysis, research topics, feature specs, this plan
├── data/            # raw/ processed/ (git-ignored)
├── src/
│   ├── data/        # F1 loaders, schema, taxonomy
│   ├── audio/       # F2
│   ├── vision/      # F3
│   ├── fusion/      # F4
│   ├── openset/     # F5
│   ├── discovery/   # F6
│   ├── explain/     # F7
│   └── api/         # FastAPI
├── dashboard/       # F8 Streamlit app
├── notebooks/       # experiments, ablations
└── requirements.txt
```

## Open questions (blockers)
1. Official dataset format, and whether audio and images share site/time metadata.
2. Are pretrained models allowed?
3. GPU availability and hackathon duration.
4. Is there a hidden unknown-species test set, and how is it scored?
