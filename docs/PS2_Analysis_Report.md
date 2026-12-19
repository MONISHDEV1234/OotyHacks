# Ooty Hacks 2026 — Mission 02 "Beyond the Canopy"
## Problem Statement Analysis Report

**Source:** `PS2_1.pdf` (2 pages)
**Domain:** Multimodal AI · Bioacoustics · Computer Vision · Open-Set Recognition · Ecological Intelligence

---

## 1. The problem in one paragraph

Build a **biodiversity discovery platform** that takes wildlife audio, camera-trap images and ecological/tabular data. It must do three things together:

1. **Recognise known species** from audio and images.
2. **Refuse to guess** when it sees something it doesn't know. Instead it flags the observation as *unknown biological*, *environmental noise* or *ambiguous*.
3. **Group the unknowns** into recurring patterns and rank them for scientists to investigate, with confidence scores and explanations.

All results appear in an interactive dashboard.

The key idea is **"avoid forcefully classifying unfamiliar observations into predefined species categories."** A normal closed-set classifier cannot score well here, no matter how accurate it is.

---

## 2. What the judges are actually scoring

| # | Evaluation criterion | What it really means | Where it is won or lost |
|---|---|---|---|
| 1 | Accuracy of known species recognition | Standard classification on audio and images | Pretrained backbones plus fine-tuning; macro-F1 on imbalanced classes |
| 2 | Effectiveness of unknown species detection | Open-set rejection quality | Calibrated scores, distance-based novelty detection, tuned thresholds |
| 3 | Multimodal data integration | Fusion is real, not two separate models side by side | Fusion that copes with missing and conflicting modalities |
| 4 | Noise resilience & uncertainty handling | Rejecting rain, wind and engine noise, blurred and empty frames | An explicit noise / empty class and quality gates |
| 5 | Quality of biological pattern clustering | Unknowns form meaningful, separable groups | Good embeddings, UMAP + HDBSCAN, cluster metrics |
| 6 | Explainability & scientific reasoning | *Why* the system said what it said | Saliency maps, nearest exemplars, ecological plausibility checks |
| 7 | Functionality & innovation | A working end-to-end demo | A polished dashboard and a clear demo story |

**Takeaway:** roughly four of the seven criteria are *not* about classification accuracy. Uncertainty, novelty, clustering and explainability decide the ranking.

---

## 3. Requirement breakdown (A–F + dashboard)

### A. Data preprocessing & integration
- **Audio:** resample to one rate (e.g. 32 kHz), mono, cut into fixed windows (3–5 s), log-mel spectrograms, loudness normalisation.
- **Images:** EXIF timestamp and camera ID, burst grouping, resizing, a quality score (blur from Laplacian variance, brightness, night/IR flag).
- **Tabular:** fix inconsistent labels (synonyms, taxonomy mismatches, typos), remove duplicates (hashes for files, keys for rows), impute or flag missing values. Missing should be its own value, never silently filled.
- **Integration:** join modalities on **location + time window** (site × hour). Audio and camera-trap data are almost certainly *not paired per individual animal*, so fusion has to happen at the **event or site-time level**.

### B. Acoustic & visual recognition
- **Overlapping signals:** treat audio as **multi-label** (sigmoid per species), not softmax. Optionally use source separation (e.g. MixIT-style) as a stretch goal.
- **Noise vs biological signal:** run a first-stage *"is this biological?"* detector, such as AudioSet-trained PANNs or YAMNet categories.
- **Multiple animals in a frame:** use a **detector first** (MegaDetector: animal / person / vehicle / empty), then classify each crop.
- **Low-quality or occluded images:** apply quality gating. Lower the confidence of poor images instead of trusting a blurry prediction.

### C. Multimodal intelligence
- **Late fusion** with calibrated per-modality probabilities is the robust choice for a hackathon. It handles missing modalities for free, because an absent modality simply contributes nothing.
- **Conflict resolution:** measure disagreement between modalities (e.g. Jensen–Shannon divergence). High disagreement goes to the *ambiguous* bucket and is surfaced in the UI.
- **Reliability weighting:** weight each modality by its quality score. A clean audio clip should outweigh a blurry night image.
- **Ecological plausibility:** multiply by a prior P(species | location, season, habitat, time of day) built from the reference/occurrence data. A nocturnal forest frog predicted at noon in dry grassland gets penalised and flagged.

### D. Self-supervised learning & pattern discovery
- Use **pretrained self-supervised or foundation embeddings** instead of training SSL from scratch. That doesn't fit in a hackathon budget.
  - Audio: Google Perch 2.0 / AnimalCLAP embeddings (frogs, mammals, insects).
  - Images: DINOv2 or BioCLIP embeddings.
- **Clustering:** reduce with UMAP, then cluster with **HDBSCAN**. It finds the number of clusters itself and labels outliers as noise, which suits discovery.
- **Biological vs artefact clusters:** label each cluster with its noise-detector score, spectral flatness and periodicity. Wind and rain are broadband and aperiodic; calls are tonal and structured.

### E. Open-set recognition (the heart of the problem)
Every observation gets one of **four outcomes**:

| Outcome | Rule (sketch) |
|---|---|
| **Known species** | High calibrated confidence **and** embedding close to a class prototype |
| **Unknown biological** | Biological detector says "bio" **but** far from all known prototypes / low energy score |
| **Environmental noise / false detection** | Bio detector says "not bio", or detector finds an empty frame |
| **Ambiguous / low confidence** | Middle-band confidence, or modalities disagree |

- **Techniques:** temperature-scaled softmax, energy score, Mahalanobis or kNN distance in embedding space, per-class thresholds.
- **Threshold tuning:** run a **leave-classes-out** experiment. Hide some known species during training and treat them as "unknowns" to set thresholds and measure AUROC. This is the strongest evidence you can show judges.

### F. Ecological intelligence & explainability
- **Distribution analytics:** species richness per site, activity by time of day, detections over time, co-occurrence.
- **Explanations:**
  - Grad-CAM on images.
  - Time-frequency highlights on spectrograms.
  - The top-k nearest known examples ("sounds most like X, but 2.3σ away").
  - The ecological prior's verdict.
- **Investigation priority score**, for example:
  `priority = novelty × P(biological) × cluster recurrence × ecological unusualness × data quality`.
  A recurring, clean, biological, unknown pattern at an unexpected site goes to the top.

### Dashboard (Section 5)
Required views:
- Species recognition results
- Spectrograms and audio playback
- Camera-trap gallery with bounding boxes
- Unknown-cluster explorer (UMAP scatter with play/view on click)
- Biodiversity trends and correlations
- Confidence and investigation-priority queue

---

## 4. Proposed system architecture

```
          ┌──────────── Ingestion & Cleaning ────────────┐
 Audio ──►│ resample · window · log-mel · quality score  │
 Images ─►│ EXIF/time · MegaDetector crops · blur score  │
 Tabular ►│ dedupe · taxonomy normalise · missing flags  │
          └──────────────┬───────────────────────────────┘
                         ▼
          ┌──── Stage 1: Signal gate ─────┐
          │ bio vs noise (audio)          │──► Noise / false-detection bin
          │ animal vs empty (image)       │
          └──────────────┬────────────────┘
                         ▼
          ┌──── Stage 2: Embeddings ──────┐
          │ Audio: Perch 2.0 / AnimalCLAP │
          │ Image: DINOv2/BioCLIP         │
          └──────┬──────────────┬─────────┘
                 ▼              ▼
      Known-species heads   Open-set scorer (energy + kNN/Mahalanobis)
                 └──────┬───────┘
                        ▼
          ┌──── Stage 3: Fusion ───────────────────────────┐
          │ calibrated late fusion × reliability weights   │
          │ × ecological prior · disagreement check        │
          └──────┬───────────────────────────┬─────────────┘
                 ▼                           ▼
        Known / Ambiguous             Unknown biological pool
                                             ▼
                               UMAP + HDBSCAN clustering
                                             ▼
                          Priority scoring + explanations
                                             ▼
                    Dashboard (FastAPI backend + React/Streamlit)
```

---

## 5. Hidden traps in the statement

1. **"Misleading environmental signals":** expect noise clips that *look* tonal (insects, machinery hum, frogs labelled as noise). An explicit noise class and spectral checks are mandatory.
2. **"Imbalanced species distributions":** report **macro-F1**, not accuracy. Use class-balanced sampling or focal loss.
3. **"Inconsistent annotations":** the same species may appear under common name, scientific name and a misspelling. Build a taxonomy normalisation map early.
4. **"Unlabelled observations":** these are the raw material for the clustering and SSL parts. Don't throw them away.
5. **Modalities probably aren't paired:** don't promise per-animal audio + image fusion unless the data supports it. Site-time event fusion is the honest framing.
6. **Overconfidence:** neural nets are overconfident on unknowns. Calibration (temperature scaling) before thresholding is not optional.
7. **Scope creep:** source separation, training SSL from scratch and end-to-end multimodal transformers will eat the hackathon. Use pretrained models.

---

## 6. Evaluation plan (to show the judges)

| Capability | Metric |
|---|---|
| Known species | Macro-F1, per-class recall, mAP (multi-label audio) |
| Unknown detection | AUROC, FPR@95%TPR, OSCR (leave-classes-out protocol) |
| Noise handling | Precision/recall of the noise class; performance vs added SNR noise |
| Uncertainty | Expected Calibration Error (ECE), reliability diagram |
| Missing modalities | Ablation: audio-only / image-only / both / + ecological prior |
| Clustering | NMI / ARI on held-out labelled unknowns; silhouette; cluster purity |
| Explainability | Qualitative case studies in the dashboard |

The **ablation table** and the **leave-classes-out open-set result** are the two slides that most clearly show technical depth.

---

## 7. MVP vs stretch goals

**MVP (must demo)**
- Audio pipeline: spectrogram → pretrained embedding → known classifier + open-set score + noise gate
- Image pipeline: MegaDetector → crop → embedding classifier + open-set score
- Late fusion with ecological prior and missing-modality handling
- HDBSCAN clustering of unknowns
- A dashboard with all six views and a priority queue

**Stretch**
- Grad-CAM and spectrogram saliency
- Source separation for overlapping calls
- Few-shot "promote a cluster to a new species" loop (human-in-the-loop labelling)
- Geospatial map of detections and anomaly hotspots

---

## 8. Suggested team split (4 people)

| Role | Owns |
|---|---|
| Audio ML | Preprocessing, noise gate, audio embeddings, audio classifier |
| Vision ML | MegaDetector, crops, image classifier, quality scoring |
| Fusion & discovery | Calibration, open-set scoring, fusion, ecological prior, clustering, priority score |
| Full-stack | FastAPI backend, dashboard, integration, demo script |

---

## 9. Open questions for the organisers

1. Exact dataset formats and size? Are audio and images **linked by site/time** at all?
2. Are pretrained models (Perch, AnimalCLAP, MegaDetector, BioCLIP) allowed?
3. Is there a hidden test set with true unknown species? How is "unknown detection" scored?
4. Compute provided (GPU?) and hackathon duration?
5. Does the dashboard need to be deployed live, or is a local demo enough?

---

## 10. What to look for in the research papers (next step)

When we review the papers, map each one to a module:

- **Bioacoustic embeddings / classification** → Module B (audio)
- **Camera-trap detection / classification** → Module B (vision)
- **Open-set recognition / OOD detection** → Module E
- **Multimodal fusion with missing modalities** → Module C
- **Self-supervised representations / clustering for discovery** → Module D
- **Species distribution / ecological priors, XAI** → Module F

For each paper we will note: the method, whether code or weights are available, the compute cost, and whether it fits a hackathon timeline.
