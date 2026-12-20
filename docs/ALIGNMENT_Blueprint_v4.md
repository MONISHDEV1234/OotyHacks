# Alignment — Team Blueprint v4 + Data Extraction Plan ↔ Research Docs

**Source of truth:** *Data & Training Blueprint v4* (data, splits, training, evaluation) and the *Data Extraction Plan* (steps E0–E12).
The research docs in `docs/research/` and `docs/features/` give the background. Where they differ, **the Blueprint wins** unless marked *proposed addition*.

---

## 1. What the Blueprint fixes (adopted as-is)
| Area | Blueprint v4 decision |
|---|---|
| Encoders | Perch 2.0 (ONNX, 1,536-d, 32 kHz / 5 s) + MegaDetector → BioCLIP 2 (768-d), frozen, fp16 |
| Audio data | **Superseded by [Dataset Plan v5](DATASET_PLAN_v5_Wildlife.md):** frogs, mammals (no bats) and insects from AnimalCLAP + InsectSet459 + GBIF India sounds; birds only as auxiliary outliers; the 150 BirdCLEF Western Ghats soundscapes are kept (120 self-training / 30 demo) |
| Image data | **Extended by v5:** WCS + SWG + Small Animals camera traps + iNat India photos of ~25 mammals, reptiles and amphibians; 600 noise frames |
| Noise bank | ESC-50 regrouped (abiotic/human vs out-of-taxon animal probes) |
| Registry / priors | GBIF Nilgiris box (748,666 rows, DOI) + IUCN + DEM elevation; **v5:** GBIF density per class replaces the bird-only BirdNET Geomodel |
| Pipeline | bronze → silver → gold; pandera schemas; GBIF name matching with trap flags; SHA-256 + pHash + embedding de-dup; cleanlab label audit; Data Health report |
| Self-supervised part | Two rounds of soundscape pseudo-labelling (BirdCLEF 2024 winners' recipe) |
| Open-set | Pick the score *per modality on validation unknowns* (MSP, cosine kNN, relative Mahalanobis audio-only, NCM-Agreement); four buckets |
| Calibration | Audio: temperature → per-class Platt. Images: temperature + sequence logit averaging |
| Fusion | Evidential (TMC, Dempster–Shafer) × QMF energy reliability × data quality; missing modality = zero evidence; conflict mass → Ambiguous; **location prior applied after, flag-only** |
| Discovery | GCD semi-supervised k-means (main) vs HDBSCAN (comparison); scored by ACC(All/Old/New), AMI |
| Taxonomy + traits | 1-h A/B: AnimalCLAP vs BioLingual on family/genus prompts; traits via `species_traits.csv` |
| Explanations | Nearest references, occlusion maps → playable masked audio, feature deltas, Adaption-tuned explainer text + Tamil |
| ARL | Idea kept (trust the reliable modality) via QMF at inference; method **not used** (needs paired joint training) |
| Organiser data | 12:00 intake, 2-h time box, same pipeline |

> **Update (v5):** the team decided to train on **camera-visible wildlife** (mammals, reptiles, amphibians) plus **insects** in audio, instead of birds. See [DATASET_PLAN_v5_Wildlife.md](DATASET_PLAN_v5_Wildlife.md) §7 for what must change in the two PDFs.

## 2. Changes made to our research and feature docs
| Our earlier doc said | Now (per Blueprint) | Why |
|---|---|---|
| FINCH log-linear gated fusion (F4) | **TMC + QMF** evidential fusion. FINCH stays as an *optional ablation* for the location-prior weight only | Blueprint evidence: TMC handles missing views and measures conflict directly |
| DINOv3 + HDBSCAN for image clustering (F6, Topic 5) | **BioCLIP 2 / Perch embeddings + GCD k-means**; DINOv3 and HDBSCAN as comparisons | BioCLIP 2 beats DINOv3 on camera traps; Kather et al.: self-supervised audio encoders cluster worse |
| Mahalanobis for images (F5) | **No Mahalanobis on BioCLIP 2** (degrades on CLIP-pretrained backbones); relative Mahalanobis for audio only | ViT OOD study (2024) |
| TaxaBind / NatureLM-audio as core | **Not core** (stretch / reference only) | No evidence they beat Perch/BioCLIP here; integration risk in 24 h |
| Single held-out unknown set | **Three-way split** (known / val-unknown / test-unknown) | Tuning on test unknowns would be leakage |

## 3. Proposed additions — differentiators from STRATEGY.md that fit on top of v4
None of these change the data or training plan. They reuse the same embeddings, heads and buckets.

| Differentiator | Fits v4 how | Extra cost |
|---|---|---|
| ★1 **Discovery Loop** (label 3–5 → probe → retro-scan) | Prototype/logistic heads on cached Perch/BioCLIP 2 embeddings already train in minutes (§6 step 2) | UI + ~50 lines |
| ★2 **Conformal prediction sets** | Runs on the calibrated scores (§6 step 5); calibrate on the *val* split, grouped by recordist/location so exchangeability roughly holds. Set size feeds the Known/Ambiguous bucket; ∅ → Unfamiliar | ~50 lines + coverage plot |
| ★3 **Soft prior, flag-only** | Already the Blueprint rule ("location prior applied after, flag-only"), so just make it visible: "out-of-range → possible range shift" | UI only |
| ★4 **Cross-modal candidate taxa** | Extends v4's taxonomy-space corroboration ("both say Felidae") with site/time co-occurrence | Medium |
| ★5 **Discovery Dossier** | Uses the Adaption-tuned explainer + Tamil (sponsor track) with facts from D3/D6 | Low |
| ★6 **Robustness Lab** | Interactive version of §7's robustness protocol (SNR 20/10/5/0 dB, severity 1–3, modality drop) | Low |
| ★7 **Ecosystem Pulse** | Uses ESC-50 human-noise classes from the noise gate → anthropophony alerts; IUCN weight already in the priority score | Low |

## 4. Review findings on the two PDFs (please check)
1. **Name reference:** Blueprint v4, §1 source table, row 2 names an AI tool as the author of dataset plan v2. Since nothing AI-related should appear on GitHub, rename it to "dataset plan v2" in the source document before exporting again or committing the PDF.
2. **Workspace path conflict:** both PDFs use `~/Projects/WORK/ooty/` (and say a `.env.example` was already created there). That folder **does not exist** on this machine. The project folder is `~/Downloads/OotyHacks/`. Decide on one; the default is OotyHacks, using the same `ooty_data/`, `config/` and `data/bronze|silver|gold` layout.
3. **Storage budget mismatch:** §3 says "≈ 4.5 GB, within the 5 GB budget", but the §10 table totals **≈ 5.8 GB** once AnimalCLAP + BioLingual weights (1.25 GB) are added. The extraction plan says ≈ 4.3 GB data + ≈ 4 GB weights. Agree on one budget (the disk check needs ≥ 20 GB free anyway).
4. **Clip count:** the extraction plan has ≈ 2,000 clips at the §5 caps, while v4 budgeted up to 3.7k. Fine, but state which one is final in the split sign-off.
5. **Sample-rate paths:** Perch 2.0 takes 32 kHz / 5 s, AnimalCLAP takes **48 kHz / 10 s**. Keep the original audio in bronze and resample per model; don't resample once to 32 kHz and reuse it.
6. **Conformal + grouped splits** (if ★2 is adopted): calibrate on the validation group split, never on test. Report empirical coverage per near/far unknown group.
7. **Endemic photos vs trap frames:** the 4 iNat endemics are `domain=photo` inside the *known* set. The model may learn "photo style = endemic". Report their accuracy separately (the Blueprint already plans this). Consider adding 1–2 degraded copies (IR greyscale, blur) at train time.
8. **Leakage caveat:** good, and it should stay on the slides. Pretrained encoders may have seen our "unknown" species.

## 5. Open decisions for the team
- Workspace folder: `~/Downloads/OotyHacks` (current) or `~/Projects/WORK/ooty`?
- Approve the P1 differentiators (Discovery Loop, conformal sets, Robustness Lab) as additions to v4 §6?
- Confirm the storage budget and final clip cap.
- Ask the organisers: is pre-downloading public data allowed, and are pretrained models allowed?
