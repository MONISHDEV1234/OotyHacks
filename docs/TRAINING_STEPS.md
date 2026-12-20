# Model Training — Step by Step

Follows **Blueprint v4 §6–§8**, plus the P1 differentiators from STRATEGY.md (marked ★).
Principle: **encoders stay frozen.** We train only small heads on cached embeddings, so every step takes minutes and can be **re-run on the organiser data at 12:00**.

```
T0 setup → T1 data frozen → T2 embeddings → T3 label cleaning → T4 audio heads → T5 image heads
→ T6 noise gate → T7 calibration → T8 self-training (loops to T4/T7) → T9 open-set thresholds
→ T10 ★conformal → T11 fusion → T12 taxonomy+traits → T13 discovery clustering
→ T14 ★Discovery Loop → T15 evaluation → T16 organiser-data retrain → T17 export
```

> API names in code sketches marked `# verify` must be checked against the installed package in E0.

---

## T0 — Environment & weights (before the event)
- **Do:** run Extraction Plan E0 + E10. RTX 5050: driver ≥ 570, PyTorch **cu128**, fp16 inference.
- **Weights:** Perch 2.0 (ONNX via `bioacoustics-model-zoo`), MegaDetector v6 (MIT/Apache variant), BioCLIP 2 (`open_clip`), AnimalCLAP, BioLingual.
- **Check:** each encoder embeds one sample; `torch.cuda.get_device_name(0)` shows the RTX 5050.

## T1 — Data ready and splits frozen
- **Input:** silver layer (validated, name-matched, de-duplicated). Splits signed off at E1b; their hash is in `manifest.json`.
- **Splits (Dataset Plan v5):** targets are **mammals, reptiles, amphibians (images + audio) and insects (audio)**. One role per species across modalities; ~25 known (some image-only, e.g. all reptiles; some audio-only, e.g. insects), 4–5 val-unknown per modality, 8 test-unknown per modality (near/far, incl. Western Ghats endemics), birds + US herps as auxiliary outliers, 600 noise frames. Known species split 60/20/20, grouped by **recordist** (audio) or **camera location** (images).
- **Check:** Extraction Plan §7: no species in two roles, auxiliary set genus-disjoint, no cross-split duplicates.

## T2 — Extract and cache embeddings (once)
| Modality | How | Output |
|---|---|---|
| Audio | Original files → resample **32 kHz** → 5 s windows, 2.5 s hop → Perch 2.0 → 1,536-d; also keep Perch's own logits (used in T3) | `gold/emb/audio_perch.f16.npy` + `audio_index.parquet` (file, t_start, split, labels) |
| Audio (taxonomy head) | Original → **48 kHz, 10 s** windows → AnimalCLAP / BioLingual | `gold/emb/audio_clap.f16.npy` |
| Images | MegaDetector (conf ≥ 0.2) → crop each animal box (+10 % margin) → BioCLIP 2 → 768-d; empty frames get a `no_detection` row | `gold/emb/img_bioclip.f16.npy` + `img_index.parquet` (frame, box, seq_id, location) |
| Quality | Audio: SNR, clipping, rain/wind energy. Image: Laplacian blur, brightness, IR flag, box coverage | `gold/quality_*.parquet` |
| Degraded copies | Test images at severity 1–3 (IR, blur, occlusion, low-res, JPEG); audio mixed with ESC-50 noise at 20/10/5/0 dB, fixed seed | Same format, `variant` column |

```python
# Audio: Perch 2.0 via bioacoustics-model-zoo           # verify class/method names
import bioacoustics_model_zoo as bmz
perch = bmz.Perch2()                                     # ONNX on CPU, or GPU build
emb = perch.embed(file_list)                             # 5 s windows → 1,536-d

# Images: BioCLIP 2 via open_clip                         # verify hub id
import open_clip, torch
model, _, preprocess = open_clip.create_model_and_transforms("hf-hub:imageomics/bioclip-2")
model = model.half().cuda().eval()
with torch.no_grad():
    feats = model.encode_image(batch.half().cuda())      # → normalise, save as float16
```
**Time:** ~30–60 min total. Everything after this reads only the `.npy` files.

## T3 — Clean the labels
1. **Weak-label chunk filter (audio):** for species Perch 2.0 has a class for, keep a 5 s chunk only if Perch's top-k (k = 5) includes the clip's label (BirdCLEF 2024 1st-place trick, +0.012). For frogs/mammals/insects Perch doesn't cover, keep chunks whose energy is above the clip's noise floor (activity detector).
2. **Soft targets:** primary label = 1.0, secondary labels = 0.5 *(proposed value; tune on val)*.
3. **cleanlab:** 5-fold out-of-fold probabilities from a quick logistic head → `find_label_issues` → review the top issues; drop confirmed errors.
4. **Images:** re-check WCS frames with MegaDetector. Sequence-labelled frames with no detection become **noise**, not the species. This is our live "inconsistent annotations" example.
- **Output:** `gold/labels_clean.parquet` + a list of issues for the Data Health page.

## T4 — Train the audio heads (known species)
- **Head A, multi-label logistic:** a linear layer 1,536 → K_audio (audio-known frogs, mammals, insects; no bats), BCE loss with `pos_weight` for class balance, AdamW, lr 1e-3, weight decay 1e-4, ~30 epochs, early stopping on val macro-F1.
- **Head B, prototype:** class-mean embeddings (L2-normalised); score = cosine to each prototype. No training.
- **Outlier exposure:** windows from the auxiliary species (Western Ghats **birds** + non-target insects) are added with **all-zero targets**, which pushes the sigmoids down on non-target animals (Open-Insect).
- **Ensemble:** average of A and B (scaled). Used as the teacher in T8.
- **Check:** val macro-F1 and cmAP; per-class recall table.

```python
head = torch.nn.Linear(1536, K_audio).cuda()
loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=pos_w)   # pos_w = neg/pos per class
# X_train: known + auxiliary (aux targets = zeros); Y: soft targets
```

## T5 — Train the image heads (known species)
- **Head:** logistic regression 768 → K_image (Western Ghats mammals, reptiles, amphibians), class-balanced (`class_weight="balanced"`), train on crops.
- **Prototype head:** as in T4 (also used later by NCM-Agreement).
- **Augmentation:** train on embeddings of the original crops **plus** IR-greyscale, blur and low-resolution variants (especially for the iNat `domain=photo` classes: endemics, reptiles and amphibians, so the head doesn't learn "photo style = species"). Test herps also on real trap frames (Small Animals, SWG monitor).
- **Outlier exposure:** an extra "other" class trained on auxiliary or non-Western-Ghats WCS species that are genus-disjoint from the unknowns.
- **Sequence aggregation:** average logits across the frames of one trap sequence (10 s gap rule).
- **Check:** val macro-F1, plus accuracy per quality bucket and per domain (trap vs photo).

## T6 — Train the noise gate
- **Audio:** logistic regression on [Perch embedding + quality features]: **biological** (frog/mammal/insect windows, auxiliary birds, ESC-50 animal classes, crickets, chirping_birds) vs **abiotic/human** (other ESC-50 classes). **Insect choruses are broadband and look like rain on spectral flatness**, so the gate must learn them as biological. Use periodicity/pulse-rate features, not flatness alone. Train on ESC-50 folds 1–4, test on fold 5.
- **Images:** MegaDetector confidence + quality features → animal vs empty/false trigger (WCS empties + night frames).
- **Bonus:** keep the human-sound sub-classes (chainsaw, engine, etc.) as labels → anthropophony alerts (★7).
- **Check:** noise precision/recall; % of out-of-taxon probes routed to "unfamiliar biological" instead of noise.

## T7 — Calibrate
- **Audio:** one global temperature T on val, then **per-class Platt scaling** (`a·logit + b`) for classes with ≥ 5 val positives. Perch 2.0 tends to be slightly under-confident.
- **Images:** temperature scaling (camera-trap models tend to be overconfident, optimal T > 1), applied after sequence averaging.
- **Save:** `models/calib/{audio,image}.json`.
- **Check:** ECE and a reliability diagram before/after.

## T8 — Self-training on soundscapes (the self-supervised requirement)
1. Run the T4 ensemble (after calibration) on the **120 Western Ghats training soundscapes** (the other 30 stay held back for the demo). Favour dusk/night windows, where frogs, insects and mammals call. Bird-dominated windows go to the auxiliary/other target.
2. Keep a window as a pseudo-label only if it is **calibrated-confident** (e.g. p ≥ 0.5, tuned on val) **and in-distribution** by the open-set score from T9 (a first pass with MSP is fine).
3. Use soft pseudo-labels; mix them into training at **25–45 %** of each batch.
4. Retrain T4 → recalibrate T7. **Round 2:** repeat once with the improved head.
- **Check:** val macro-F1 for round 0 vs 1 vs 2 (an ablation slide). Stop if round 2 doesn't improve. Weak filtering amplifies the teacher's errors.

## T9 — Choose the open-set score and thresholds (validation unknowns only)
- **Candidates per modality:** calibrated MSP · cosine kNN (k = 10) to known training embeddings · relative Mahalanobis (**audio only**) · NCM-Agreement (images, BioCLIP 2).
- **Selection:** compute AUROC of known-val vs **val-unknown** for each candidate → choose the best per modality. **Never look at test unknowns here.**
- **Four buckets:** noise gate first → then thresholds τ_known / τ_unknown on the chosen score, with a middle band → Ambiguous. Pick τ for, e.g., ≤ 5 % false-known rate on val-unknowns while keeping known recall.
- **Save:** `models/openset/thresholds.yaml`.

## T10 — ★ Conformal prediction sets
- **Calibration set:** known-val samples (grouped split, so exchangeability roughly holds).
- **Score:** `s = 1 − p̂(true class)` (from calibrated probabilities). Take q̂ = the ⌈(n+1)(1−α)⌉/n quantile, with α = 0.1.
- **At inference:** set = {y : p̂(y) ≥ 1 − q̂}. Size 1 → Known; ≥ 2 → Ambiguous; ∅ (combined with the T9 score) → Unfamiliar.
- **Audio is multi-label:** apply it per detected event (top event per window) or class-conditionally per class.
- **Check:** empirical coverage on the known test split ≈ 90 %; report set-size distribution and coverage for near vs far unknowns.

## T11 — Fit the fusion (TMC + QMF)
- **Evidence:** convert each modality's calibrated output to non-negative Dirichlet evidence (e.g. `e = exp(clamp(logit))`), α = e + 1, uncertainty u = K / Σα.
- **Common label space:** the frame is the **union of known classes + other**. Some species are known in both modalities (Asian common toad, wild boar, muntjac, sambar, palm squirrel), some image-only (all reptiles, most endemics), some audio-only (insects, some frogs). A modality gives zero evidence for classes it doesn't model, so its mass goes to uncertainty and the other modality decides.
- **Weights:** `w_m = q_m · (1 − λ · Ũ_m)` (quality × QMF energy uncertainty); scale the evidence by w_m.
- **Combine:** Dempster's rule (from the TMC code). A missing modality is vacuous. Conflict mass > τ_c → Ambiguous.
- **Fit λ and τ_c:** grid search on SmartWilds (real synchronised data) + simulated pairs, minimising NLL / maximising accuracy with low ECE.
- **Location prior:** applied **after** fusion, **flag-only**: GBIF Nilgiris density per class (Mammalia/Reptilia/Amphibia/Insecta) + DEM elevation; SINR (all iNaturalist taxa) as stretch.
- **Simulated pairs (resolved by v5):** pair an image and an audio clip of the **same shared species** (toad, boar, muntjac, sambar, palm squirrel) to fit λ and τ_c, plus SmartWilds real pairs. Re-fit on organiser data at 12:00 if it is paired.

## T12 — Taxonomy placement + traits
1. **A/B (1 h):** AnimalCLAP vs BioLingual on **val-unknowns**, with family/genus text prompts only (no species names), using Western Ghats frog, mammal and insect family/genus lists (Rhacophoridae, Nyctibatrachidae, Micrixalidae, Dicroglossidae, Bufonidae, Sciuridae, Cervidae, Gryllidae, Tettigoniidae, Cicadidae…). Also A/B Perch 2.0 vs AnimalCLAP **as the main audio embedding** on the val split (Perch's clustering evidence was bird-only). Metric: family top-1/top-3, genus top-1. The winner is kept.
2. **Traits:** a linear probe on the winner's audio embeddings → traits from `species_traits.csv` (activity pattern, habitat, …).
3. **Image side:** BioCLIP 2 zero-shot at family level. Audio/image family agreement → extra cross-modal support in the priority score.

## T13 — Discovery clustering (unknown bucket)
1. **Noise-subspace projection:** PCA on noise-bank embeddings (ESC-50 abiotic, WCS empties) → remove the top r components (r ≈ 5–10) from all embeddings.
2. **UMAP** (n_neighbors 15, min_dist 0.0, 32–64 dims for clustering, 2-D for the dashboard).
3. **GCD semi-supervised k-means:** known-class centroids fixed from labelled known embeddings; new centroids for the unknowns. Choose **k by Brent search** on held-out known-label clustering accuracy.
4. **HDBSCAN** as a comparison; keep whichever scores higher ACC(New) on val-unknowns.
5. **Cluster profile:** size, sites, time-of-day histogram, mean P(bio), spectral flatness, weather correlation, family guess (T12) → biological vs artefact tag.
- **Check:** ACC All/Old/New (Hungarian), AMI, per-cluster biological purity.

## T14 — ★ Discovery Loop (few-shot at runtime)
- **Trigger:** a user picks a cluster in the dashboard and confirms 3–5 examples (+ optionally rejects some).
- **Train:** logistic regression on the cached embeddings: positives = confirmed, negatives = known-class samples + rejected ones. Takes seconds.
- **Retro-scan:** score the whole embedding archive → new detections above the val-chosen threshold → shown on map and timeline.
- **Register:** add the class prototype to the known set (the open-set step T9 now treats it as known).
- **Rehearsal:** practise on a Discovery Loop demo species (Horsfield's spiny lizard, a Nilgiri endemic with 37 photos, or Western Ghats bush frogs *Raorchestes* in audio) so the demo shows "unknown → learned → 23 past detections".

## T15 — Final evaluation (test split, once)
Run only after every choice is frozen. Report per Blueprint v4 §7:
- **Known species:** macro-F1, top-1, cmAP, per-class recall.
- **Unknowns:** AUROC, FPR@95TPR, OSCR, false-known rate, **near vs far** separately.
- **Noise:** precision and recall of the Noise bucket.
- **Robustness:** curves over SNR 20/10/5/0 dB and image severity 1–3.
- **Missing modality:** fused vs single-modality results.
- **Fusion ablation:** static / QMF / TMC / TMC + QMF.
- **Taxonomy:** family/genus placement.
- **Discovery:** GCD ACC, AMI.
- **Uncertainty:** ECE, ★ conformal coverage.
- **Ablations:** pseudo-labels, chunk filter, outlier exposure, noise projection, location prior, GCD vs HDBSCAN.
- **Leakage caveat on the slide:** "unknown to our heads", not necessarily to the pretrained encoders.

## T16 — Organiser data at 12:00 (2-hour time box)
First run the **zero-shot transfer test** on all their labelled data with the model unchanged (DATA_FETCH.md §1, B1). Then split their data **by site/recorder/camera** into adaptation (~20–30 %) and held-out organiser test (~70–80 %), and run the steps below on the adaptation part only (B2). Run the leakage check against our training data before either.
1. Ingest → bronze manifest → profile → name matching (≈ 20 min)
2. **T2** embeddings (≈ 30–60 min, start the GPU job immediately)
3. **T6** retrain the noise gate on *their* noise recordings first (their hardware)
4. Tabular acoustic features → LightGBM head → a third evidence source in T11
5. Re-run **T4/T5 → T7 → T9 → T10** on their labels (minutes each). If they provide no unknowns, create them with the T1 rules
6. Re-fit **T11** if their audio and images are paired
7. Re-run **T13**, then refresh the dashboard

## T17 — Export for the dashboard
```
models/
  heads/{audio,image}_{logreg,proto}.pt
  calib/{audio,image}.json
  openset/thresholds.yaml        conformal/qhat.json
  fusion/{lambda,tau_c}.json     taxonomy/{winner,traits_probe}.pt
  discovery/{umap,centroids}.pkl
gold/results/observations.parquet   # bucket, conformal set, scores, weights, cluster, priority
```
Plus a `models/registry.json` with the split hash, seeds and metric snapshot for reproducibility.

---

## Time budget (estimate, RTX 5050)
| Steps | Time |
|---|---|
| T2 embeddings | 30–60 min |
| T3–T7 | ~1 h |
| T8 (2 rounds) | ~45 min |
| T9–T10 | ~30 min |
| T11–T13 | ~1.5 h |
| T14 + rehearsal | ~1 h |
| T15 | ~45 min |
| T16 (organiser data) | 2 h time box |
