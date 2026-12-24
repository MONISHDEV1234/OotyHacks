# Beyond the Canopy — Multimodal Biodiversity Discovery

Ooty Hacks 2026 · Mission 02

A platform that analyses wildlife audio, camera-trap images and ecological data. It does four things:
- recognises known species
- flags unknown biological observations without forcing them into a known class
- separates environmental noise from real signals
- clusters unknowns into recurring patterns, then ranks them for scientific investigation with evidence-based explanations

## Documentation
| Doc | Purpose |
|---|---|
| [docs/PS2_Analysis_Report.md](docs/PS2_Analysis_Report.md) | Problem statement analysis |
| [docs/STRATEGY.md](docs/STRATEGY.md) | Winning approach, differentiators, demo script, future scope |
| [docs/PLAN.md](docs/PLAN.md) | Build plan, phases, team split |
| [docs/DATASET_PLAN_v5_Wildlife.md](docs/DATASET_PLAN_v5_Wildlife.md) | Species scope: mammals, reptiles, amphibians, insects; sources with live counts; splits |
| [docs/DATA_FETCH.md](docs/DATA_FETCH.md) | Dataset sources, fetch commands, train/test strategy with organiser data |
| [docs/TRAINING_STEPS.md](docs/TRAINING_STEPS.md) | Model training, step by step (T0–T17) |
| [docs/ALIGNMENT_Blueprint_v4.md](docs/ALIGNMENT_Blueprint_v4.md) | How the docs map onto the team's Blueprint v4 + Data Extraction Plan; review items |
| [docs/research/](docs/research/00_Research_Index.md) | Research papers by topic |
| [docs/features/](docs/features/) | Feature specs F1–F8 |

## Features
| ID | Feature |
|---|---|
| F1 | Data preprocessing & integration |
| F2 | Acoustic species recognition |
| F3 | Camera-trap species recognition |
| F4 | Multimodal fusion & ecological plausibility |
| F5 | Open-set recognition & novelty detection |
| F6 | Self-supervised pattern discovery & clustering |
| F7 | Ecological intelligence & explainability |
| F8 | Interactive dashboard |

## Models and where the numbers come from
The dashboard serves the models in `backend/`: `ooty_photo` (camera traps and photos), `ooty_audio` (sounds) and `ooty_ghost` (Ghost Population), joined by `ooty_models` (live analysis, fusion, discovery, export). Their numbers come only from `make eval`, which writes `data/gold/ml/metrics.json` with the git commit, config, split and seed, and they are what the Trust page shows. The root `ooty_ml/` folder is a separate research pipeline; its results in `reports/` are not the served models' and are not quoted as the product's (RULES § 7.8).

Checks: `make lint`, `make test` (backend, then the data/ML tests; those that need PyTorch run only where it is installed) and `pnpm verify` in `frontend/web`. CI runs the same on every push and pull request (`.github/workflows/ci.yml`).
