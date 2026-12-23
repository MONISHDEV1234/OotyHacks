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

## 2026-12-19 — Phase 2 (E1 metadata + E1b draft splits) — STOPPED for sign-off
- Installed `open_clip_torch`, `transformers`, `onnxruntime`, `cleanlab`, `umap-learn`, `hdbscan`, `timm`, `peft`, `bioacoustics-model-zoo==0.14.2`, `pytorchwildlife==1.3.0` (no torch/numpy/pillow downgrades).
- Downloaded E1 metadata: `animalclap` (285 MB + 1.1 MB traits), `wcs` (44 MB COCO-CT JSON + species list + `lila_taxonomy.csv`), `swg`, `small_animals_{ca,oh,in}`, `esc50` metadata, `smartwilds` index (15,390 files), and E2b `gbif_sound` India metadata (179 rows, 15 species).
- Live `(verify)` findings fixed:
  - `lila_camera_trap_datasets.csv` returned 404; configured direct GCP/Azure URLs for SWG and CA/OH/IN Small Animals in `config/sources.yaml` and `ooty_data/sources/lila.py`.
  - SWG `file_name` includes `private/` and `public/`; filtered to `public/` and removed duplicate `public/` from `image_base_url`.
  - WCS uses scientific names directly (`muntiacus muntjak`, `rusa unicolor`, etc.); updated `ooty_data/build/splits.py`.
  - `academic-datasets/InsectSet459` stores 142 Parquet shards under `data/` rather than top-level CSVs.
- E1b GBIF name matching: 833 matched, **45 flagged** -> `/mnt/data/neo/hachathon/ooty-cache/review/name_flags.csv`.
- Draft (unfrozen) splits written to `/mnt/data/neo/hachathon/ooty-cache/review/splits.md`.
- Issues surfaced for user sign-off before freezing:
  1. Kaggle `birdclef-2024` returned HTTP 403 (competition rules not yet accepted).
  2. GBIF login reported rejected (will use paged `occurrence/search` fallback).
  3. `Rusa unicolor` audio has 20 unique iNat+GBIF clips (< 25 min); currently `discovery_demo` (image-only known).
  4. `Muntiacus vaginalis` (16 iNat clips) vs `Muntiacus muntjak` (11 GBIF India clips) have different GBIF accepted keys; joining gives ~27 clips.
  5. `Hemidactylus frenatus` dropped from `plan_audio` because GBIF returned `class=Squamata` instead of `Reptilia`.
  6. `mainland_serow` planned 200 WCS frames (two category strings mapped to `capricornis sumatraensis`); `small_indian_civet` yielded 65 after `max_per_seq=2`.
  7. `Petaurista grandis` matched `Animalia` (HIGHERRANK/KINGDOM) in `name_flags.csv`.
- Stopped before `--freeze` and media downloads per AGENTS.md §6/§8.

## 2026-12-20 — Sign-off fixes applied, GBIF fallback complete, awaiting final freeze OK
- Updated `name_flags.csv`: 44 `accept`, 1 `drop` (`Petaurista grandis` matched `Animalia`).
- Applied fixes in `config/splits.yaml`, `config/sources.yaml`, and `ooty_data/build/splits.py`:
  - Merged `Muntiacus vaginalis` + `Muntiacus muntjak` to genus-level `muntiacus` (`Muntiacus`, 27 audio clips — 4th shared known species).
  - Merged `Raorchestes*` -> `raorchestes` (53 clips, capped 50) and `Nyctibatrachus*` -> `nyctibatrachus` (12 clips).
  - Kept `Hemidactylus frenatus` (`Squamata`, `Gekkonidae`) as `test_unknown` (`far`, 8 clips).
  - Kept `Rusa unicolor` audio as `discovery_demo` (20 unique clips < 25 min).
  - Fixed WCS frame capping per `species_key` (`mainland_serow` = 100).
  - Raised caps: audio known `80`, unknowns `50`, WCS known `250`, iNat `200`.
- Re-ran `python -m ooty_data splits` without `--accept-all-flags` (passed cleanly, NOT frozen).
- Re-ran GBIF paged `occurrence/search` fallback including `Squamata` and `Testudines`: **5,227 rows** (`Mammalia`: 3,940, `Squamata`: 761, `Amphibia`: 491, `Testudines`: 35) + 1,000 Insecta facets (sum 6,826).
- InsectSet459 HF mirror: 142 Parquet shards (`train`: 106 / 69.73 GB, `validation`: 36 / 22.38 GB, total **92.1 GB**); will stream/extract selected species rows and delete shards immediately after filtering.
- Offline `pytest`: 13/13 passed.

## 2026-12-20 — Muntjac merged, val-unknowns rebalanced, InsectSet459 remote scan complete
- Merged `muntiacus_reevesi` into genus-level `muntiacus` (`Muntiacus`, 81 clips, 76 groups, 11 India); `otospermophilus_beecheyi` filled the 10th Mammalia slot.
- Rebalanced audio `val_unknowns` to `2 Amphibia + 1 Mammalia (>=20 clips) + 1 Insecta` maximizing clip counts: `crinia_signifera` (1,165), `pseudacris_crucifer` (6,245), `gryllus_campestris` (339), `procyon_lotor` (161) — 0 genus overlap with `test_unknown` or `aux`. (All 4 are `far` under strict max-clip selection.)
- Recorded `eval_min_unknown_clips_per_species: 20` in `config/splits.yaml`.
- Remotely scanned only `species_name` across all 142 `InsectSet459` Parquet shards (`HfFileSystem` + `pyarrow`, no shard bodies downloaded); saved plan to `/mnt/data/neo/hachathon/ooty-cache/state/insectset_shard_plan.json`:
  - All matching shards: **111 / 142** (`215` row groups) = **28.80 GB** (vs `92.1 GB` full repo).
  - Minimal greedy subset hitting all caps (`80` known / `50` unknown / `10` aux): **32 shards** (`64` row groups) = **3.10 GB** (17/18 species matched; `Megatibicen dealbatus` has 38 total rows, `Neoconocephalus exiliscanorus` absent).
- Held `--freeze` awaiting BirdCLEF 2024 rules acceptance.

## 2026-12-20 — Val-unknowns 2 near + 2 far, full taxonomy schema, InsectSet459 32-shard extract started
- Rebalanced `val_unknowns` to 2 `near` + 2 `far` covering Amphibia/Mammalia/Insecta (each >= 77 clips, genus-disjoint from `test_unknown` and `aux`): `pseudacris_crucifer` (far, 6,245), `crinia_signifera` (far, 1,165), `neotibicen_pruinosus` (near, 336), `glaucomys_volans` (near, 77).
- Removed `magicicada_tredecassini` from `aux` (`role=none`).
- Verified `Imageomics/emb-explorer` Parquet input format (`uuid`, `emb` as `fixed_size_list<float>[N]`, `identifier`, `source_dataset`, `source_id`, `kingdom`..`common_name`, `publisher`, `basisOfRecord`, `img_type`, taxonomically sorted).
- Added all 15 taxonomy/provenance columns and strict taxonomic sorting (`class -> order -> family -> genus -> species`) to `ooty_data/core/manifest.py`, `ooty_data/build/taxonomy.py`, `ooty_data/build/names.py`, and `ooty_data/build/splits.py`. Added `tests/test_taxonomy.py`.
- Re-ran `names` (from local cache, approved 2 new genus-level `Muntiacus` flag rows -> 44 accept / 1 drop) and rebuilt draft (unfrozen) `splits.md`. `pytest` 14/14 passed, `ruff check` 0 errors.
- Started background extraction of the 32-shard (`3.10 GB`) `InsectSet459` subset to FLAC with immediate shard deletion and `obs_id` + `sha256` deduplication (`python -m ooty_data insectset --from-shard-plan`).
- Holding `--freeze` until BirdCLEF 2024 rules are accepted.

## 2026-12-20 — InsectSet459 32-shard extraction & cross-source dedup complete
- Processed 32 minimal Parquet shards (`3.10 GB`); **0 failures**, **0 leftover `.parquet` shards** (`138G` free on `/mnt/data`).
- Extracted **491 unique FLAC clips** (`745.7 MB`) into `bronze/insectset/audio/`, all tagged `is_insect_chorus: true` for T6 noise gate.
- Cross-source deduplication caught and removed **846 `obs_id` duplicates** (overlap with AnimalCLAP/GBIF iNaturalist recordings) and **0 SHA-256 duplicates**. (Embedding cosine `> 0.98` dedup will run after T2.)
- Report saved to `/mnt/data/neo/hachathon/ooty-cache/state/insectset_dedup_report.json`.
- Still holding `--freeze` awaiting BirdCLEF 2024 rules acceptance.

## 2026-12-20 — Pre-freeze fixes applied (observers, herp VU/OE/trap-test, concrete iNat splits) + non-Kaggle downloads started
- **AnimalCLAP real recordist grouping:** fetched `2,892 / 2,895` iNat observer logins (`1,269` unique recordists) via `/v1/observations` (15 batches, generic UA, `<=1 req/s`, cached in `bronze/animalclap/meta/inat_observers.json`). Rebuilt grouped 60/20/20 splits: **0 cross-split recordist leaks** (scarce shared spp real `n_groups`: `duttaphrynus_melanostictus` 75/64, `muntiacus` 69/47, `funambulus_palmarum` 31/29, `sus_scrofa` 26/22).
- **Image `val_unknowns` (422 total):** `mainland_serow` 100 (WCS), `malayan_porcupine` 100 (WCS), `gartersnake` `Thamnophis` 120 (Small Animals), `mole_salamander` `Ambystoma` 2 (Small Animals — only 2 public seq-capped frames available).
- **Image `outlier_exposure` (600 train-only, AGENTS fix 5):** 300 non-WG WCS (10 spp × 30, genus-disjoint from all known/unknown genera) + 300 US herp frames (Small Animals, 0 overlap with `herp_trap_test`).
- **Image `herp_trap_test`:** 300 US herp frames (`split=test`, Small Animals).
- **iNat concrete metadata:** fixed `gaur` filter in `ooty_data/sources/inat.py` (GBIF search JSON populates `scientificName`, not `verbatimScientificName`). Saved `3,654` concrete photo rows (`3,200` known across all 16 spp incl. `gaur` 200 · `400` test_unknown · `54` discovery_demo) with photographer-grouped splits (**0 `"auto"` splits**, **0 cross-split photographer leaks**).
- Added display-only `"Reptilia (Squamata)"` / `"Reptilia (Testudines)"` labels in `splits.md` (raw GBIF values kept in Parquet).
- Stopped retrying BirdCLEF 429; scheduled 1-hour timer to retry with `--workers 1`. Started non-Kaggle downloads in parallel (`esc50`, `iucn`, `dem`, `smartwilds`, `weights`).
- **Still holding `--freeze`** awaiting user OK.

## 2026-12-20 — Pre-freeze fixes (AnimalCLAP observers, Anaxyrus val-unknown, image OE leak fix, BirdCLEF archive started)
- Rules re-read (`RULES.md`): 0 issues fixed.
- Committed uncommitted `ooty_data/core/http.py` and `ooty_data/sources/birdclef.py` fixes (`592e1ae`).
- **Fix 1 (AnimalCLAP recordist grouping):** fetched iNat observer logins for all candidate AnimalCLAP rows of active species (`36,282` total cached in `bronze/animalclap/meta/inat_observers.json`, `33,326` newly fetched, `61` empty/missing). Added `(species_key, date)` fallback in `ooty_data/build/splits.py` and `find_group_leaks()` build gate (unit-tested in `tests/test_splits.py`, `15/15` pytest passed, `ruff` clean).
  - In rebuilt `plan_audio.parquet` (`3,320` AnimalCLAP clips): `3,313` have iNat login, `11` use `(species, date)` fallback, `0` have numeric id fallback; `283` recordists appear in >1 split across *different* species (allowed); **0** `(species, group_id)` cross-split leaks.
- **Fix 2 (Image val-unknown `Ambystoma` → `Anaxyrus`):** replaced `Ambystoma` (2 frames) with `Anaxyrus` (`american_toad`, **96** sequence-capped `val` frames from LILA Small Animals, genus-disjoint from all known/test-unknown/aux/OE/trap-test genera). Also fixed `small_animals` `herp_trap_test` vs `outlier_exposure` partitioning to group by `(species_key, group_id)` (resolved 52 cross-split camera-location leaks caught by `find_group_leaks`).
- **Fix 3 (BirdCLEF):** retried with `--workers 1`; all `601/600` aux clips downloaded and `41/150` soundscapes before Kaggle 429 throttled to ~30 s/file. Cancelled per-file retry and started full `birdclef-2024` archive download to `state/birdclef_full/` (`task-117`, ~14% downloaded).
- `smartwilds && weights` (`task-22`) continues downloading in background.
- Rebuilt unfrozen `splits.md`; **holding `--freeze`** awaiting user sign-off.

## 2026-12-20 — Pinned audio roles restored, 10-clip/recordist cap, Sceloporus image val-unknown
- **Fix (Item 1):** Replaced `Anaxyrus` with `Sceloporus` (`fence_lizard`, lizard genus with NO audio role, genus-disjoint from all known/unknown/aux/OE/trap-test genera) as the second LILA Small Animals image `val_unknown` (**100** `val` frames; `Thamnophis` 120, `Capricornis sumatraensis` 100, `Hystrix brachyura` 100). Stopped `build_audio_species_splits()` from propagating `images.val_unknown` into audio.
- **Fix (Item 2):** Pinned the exact signed-off audio roles in `config/splits.yaml` (`30` known incl. `anaxyrus_americanus` and not `fejervarya_multistriata`; `4` val_unknown: `pseudacris_crucifer`, `crinia_signifera`, `neotibicen_pruinosus`, `glaucomys_volans`; `12` test_unknown) and enforced fail-fast validation in `ooty_data/build/splits.py` (no silent replacements).
- **Fix (Item 3):** Added `max_per_group: 10` per `(species, recordist)` in `select_clips_round_robin()` and `_build_audio_plan()` (`16/16` pytest passed, `ruff` clean). All `30` known audio species have `>= 9` recordists in `train` (`0` species with `< 5` recordists in `train`).
- Rebuilt unfrozen `splits.md`; **0** `(species, group_id)` cross-split leaks in audio and images. Still holding `--freeze` awaiting user OK.
- Dropped multi-species audio URLs (`sounds/1054818`, `1056097`, `1202397`, `648583`) and intra-species duplicate URLs (`sounds/778532`, `photos/272380016`) in `ooty_data/build/splits.py`; added `find_duplicate_media()` build gate (`17/17` pytest passed, `ruff` clean). Rebuilt `splits.md` with **0** duplicate URLs/hashes and **0** `(species, group_id)` leaks.

## 2026-12-20 — E2–E10 downloads, checks + health, and Phase 3 silver layer complete
- **Downloads:** `inat` (`3,651` ok, `2` skipped, `0` failed), `lila` (`1,219` ok, `2` skipped, `0` failed), `animalclap` (`2,844` ok, `2` skipped, `7` dead URLs), `birdclef` (`750/750` = `600` aux + `150` soundscapes, `0` failed), `weights` (`6` ok, `1` skipped `sinr`, `0` failed, `4.66 GB`).
- **Checks & Health:** Fixed `ooty_data/build/checks.py` (`none` role exclusion in `#5` and `(species_key, group_id)` grouping in `#7`); `17/17` pytest passed. Generated `gold/app/data_health.json` via `python -m ooty_data health`.
- **Phase 3 Silver Layer (`ooty_data/build/silver.py`, `tests/test_silver.py`, `20/20` pytest passed, `ruff` clean):**
  - Validated bronze with pandera (`SILVER_BRONZE_SCHEMA`), enriched taxonomy, quarantined `306` rows (`224` near-dup pHash same split, `25` cross-split/species SHA-256 dups, `20` cross-split near-dup pHash, `18` bronze failed, `18` same-split SHA-256 dups, `1` `cicada_orni`/`roby` cross-split group leak).
  - Wrote `silver/media_audio.parquet` (`6,050` rows), `silver/media_images.parquet` (`7,485` rows), `silver/soundscapes.parquet` (`150` rows), `silver/quarantine.parquet` (`306` rows), `silver/silver_summary.json`.
- **Next:** Stage A T0 (GPU model load + peak VRAM < 7 GB), T1 (split hash), T2 (embeddings + quality + degraded test copies + encoder A/B).
- **ESC-50 fold splits in silver:** updated `ooty_data/build/silver.py` so ESC-50 `noise` (`912` train / `304` val / `304` test) and `probe` (`288` train / `96` val / `96` test; 12 animal/bird classes kept out of `noise`) are split by ESC-50 folds (`1–3` train, `4` val, `5` test). Rebuilt `silver` (`6,050` audio, `7,485` image, `150` soundscapes, `306` quarantined).
- **Stage A `ooty_ml/` started:** implemented `config.py`, `encoders.py`, `t0_t1.py`, `t2_embed.py`, `t2_ab.py`, `t3_clean.py`, `t4_t5_heads.py`, `t6_t7_noise_calib.py`, `t8_t10_openset.py`, `cli.py`.
  - **T0 passed:** RTX 5060 Laptop GPU (`8.15 GB`), peak VRAM `0.882 GB` (`BioCLIP 2`), `0.105 GB` (`MegaDetectorV6`), `0.35 GB` (`AnimalCLAP`/`BioLingual`), `0.0 GB` (`Perch2ONNX`).
  - **T1 passed:** frozen `split_hash=b99bce195a40e972993cc1414d0a90fe03654b75af711c1ff26fce7968331a54`.
  - **T2 images (`MegaDetectorV6` + `BioCLIP 2`)** running in background.
- Rules re-read (`RULES.md`): 0 issues fixed. `20/20` pytest passed, `ruff check` clean.
- **T2 images complete (`15m26s`):** `7,485` main (`768`-d BioCLIP 2), `8,181` train augmentations (IR/blur/lowres), `13,740` test degraded copies (severity 1–3).
- **Stage A gates & hand-off modules added (`24/24` pytest passed, `ruff` clean):**
  - `ooty_data/build/silver.py` + `tests/test_silver.py`: `assign_esc50_fold_splits()` unit-tested.
  - `ooty_ml/t2_embed.py`: post-T2 cosine > 0.98 dedup (within-split keep 1, across-split quarantine both), `unknown_kind` (`near`/`far`) tagging, and NaN/dim integrity gates.
  - `ooty_ml/t4_t5_heads.py`: nearest-centroid baseline gate (`top1 >= ncm_top1`).
  - `ooty_ml/t8_t10_openset.py`: `near` vs `far` AUROC/FPR@95 breakdown on `val_unknown`.
  - `ooty_ml/t13_t14_discovery.py`: t-SNE 2-D, KMeans cluster IDs, NMI/ARI/AMI, `bucket`, and label-stripped test rows in `emb_explorer_*.parquet`.
  - Added `t11_fusion.py`, `t12_taxonomy.py`, `t17_export.py`, `predict.py`, `evaluate.py`, `intake.py`, `tests/test_ml.py`.
- Rules re-read (`RULES.md`): 0 issues fixed.
- **Emb-explorer test-label leak fix:** updated `_export_emb_explorer()` in `ooty_ml/t13_t14_discovery.py` so `split == "test"` rows have `img_type`, `identifier`, `source_dataset`, `publisher`, `basisOfRecord`, `bucket`, and all taxonomy columns set to `""`, and `uuid`/`source_id` replaced with an opaque 16-char SHA-256 hash of `item_id`. Added `test_emb_explorer_strips_all_test_labels` in `tests/test_ml.py` (`25/25` pytest passed, `ruff` clean).
- Confirmed `predict.py` never reads labels from file paths or folder names (only file bytes).

## 2026-12-20 — Stage A/B complete, full iNat taxonomy vocab, and hand-off verified
- Rules re-read (`RULES.md`): 0 issues fixed. `25/25` pytest passed, `ruff check` clean.
- **Stage A fixes & gates:**
  - `T2` embeddings (`7,485` images + `8,181` train aug + `13,740` test degraded; `36,312` Perch windows + `6,050` AnimalCLAP/BioLingual clips + `1,820` SNR-degraded test audio), post-T2 cosine > 0.98 dedup (`98` images + `6` audio clips dropped), and `near`/`far` tagging.
  - Encoder A/B (`t2_encoder_ab.json`): `perch2` won (`val_known_macro_f1=0.8868`, `clean_val_known_macro_f1=0.7996`, `val_unknown_auroc=0.8374`).
  - Removed MegaDetector `reclassified_noise` filtering from `val`/`test` (`evaluate.py`, `t3_clean.py`, `t4_t5_heads.py`, `t6_t7_noise_calib.py`, `t8_t10_openset.py`); used only to clean `train`.
  - Built `bronze/names/taxonomy_vocab.parquet` (`79,072` rows: `1,643` families, `77,411` genera across `Amphibia`, `Insecta`, `Mammalia`, `Reptilia`) from `inaturalist-open-data` `taxa.csv.gz` (`0` split leakage). Re-ran `T12` with BioCLIP 2 native prompts + hierarchical family→genus + train prototypes (`perch_train_proto` audio `family_top1=0.5223`, `family_top3=0.5911`; `bioclip2_native_zs` image `family_top1=0.1625`, `family_top3=0.2504`, `genus_top1=0.1227`; `val_unknown` vocab coverage: `1.0` audio, `0.7778` image).
  - Reproducibility verified via `python -m ooty_ml run-stage-a` (`0.8816` audio, `0.8529` image — exact match).
- **Final Validation Metrics:**
  - Audio Known (T4/T8): `macro_f1=0.8816`, `top1=0.8956` (> NCM `0.8822`), `cmap=0.8604`, `ECE=0.2439 -> 0.0236`, `conformal_cov=0.9022` (mean set `1.018`).
  - Audio Open-Set (T9 + Stage B): `energy` AUROC `0.8941` (`near=0.8847`, `far=0.9085`); Stage B `audio_relative_mahalanobis` **KEPT** (`AUROC=0.8962`). `audio_pooling_mean` (`0.8751`), `audio_pooling_attention` (`0.8815`) **REVERTED**.
  - Audio Noise Gate (T6, ESC-50 fold 4): `tau=0.70`, `P=0.9277`, `R=0.9704`, `F1=0.9486`, `insect_chorus_bio_rate=0.9963`.
  - Image Known (T5): `macro_f1=0.8529`, `top1=0.8525` (> NCM `0.8448`), `photo_acc=0.8354`, `trap_acc=0.8917`, `ECE=0.2116 -> 0.0198`, `conformal_cov=0.9016` (mean set `1.235`). Stage B `image_logitnorm_head` (`0.8491`) **REVERTED**.
  - Image Open-Set (T9): `msp` AUROC `0.8730`. Image Noise Gate (T6): `tau=0.91`, `P=0.9012`, `R=0.6348`, `F1=0.7449`, `known_animal_recall=0.9913`.
  - Fusion (T11): `tmc_qmf` `0.95` acc / `0.3139` NLL vs `audio_only` (`0.85`/`0.6487`) and `image_only` (`0.80`/`0.6045`) on 20 simulated pairs; `20` SmartWilds real pairs (`mean_conflict=0.529`, `mean_uncertainty=0.0234`).
  - Discovery (T13/T14): Image `gcd_kmeans` (`acc_all=0.6008`, `acc_new=0.4262`, `nmi=0.6879`, `ari=0.3070`); Audio `hdbscan` (`acc_all=0.8006`, `acc_new=0.9271`, `nmi=0.8623`, `ari=0.7945`); T14 `Salea horsfieldii` `27/33` held-out detected. `emb_explorer_{images,audio}.parquet` exported with `0` test-label leaks.
- **Known weaknesses:** (1) `sus_scrofa` audio val recall is `0.3333` (`6` val clips); (2) `species_traits.csv` `traits_probe_val_acc` is `null` (no matching trait column overlap for known audio species); (3) `smartwilds` background download (`task-22`) is still completing the remaining full archive, though `100` audio + `2,614` camera files (`19` shared `hour_key`s) were already on disk for T11.
- **Hand-off commands (for user to run T15 test evaluation):**
  - Test manifests: `/mnt/data/neo/hachathon/ooty-cache/gold/labels/audio_labels_clean.parquet`, `/mnt/data/neo/hachathon/ooty-cache/gold/labels/image_labels_clean.parquet` (frozen `split_hash=b99bce195a40e972993cc1414d0a90fe03654b75af711c1ff26fce7968331a54`).
  - Evaluate test (never run by agent): `.venv/bin/python -m ooty_ml evaluate --split test --out reports/test/`
  - Predict on folder: `.venv/bin/python -m ooty_ml predict --input <folder> --out preds.parquet`
  - Organiser intake: `.venv/bin/python -m ooty_ml intake --input <organiser-folder>`
  - Re-run pipeline (T2-dedup to T17): `.venv/bin/python -m ooty_ml run-stage-a`

## 2026-12-20 — Fix the predict decision path; end-to-end evaluation
- **Bug found by independent review:** `predict` on 58 renamed val files labelled 0/15 known audio and 0/15 known images as `known`, although `closest_known` was right 13/15 and 12/15. On all test files (pre-fix run) it was 0/454 audio and 0/906 images.
  - Audio compared a top-10 cosine-kNN score (≤ 1) with the energy threshold `9.17`, so every clip was "novel".
  - Images went through fusion thresholds fitted on 20 simulated pairs (`low_margin` at p = 0.9999); image `tau_noise` was hard-coded to `0.5` instead of the tuned `0.91`.
  - `evaluate` scored audio unknowns with a third score again, so offline metrics never measured what ships.
  - The Stage B "kept" relative Mahalanobis score was never wired in.
- **Fixes:**
  - `ooty_ml/scoring.py`: one shared open-set score + threshold reader + single-modality bucket rule, used by T9, `evaluate` and `predict`. `thresholds_for` refuses a config whose thresholds were fitted for another score type.
  - T9 now picks `tau_known`/`tau_unknown` on val with a grid search (balanced accuracy, ambiguous = half credit). Result: one cut per modality (audio energy `7.546`, image MSP `0.923`), so single-file "ambiguous" now comes only from audio–image conflict in fusion.
  - `predict` loads every threshold from the model directory; single-modality files no longer use fusion thresholds.
  - Image noise gate (T6) now uses BioCLIP 2 embedding + quality (like the audio gate), trained with outlier-exposure frames as animals, tuned on val with known + val-unknown as animals (animal recall ≥ 0.95). Quality alone called frames from unseen camera sites "empty" (25 % of val-unknown photos). Val: precision `0.31 → 0.55`, F1 `0.42 → 0.61`, val-unknown photos sent to noise `25 % → 10 %`.
  - Stage B keep rule for relative Mahalanobis now needs > 0.5 pt (same margin as the drop tolerance); `+0.21` pt → **REVERTED**.
  - New `evaluate --split <val|test> --via-predict`: copies the split's files under random names, runs `predict`, scores that output (4-bucket confusion, known top-1/macro-F1, end-to-end correct, ECE, conformal coverage, unknown AUROC/FPR95 near/far, noise P/R, probe-not-noise, herp trap-test). This is the T15 command.
  - `tests/test_scoring.py` (5 tests). `30/30` pytest passed, `ruff` clean.
- **Gate (val, via predict vs offline):** audio top-1 `0.8867` vs `0.8956`, AUROC `0.8939` vs `0.8941`; image top-1 `0.8508` vs `0.8525`, AUROC `0.8716` vs `0.8730`. All within 1 pt.
- **Val, end to end (`reports/val/via_predict.json`):**
  - Audio: 4-bucket macro-F1 `0.8747`; known labelled known `85.1 %`, correct and known `79.3 %`; unknowns flagged `81.4 %`; noise P/R `0.927/0.970`.
  - Image: 4-bucket macro-F1 `0.6285 → 0.7217`; known labelled known `70.7 %`; unknowns flagged `87.1 %`; noise P/R `0.549/0.684`.
- **Test-set note:** the offline `evaluate --split test` and one pre-fix `predict` run on test were executed once during review, before this fix. Every change above was chosen and tuned on validation only; no test number was used for any decision.

## 2026-12-20 — T15 final test (once, via predict, after the fix)
- `python -m ooty_ml evaluate --split test --via-predict` on 3,498 renamed test files → `reports/test/via_predict.json`. `reports/test/offline_pre_fix.json` is the offline run made during review before the fix.
- Audio: species top-1 `0.886`, macro-F1 `0.862`; known labelled known `87.2 %`, correct and known `80.8 %`; unknown AUROC `0.910` (near `0.874`, far `0.979`), unknowns flagged `77.6 %`; noise P/R `0.930/0.954`; ECE `0.049`; conformal coverage `0.899`; 4-bucket macro-F1 `0.867`.
- Image: species top-1 `0.861`, macro-F1 `0.862`; known labelled known `68.3 %`; unknown AUROC `0.761` (near `0.756`, far `0.793`), unknowns flagged `72.2 %`; noise P/R `0.592/0.737`; herp trap-test bucket accuracy `0.891`; ECE `0.036`; conformal coverage `0.904`; 4-bucket macro-F1 `0.719`.
- Weak spots: image open-set on test (AUROC 0.87 val → 0.76 test; most test unknowns are near unknowns), unknown-photo family placement `0.04`.

## 2026-12-23 — PS2 bonus mission "The Ghost Population" (`ooty_ml/ghost/`, branch `ghost-population`)
- New command: `python -m ooty_ml ghost --data <folder with the 6 CSVs> --out reports/ghost` (tabular, offline, ~25 s). Plus `ghost-adapt` to turn our own `predict` output into `detector_outputs.csv` format.
- Cleaning (`data.py`): 41 issue types repaired and counted in `reports/ghost/cleaning_issues.json` (case/space IDs, `true`/`false`/`NULL`/`%` values, −0.25/1.27 sentinels, negative or over-scheduled minutes, exact duplicates). 443 dead sessions (0 active minutes) carry no evidence.
- Model (`occupancy.py`): per-session evidence model (GBM, monotone in score/detection/events) → likelihood ratios; habitat prior + habitat-driven transitions → exact 4-wave HMM (16 paths); bagged GBM stacker with chain context. All second-stage fits use inner cross-fitted outputs.
- CAL, 5-fold CV over held-out sites (accuracy / AUC / log-loss): naive any-detection `0.742`; aggregate GBM baseline `0.853 / 0.927 / 0.356`; HMM `0.860 / 0.932 / 0.335`; **chosen `p_stack_ctx` `0.899 / 0.961 / 0.263`, ECE `0.037`** (keep-if-better, 0.005 log-loss margin). Loss W0→W3 AUC `0.932`, F1 `0.706`.
- Regions (corrected W0→W3 vs CAL truth): CENTRAL `−0.124` (truth `−0.095`), NORTH `−0.071` (`−0.045`), SOUTH `−0.024` (`−0.015`; naive said `+0.133` because SOUTH moved fully to F2 firmware in W2–W3).
- Field verification: exact MILP knapsack, 20 BLIND sites, cost 30, ≥2 per region. Same rule on CAL catches 77 errors vs 40 for random picks (p95 52).
- Known weakness: corrected occupancy runs ~0.03 above truth in W0 on CAL; trend directions and ordering match.
- BLIND labels never read; a test checks no BLIND site enters any fit. `35/35` pytest, `ruff` clean.

## 2026-12-23 — Image open-set: leave-species-out selection + kNN/relative-Mahalanobis score (val only)
- Why: val had only 4 real unknown species; the score and thresholds picked on them overfit (image AUROC 0.87 val → 0.76 test, mostly near unknowns).
- `ooty_ml/openset_lso.py`: 5 folds that hide ~1/5 of the 22 known species from the head + feature model, so their val images act as near-unknowns (never the test set).
- `ooty_ml/scoring.py`: new scores `rel_maha` (class Gaussians, shared precision, minus a background Gaussian) and `knn_relmaha` (z-scored kNN-5 cosine + rel-Mahalanobis, z-stats from val knowns); feature model saved as `openset/image_feat_model.npz`. `predict`/`evaluate` load it.
- T9 (images): choose by LSO AUROC; thresholds from pooled out-of-fold knowns vs pseudo + real unknowns. LSO AUROC: msp `0.830`, energy `0.829`, cosine_knn `0.861`, rel_maha `0.868`, **knn_relmaha `0.894` (chosen)**. Audio unchanged (held on test: 0.894 → 0.910).
- Gate, val end to end via `predict` (`reports/val_lso/metrics_via_predict.json` vs `reports/val/via_predict.json`): image unknown AUROC `0.872 → 0.897`, near `0.862 → 0.920`, FPR95 `0.79 → 0.59`; known labelled known `70.7 → 73.0 %`, end-to-end correct `70.3 → 71.9 %`; unknowns flagged `87.1 → 83.4 %`; 4-bucket macro-F1 `0.722 → 0.720`. **KEPT.** Previous open-set folder backed up as `models/ooty_ml/openset.bak-20261223`.
- Test set not re-run (already used once for T15). `38/38` pytest, `ruff` clean. T17 registry refreshed.

## 2026-12-23 — Runs on available hardware (`ooty_ml/runtime.py`, `ooty_ml/bench.py`)
- `predict --device auto|cuda|cpu`: `auto` uses the GPU only if CUDA works and ≥ 1.5 GB VRAM is free, else CPU (torch threads = physical cores, override with `OOTY_THREADS`). Audio (Perch 2 ONNX) runs on CPU everywhere.
- `python -m ooty_ml bench` (60 val images + 20 val audio, model load included, `reports/runtime/bench.json`): GPU `4.05 files/s`, peak VRAM `0.97 GB`, RSS `5.6 GB`; CPU-only `1.60 files/s`, RSS `6.5 GB`. CPU vs GPU: bucket agreement `100 %`, closest species `79/80` (fp16 near-tie), max probability difference `0.003`.
- `39/39` pytest, `ruff` clean.

## 2026-12-23 — T16 intake rebuilt: adapt to a new dataset (`ooty_ml/intake.py`)
- Before: B1 zero-shot was never computed; B2 trained a throwaway classifier on 25 % of the new data from scratch and saved nothing `predict` could use.
- Now `python -m ooty_ml intake --input <folder with files + labels CSV> [--out] [--adapt-frac 0.25] [--device]`:
  SHA-256 overlap check → grouped per-species split (a site/recordist never on both sides) → B1 = shipped `predict` → B2 = heads warm-started from the shipped ones and fine-tuned on our train features + the adapt files (×3 weight; new species become new classes), prototypes, kNN banks and the image open-set feature model rebuilt → B1 vs B2 on the same held-out files via `predict` → **per-modality keep-if-better** (base species may lose ≤ 1 pt; new species must improve). Losing modalities are reverted to the shipped files. Output: a separate model folder for `predict --model-dir`; the shipped model is never modified. No labels CSV → zero-shot predictions only.
- `predict_path(keep_embeddings=True)` returns the exact deployment features (MegaDetector crop / 5 s windows) for adaptation.
- Dry run on a stand-in dataset built from VAL only (1,175 files; 4 audio + 4 image val-unknown species given labels as "new"; 7.6 min): audio base correct-and-known `0.783 → 0.838`, new species `0 → 0.87` → **adapted**; image new species `0 → 0.42` (top-1 `0.66` from ~16 photos each) but base `0.719 → 0.703` (−1.6 pt) → **kept shipped**. Smaller run (470 files, 3.4 min): both modalities adapted.
- Known limits: the noise gate is not adapted (12–27 % of some new species' photos sent to noise); few-shot new image species score low on the open-set detector.
- `42/42` pytest, `ruff` clean.

## 2026-12-23 — Stress test in an unseen environment: SmartWilds (Ohio), no labels (`reports/smartwilds_stress/summary.json`)
- SmartWilds retry download running (`--retry-failed`); 7,087 camera frames + 100 audio on disk at test time.
- `predict` on 1,000 random frames + 100 recordings (4.2 min, GPU).
- Images: only **8 / 1,000 (0.8 %)** forced into a known (Western Ghats) species; 623 unfamiliar, 369 noise. Manual check of 4 of the 8: bovid→gaur (0.88), deer→sambar (0.83), distant animal→Russell's viper (0.72), bovid→Bengal monitor (0.32) — all wrong species, 2 of 4 right family; 3 of 8 had classifier confidence ≈ 0.3.
- Noise gate off-domain: 25 % of MegaDetector-empty frames called unfamiliar biological; 15 % of animal frames sent to noise.
- Audio: 47 / 100 recordings labelled known (45 green frog, 2 bullfrog). Perch 2's own 14,795-class classifier agrees in only 10 / 47 and hears mostly birds (robin, mourning dove, yellowthroat, song sparrow) → **audio open-set leaks for bird-dominated soundscapes** (birds are not in our audio known set). Main weakness found.
- Nothing tuned on SmartWilds (no labels); fixes must be chosen on val.

## 2026-12-23 — Fixes after the SmartWilds stress test (all thresholds chosen on val)
- Correction: the stress test was reported as a pass for photos. It was not: SmartWilds has no labels, so only the 8 "known" photos could be judged, and all 8 were wrong species.
- **Audio — Perch agreement gate** (`ooty_ml/perch_check.py`): a clip is `known X` only if in some 5 s window Perch 2's own top-3 (of 14,795 classes) contains X; else `unfamiliar_biological` (`perch_disagrees`). 29/30 known species covered (not *Magicicada cassini*). Map + `top_k` written by T9 (`openset/perch_species_map.json`, `thresholds.yaml`). Val via predict: known right-and-known `0.793 → 0.782`, unknowns flagged `0.814 → 0.838`. SmartWilds: recordings called a known species `47 → 12`; the 12 left are windows where Perch independently hears green frog / bullfrog. Note: val has no bird soundscapes, so top-3 vs top-5 was chosen with SmartWilds in view; SmartWilds is no longer an independent audio check for this rule.
- **Images — minimum classifier confidence for "known"**: T9 picks the strictest `min_known_prob` costing ≤ 0.2 pt on val → `0.6` (val cost 0.1 pt). SmartWilds wrong known photos `8 → 5`; the 5 left are look-alikes of the same family (bovid → gaur 0.88, deer → sambar ×3 0.80–0.83) plus a distant animal → Russell's viper (0.72).
- **Images — MegaDetector ≥ 0.70 never noise**: no cost on val; did not change SmartWilds (missed animals there have MD 0.24–0.66). Manual check: an IR deer at MD 0.66 still sent to noise; an empty daytime frame still called unfamiliar. Val (114 noise frames, mostly not camera traps) cannot tune this; needs a labelled camera-trap empty-frame set.
- Val end to end: `reports/val_fix/metrics_via_predict.json` (+ `merged.parquet` with truth per file). `evaluate --via-predict` now saves `merged.parquet`; `predict` adds `perch_top` (audio) and `md_conf` (images). Previous open-set folder: `openset.bak-20261223b`. `43/43` pytest, `ruff` clean.

## 2026-12-23 — Tree + loop design (steps 1–4, each kept only if it beats the current model on val)
Final val via predict: `reports/val_tree_loop/metrics_via_predict.json` (vs `reports/val_fix/`). Known end-to-end unchanged (audio 0.782, image 0.718).

**Bugs found and fixed on the way**
- 866/1622 val image outputs had class/family = the string `"nan"`: iNat rows carry no taxonomy. `ooty_ml/taxonomy_table.py` fills the 16 image species (GBIF style, reptiles = class Squamata) and treats NaN/"nan" as missing.
- The same species has different keys in the two heads (`sus_scrofa`/`wild_boar`, `funambulus_palmarum`/`palm_squirrel`, `duttaphrynus_melanostictus`/`asian_common_toad`); sound-vs-camera checks compare scientific names (`crosscheck.canonical`).
- Meta CSV matched on bare file names; names repeat across folders → match full path first, name only if unique.

**Step 1 — early stop, feature cache, image batching** (`ooty_ml/extract.py`; predict = extract → decide)
- Cache: one `.npz` per file content (SHA-1) + encoder tag under `ooty-cache/feature_cache`. Image batching: load / crop / quality in a thread pool, BioCLIP on batches of 32.
- Val predict, cold: `≈500 s → 289 s`; warm cache: `52 s`. Audio outputs identical; image 1 bucket change (the MD ≥ 0.70 rule), max prob diff 0.04 (batched fp16). KEPT.
- Early stop (long audio stops once a Perch-confirmed known is ≥ p): 0.99 saves 7 %, buckets identical, unknown AUROC −0.001 → kept only as opt-in `--early-stop`, off by default.
- `evaluate_cached` (val only): same features + decision code as predict, in-process, ~1 min; `score_merged` split out; new metric `placement_on_flagged.class_acc`.

**Step 2 — animal-group step** (`ooty_ml/groups.py`, `python -m ooty_ml groups`, params `models/ooty_ml/groups/params.json`)
- Group heads: logistic regression on train embeddings (known + aux; BirdCLEF = Aves). Val group accuracy audio known 0.951 / unknown 0.899.
- Stops: group without known species (audio: birds) → `unfamiliar_biological` (`group_without_known_species`); specialist unsure (`tau_spec` audio 0.4, image 0.6 = old min_known_prob) → unfamiliar of that group. Group places unfamiliar files (class; image family only among that class's families).
- Val: audio unknowns flagged `0.838 → 0.846`, macro-F1 `0.873 → 0.875`; unfamiliar class placement audio `0.84 → 0.88`, image `0.33 → 0.89`, image family `0.18 → 0.30`; audio family `0.444 → 0.431`. KEPT.
- Species specialists (choose species only inside the group): audio e2e `0.782 → 0.769`, image no change → NOT kept (`specialist: false`). `tau_group` > 0 only cost → 0.
- BirdCLEF field soundscapes (`soundscape_demo`, never trained on): 29/30 → "unfamiliar bird". SmartWilds: group head calls 90/100 recordings frogs (Perch: 79 birds) — domain shift the val set cannot show.

**Step 3 — cross-check loop** (`ooty_ml/crosscheck.py`, `python -m ooty_ml context`, `predict --meta`, params `models/ooty_ml/context/params.json`)
- Perch group cross-check for flagged audio (placement only, weight 0.25): class placement `0.880 → 0.895`, family unchanged. KEPT. SmartWilds unfamiliar placed as birds `2 → 14 / 86`.
- Season (month histogram per species from train): audio tau 0.01 flags unknowns `0.846 → 0.883` but known right `0.782 → 0.769` (> 1 pt) → OFF (switch in params); image loses → OFF.
- Place: km to nearest training record. Val unknowns have no coordinates, so it cannot be tuned → flag only (`ecology_flag = far_from_known_records`, 1500 km); 0/439 right image knowns flagged. SmartWilds with the park location: flags gaur and Russell's viper (> 11,000 km); sambar/audio have no training coordinates.
- Sound vs camera (files sharing `event_id`): disagreement → the more confident call stands, the other becomes `ambiguous`; one known + other's closest = same species → promoted (`confirmed_by_other_modality`). Simulated val events (4 shared species, disjoint pairs, 3 seeds): wrong known `6 → 1`, known right `0.63–0.65 → 0.75`, unknown flagged unchanged; 0/800 wrong promotions on unknown pairs. KEPT. Caveat: no real paired recordings exist.
- Habitat: not checked — no species-habitat data in the project.

**Step 4 — explanations** (`ooty_ml/explain.py`): columns `decision_path` and `why`, built only from the row and the model's thresholds. Val: predictions identical; 2718/2718 explanations match the bucket (`check_explanations`). Never claims a Perch double-check for the species Perch lacks.

Other: `intake` now copies `groups/` and `context/`, and turns the group step off for a modality that gained new species (no group label yet). `predict` output adds `group`, `group_prob`, `group_perch`, `season_p`, `range_km`, `event_id`, `cross_check`, `decision_path`, `why`. Tests: `50/50`, ruff clean. Nothing committed.

## 2026-12-23 — Place / season / habitat completed (`context-data`, `context`, `ooty_ml/context_model.py`)
- Data (online once, `python -m ooty_ml context-data`): GBIF wild records (no zoo/museum/fossil) for the 52 known + 8 val-unknown species — 23,090 points spread over up to 40 countries, plus exact month counts per country over all records; RESOLVE Ecoregions 2017 for habitat (biome). Stored in `ooty-cache/bronze/context/`.
- Model (`python -m ooty_ml context`): per species points = GBIF build half (even occurrence keys) + train coordinates, isolated points dropped; season from month counts of countries within 1,000 km of the file (else all); habitat = share of records in the file's biome.
- Honest val test: each val file gets its own coordinates if it has them, else a held-out GBIF record (odd keys) of its true species; thresholds tuned on one half of val files and scored on the other.
- Kept: audio place 500 km (known −0.2/−0.8 pt, unknowns flagged +12 pt); image place 1000 km + season 0.005 (known −0.5/−0.1 pt, unknowns +2.1/+1.5 pt). Audio season/habitat passed alone but add only +0.5 pt on top of place and the three together cost −1.1 pt on one half → flags only. Image habitat: no gain on one half → flag only.
- Rules act only when `predict --meta` gives location / date; `evaluate --via-predict` (no meta) is unchanged.
- SmartWilds with the park location: all 5 wrong photo names (gaur, sambar ×3, Russell's viper) → `outside_known_range`; the 12 frog calls stay (green frog / bullfrog records 220–240 km away, plausible in Ohio).

## 2026-12-23 — (a) Look-alike photos (`ooty_ml/lookalikes.py`, `python -m ooty_ml lookalikes`)
- 1,760 wild iNaturalist research-grade photos (CC0/CC-BY/CC-BY-NC, via GBIF; `bronze/lookalikes/manifest.csv` keeps licence + creator): bank species white-tailed deer, red deer, fallow deer, American bison, cattle, goat (960 photos); held-out species mule deer, elk, Père David's deer, European bison, sheep (800, never in the bank).
- Rule: an image called known whose 10 nearest neighbours (known train bank + look-alike bank) are ≥ 50 % look-alikes → `unfamiliar_biological` (`looks_like_non_target_species`), placed in the look-alike's family. k/tau chosen on val + a tuning half of the bank species' photos.
- Held-out look-alike species wrongly called known: `22.4 % → 1.4 %` (via predict; mule deer 59 % → 0 %). Val: known right `0.718 → 0.716` (2 files), unknowns unchanged (val has no deer/bison). SmartWilds without location: wrong photo names `5 → 1`. KEPT. Backup: `openset.bak-20261223-prelookalike`.

## 2026-12-23 — (b) Empty-frame filter from SmartWilds frames (`ooty_ml/scene_change.py`) — NOT KEPT
- Problem: on SmartWilds, MegaDetector puts weak boxes on stumps/logs; 38 of 71 hand-labelled empty frames (camera TW03) were called "unfamiliar animal".
- A plain "weak box = empty" rule is out: 8–23 % of real val animals also have weak boxes.
- Tried: compare the box with the camera's neighbouring frames; nothing changed → empty. On TW03 (106 frames labelled by eye): empties caught 33 → 57 of 71, animals lost 0; val: fires on 0 images.
- Failed the check on the other camera (TW01, not used for tuning): of 56 frames it removed, ~23 had a real deer/elk standing still in the box (a still animal looks like "no change"). So it is switched off (`noise_gate/scene_change.json` enabled=false; code kept, off by default). Backup: `noise_gate.bak-20261223-prescene`.
- Next idea (not started): needs labelled frames from many cameras, and a check that uses the animal's look (crop embedding) not only motion.

## 2026-12-23 — Final test round, merge with upstream, PR
**Tests (all pass):** ML tests 55/55 · backend tests 80 passed, 1 skipped (upstream's own lock file, separate env) · ruff clean on `ooty_ml`, `tests` and all of `backend/` (check + format).
**Val via predict** (`reports/val_final/` vs `reports/val_tree_loop/`): identical except image known right 0.7182 → 0.7160 (2 photos the look-alike rule now rejects), image bucket F1 0.7214 → 0.7206. After the merge the same run gives the same 54 numbers exactly.
**SmartWilds (with park location) and bird soundscapes** (`reports/smartwilds_stress/final_summary.json`): photos — 0 wrongly named (nothing there is on our list) · bird soundscapes — 29/30 placed as bird · still wrong: SmartWilds sounds are mostly placed as "frog" (78/100) and many horse/deer photos as "reptile" group — the group step does not carry over to US recordings/cameras yet.

**Merge conflicts (upstream/main → ml-trial), how each was solved — both sides kept:**
- `ooty_data` package: upstream moved it to `backend/ooty_data` (silver/, gold/); ours was at the root (downloaders: sources/, core/, build/, cli.py, doctor.py). Kept upstream's layout and moved ours inside it. `python -m ooty_data` runs upstream's `silver`/`organiser`/`gold`; every other command goes to our extraction CLI. Our two clashing commands were renamed: `silver` → `ml-silver`, `organiser` → `organiser-ingest`. Our moved code was formatted and fixed to pass backend's stricter lint rules (no behaviour change). Run from the repo root with `PYTHONPATH=backend` (as upstream's Makefile does); `ooty_ml` finds it by itself.
- `Makefile` (both added one): upstream's targets kept as they are; ours appended (`health` → `data-health`); `make test` / `make lint` now run both suites.
- Docs moved to `docs/` and `frontend/frontendDocs/` (upstream); our D10–D12 source specs moved with them. Six doc conflicts (dataExtraction README, research.md, frontend plan, data contract, frontend README, fixtures) were combined line by line: our Dataset Plan v5 species scope + upstream's new paths and new sections (e.g. strategy types/endpoints). Checked: no line upstream added was lost.
- PRs #5 and #6: all their commits are inside `ml-trial`, so the new PR replaces both (not closed — waiting for your OK).

### Plain-language summary
The model now says "I don't know this one" much more honestly. Birds are no longer called frogs; photos of deer, bison, cattle and goats from outside India are recognised as "not on our list" (wrongly named 22 % → 1.4 %); every answer comes with a short "why"; place, season and sound-vs-camera checks catch wrong names (on SmartWilds every wrongly named photo is now caught). The new empty-frame idea was tested and dropped because it hid animals that stood still. Known-species accuracy on val is unchanged (within 0.2 pt). Still to fix: placing unfamiliar animals into the right group on foreign data (US frogs/horses), and the empty-frame filter (needs labelled frames from many cameras).

**PR:** https://github.com/veereshmulge0808/OotyHacks/pull/7 (from `MONISHDEV1234:ml-trial`, mergeable). Waiting for your OK to close #5 and #6 as replaced.
