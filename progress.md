# Progress Logbook (append-only)

Format: append a new dated entry at the bottom after each phase or task. Never edit, reorder, or delete earlier entries. Corrections are appended as new entries referencing the earlier date/phase.

## 2026-12-19 — Session start & workspace setup
- Branch `model/best` created from `research` (`f87b22d`).
- Copied `AGENTS.md` to repo root (untracked, not committed).
- Copied `.env` into repo root and configured `OOTY_DATA_DIR=/mnt/data/neo/hachathon/ooty-cache`, `OOTY_MODELS_DIR=/mnt/data/neo/hachathon/ooty-cache/models`, `OOTY_SEED=2026` (no values logged).
- Copied `config/sources.yaml` and `config/splits.yaml` from `dataExtraction/config-examples/`.
- Created Python 3.12 venv at `.venv` with `uv` on Linux disk; started PyTorch cu128 installation.
- Built `ooty_data/` extractor package (core, sources D1–D12 + E2b Indian sounds + O1 organiser intake, build names/splits/checks/health, doctor, CLI) and offline unit tests in `tests/`.
- Note: GBIF login is reported as rejected; extractor supports documented paged `occurrence/search` fallback (`python -m ooty_data gbif fallback`).
- Rules re-read (`RULES.md`): 0 issues fixed.

## 2026-12-19 — Phase 0 (doctor) & Phase 1 (ooty_data extractor) complete
- PyTorch `2.11.0+cu128` installed; CUDA verified on `NVIDIA GeForce RTX 5060 Laptop GPU` (7.6 GB VRAM).
- Core extractor & ML packages installed; `ruff check` clean (0 errors); offline `pytest` 13/13 passed.
- `python -m ooty_data doctor` passed all required checks (`139.3 GB` free at `/mnt/data/neo/hachathon/ooty-cache`, `ffmpeg` present, GBIF API HTTP 200, HF `whoami` ok, AnimalCLAP metadata HTTP 200).
- ML/encoder packages (`open_clip_torch`, `transformers`, `onnxruntime`, `cleanlab`, `umap-learn`, `hdbscan`, `timm`, `peft`) installing in background.
- Next: E1 metadata fetch (incl. E2b GBIF India sounds), E1b name matching & splits, then pause for split sign-off.
