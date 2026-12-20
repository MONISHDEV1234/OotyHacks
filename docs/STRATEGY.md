# Winning Strategy — How We Stand Out Among 250–300 Teams

## 1. What most teams will build
A typical submission: BirdNET or a CNN on spectrograms + a fine-tuned image classifier + "unknown if softmax < 0.5" + a Streamlit page with charts.
It's competent, but it looks the same as dozens of others. Judges have seen it many times by the third hour.

**Our positioning:**
> Most systems answer *"which species is this?"*
> **Ours answers *"what don't we know yet, how sure are we, and what should a scientist look at first?"*,**
> and then **learns a new species live, in front of the judges.**

---

> The data, training and evaluation backbone is the team's **Blueprint v4**. Everything below sits on top of it; see [ALIGNMENT_Blueprint_v4.md](ALIGNMENT_Blueprint_v4.md).

## 2. The approach in one picture
```
     SENSE                 UNDERSTAND                    DISCOVER                     ACT
 ┌───────────┐   ┌───────────────────────────┐   ┌────────────────────────┐   ┌──────────────────────┐
 │ Audio     │──►│ Perch 2.0 embeddings      │   │ Conformal open-set     │   │ Investigation queue  │
 │ Camera    │──►│ MegaDetector + BioCLIP 2  │──►│ known/unknown/noise/   │──►│ Discovery Dossier    │
 │ Metadata  │──►│ Flag-only location prior  │   │ ambiguous + taxonomy   │   │ Discovery Loop:      │
 └───────────┘   │ TMC + QMF evidential fusion│  │ GCD k-means clusters   │   │ label 5 → new species│
                 └───────────────────────────┘   │ Cross-modal linking    │   │ → retro-search archive│
                                                 └────────────────────────┘   └──────────────────────┘
```

Everything rests on **frozen foundation encoders** (Perch 2.0, MegaDetector + BioCLIP 2, plus AnimalCLAP/BioLingual for taxonomy and traits). We spend our time on the *intelligence layer* that other teams skip, not on training backbones.

---

## 3. Seven differentiators (ranked by impact ÷ effort)

### ★1. Discovery Loop — "teach it a new species in 60 seconds" *(the demo moment)*
**What:** in the dashboard, a scientist opens an unknown cluster, confirms 3–5 examples and types a name. A linear probe trains on the stored embeddings in seconds. The system then **re-scans the whole archive** and shows every past occurrence of the new species on a map and timeline.
**Why it wins:** a live demo of learning beats any accuracy slide. It closes the loop the problem statement implies: *detect unknowns → cluster → **turn them into knowledge***.
**Basis:** Agile Modeling (new classifier in < 1 h with precomputed embeddings); Perch 2.0 few-shot strength.
**Effort:** low. Logistic regression on embeddings + a FAISS/NumPy vector search.
**Future scope:** citizen-science and ranger apps; a growing regional species library.

### ★2. Honest Uncertainty — conformal prediction sets
**What:** every prediction is a **set** with a guaranteed coverage level (e.g. 90 %), not one label:
- set = {one species} → **known**
- set = {2–4 species} → **ambiguous**, shown as "Hoplobatrachus tigerinus or Euphlyctis cyanophlyctis"
- set = ∅ (fails every class's conformal test) → **unknown**

**Why it wins:** it changes "we picked a threshold" into **"statistically guaranteed: the true species is in this set 90 % of the time"**. Judges remember that. It hits *uncertainty handling* and *scientific reasoning* directly. Conformal open-set for multimodal species discovery appears to be a gap in the literature.
**Basis:** split conformal prediction; conformal open-set inference (Xie et al., 2025).
**Effort:** low–medium. About 50 lines on top of calibrated scores; show empirical coverage in the model report.

### ★3. Discovery-preserving ecological prior (soft geofencing)
**What:** Google's SpeciesNet *removes* species not known from a region. We **keep them**: down-weighted, tagged *"out-of-range — possible range shift"* and boosted in the investigation queue. The FINCH-style gate shows how much context influenced each decision.
**Why it wins:** a clear, explainable design argument against a big-tech baseline. Under climate change, range shifts are exactly the discoveries that matter.
**Effort:** low. It is our fusion rule plus one flag.

### ★4. Cross-modal evidence triangulation → "Candidate Taxon"
**What:** an unknown *audio* cluster and an unknown *image* cluster that keep appearing at the **same sites and times** are linked into one **candidate taxon** with joint evidence (calls + photos + activity pattern + habitat).
**Why it wins:** this is real multimodal *discovery*, not just multimodal *classification*. It is the strongest possible answer to "correlate evidence across multiple data sources".
**Basis:** BioVITA / TaxaBind cross-modal space + spatio-temporal co-occurrence statistics.
**Effort:** medium.

### ★5. Discovery Dossier — one-click scientific report
**What:** for any high-priority candidate, export a 1–2 page report:
- evidence gallery (spectrograms with saliency, image crops with Grad-CAM)
- conformal set
- deepest confident taxonomic level
- trait / plausibility checks
- map and activity clock
- nearest known relatives
- the priority-factor breakdown

An optional *local open-source LLM* writes a short summary **grounded only in these fields**.
**Why it wins:** turns a dashboard into a **workflow product** a forest department or taxonomist would use. It is a concrete "future use" story.
**Effort:** low–medium (HTML/PDF template).

### ★6. Robustness Lab — stress-test live
**What:** a dashboard panel with sliders: *add rain/wind noise (SNR)*, *blur image*, *drop the audio/image modality*, *remove location*. Predictions, conformal sets and fusion weights update live. The system should **move gracefully from known → ambiguous → unknown** instead of failing confidently.
**Why it wins:** it *shows* noise resilience, missing-modality handling and calibration (three judging criteria) in 30 seconds, instead of just claiming them.
**Effort:** low (audio mixing + Gaussian blur + re-run inference).

### ★7. Nilgiris-first + Ecosystem Pulse
**What:**
- A **Western Ghats prior**: GBIF records for the Nilgiris by class (mammals, reptiles, amphibians, insects) and an **endemic watchlist**: Nilgiri tahr, Nilgiri langur, Nilgiri marten, lion-tailed macaque, Horsfield's spiny lizard, Western Ghats flying lizard, Malabar gliding frog, night frogs (*Nyctibatrachus*), dancing frogs (*Micrixalus*), bush frogs (*Raorchestes*). Western Ghats amphibians are highly endemic, so unknown frog calls are where real discoveries are most likely.
- An **Ecosystem Pulse** panel per site: species richness, unknown-rate, NDSI/ACI soundscape indices (shown as supporting, not definitive), and **anthropophony alerts** (chainsaw/engine/gunshot classes from the noise gate).

**Why it wins:** local relevance resonates with Ooty judges. The pitch opens with *Dravidogecko coonoor*, a new species described in 2025 from Coonoor, a few km from the venue, found outside the protected-area network. The noise gate becomes an **anti-poaching / anti-logging alert** for free.
**Effort:** low–medium.

---

## 4. How each judging criterion is covered
| Criterion | Baseline teams | Us |
|---|---|---|
| Known-species accuracy | Fine-tuned CNN | Perch 2.0 / AnimalCLAP + BioCLIP 2 embeddings for mammals, reptiles, amphibians and insects; class-balanced heads; soundscape pseudo-labels + TTA |
| Unknown detection | Softmax threshold | Post-hoc scores (Open-Insect: strong baseline) + prototype distance + **conformal sets**; leave-classes-out AUROC/OSCR; taxonomic fallback |
| Multimodal integration | Two separate models | TMC + QMF evidential fusion (missing modality = zero evidence, conflict → ambiguous) + taxonomy-space corroboration + **cross-modal candidate taxa** |
| Noise & uncertainty | Not addressed | Noise gate, artefact clusters, calibration (ECE), **Robustness Lab**, conformal coverage |
| Clustering quality | k-means | Perch/BioCLIP 2 + noise-subspace projection + UMAP + GCD semi-supervised k-means (HDBSCAN comparison); ACC Old/New, AMI |
| Explainability | Confidence bar | Grad-CAM + spectrogram saliency, background-shortcut check, gate weights, exemplars, **Dossier** |
| Functionality & innovation | Charts | **Live Discovery Loop**, Robustness Lab, Nilgiris-first, field-ready design |

---

### ★8. Insects: the biggest unknown *(new)*
**What:** insects are a target taxon in **audio** (crickets, katydids, cicadas: InsectSet459 + AnimalCLAP). They dominate night-time forest soundscapes. Stretch: a separate **light-trap image** tab using the AMI and Open-Insect datasets, since normal camera traps don't trigger on insects.
**Why it wins:** Open-Insect estimates that **~80 % of insect species are undescribed**, so insects are where "unknown species detection" matters most. Handling insect choruses correctly (they look like rain to naive noise filters) is a visible technical win for the noise-resilience criterion.

## 5. Build priority (if time runs short, cut from the bottom)
| Priority | Item | Why |
|---|---|---|
| P0 | Data pipeline → Perch 2.0 / BioCLIP 2 embeddings → heads → four-way open-set → fusion → dashboard core pages | Without this there is no product |
| P0 | Leave-classes-out evaluation + ablation table | The numbers that prove it |
| P1 | ★1 Discovery Loop, ★2 Conformal sets, ★6 Robustness Lab | Highest demo impact for the effort |
| P1 | HDBSCAN clusters + artefact tagging | A required feature |
| P2 | ★3 Soft prior flags, ★5 Dossier, Grad-CAM | Explainability depth |
| P3 | ★4 Cross-modal candidate taxa, ★7 Ecosystem Pulse / anthropophony alerts | Wow factor if time remains |

---

## 6. Demo script (5 minutes)
1. **Hook (30 s):** "A new gecko species was described in 2025 from Coonoor, 20 km from here, outside any protected area. How many more are we missing?"
2. **Pipeline (45 s):** upload a night-time Western Ghats soundscape (frogs + crickets) + a camera-trap burst (sambar / Bengal monitor) → evidence card: known species with a conformal set, plausibility check, saliency. The reptile has no audio, so the audio-only/image-only fallback is visible.
3. **Robustness (45 s):** drag the rain slider → known → ambiguous (set grows) → noise. Drop the image modality → audio-only fallback, gate weight shown.
4. **Discovery (90 s):** investigation queue → top unknown cluster → playback + UMAP → **Discovery Loop:** label 5, train, retro-scan → 23 past detections appear on the map.
5. **Dossier (30 s):** one-click report for the candidate taxon.
6. **Proof (45 s):** ablation table, leave-classes-out AUROC, ECE/coverage plot, cluster V-measure.
7. **Future (15 s):** edge devices, ranger alerts, citizen science, range-shift tracking.

---

## 7. Future scope (for the pitch and judges' questions)
1. **Edge deployment:** Perch 2.0 (EfficientNet-B3) + compact MegaDetector exported to ONNX/INT8 on Raspberry Pi field nodes (BirdNET-Pi / acoupi pattern) → real-time alerts instead of monthly SD-card collection.
2. **Ranger alerts:** anthropophony classes (chainsaw, gunshot, vehicle) → SMS/LoRa alerts for anti-poaching and anti-logging.
3. **Citizen science:** the Discovery Loop as a mobile app; confirmed clusters pushed to GBIF / iNaturalist.
4. **Climate signal:** soft-prior out-of-range flags tracked over years → early warning of range shifts.
5. **More modalities:** drone imagery (SmartWilds shows this is feasible), eDNA, satellite habitat layers (TaxaBind already embeds satellite images).
6. **Federated learning across reserves:** sites share model updates, not raw data or sensitive locations of rare species.
7. **Taxonomist workflow:** Dossier → formal description pipeline; the platform becomes the triage layer for new-species discovery.

---

## 8. Risks & mitigations
| Risk | Mitigation |
|---|---|
| Pretrained models not allowed | Ask organisers early. Fallback: small CNN on log-mels + SimCLR-style augmentation |
| No GPU | Perch 2.0 and EfficientNet-class models run on CPU; precompute embeddings once |
| Official data has no shared site/time keys | Fusion at observation level where paired; otherwise report per-modality + context prior. Cross-modal linking becomes stretch |
| Unknown thresholds overfit | Leave-classes-out validation + conformal calibration on a separate split |
| Demo fails live | Precomputed results + recorded backup video of the Discovery Loop |
| LLM invents facts in the Dossier | Template-first; the LLM only rephrases structured fields; it is optional |
