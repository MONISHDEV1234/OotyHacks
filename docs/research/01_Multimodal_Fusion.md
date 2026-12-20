# Topic 1 — Multimodal Fusion

**Problem statement requirements covered (Section C):** combine acoustic, visual and ecological evidence; resolve conflicting predictions; stay reliable when modalities are missing; assess ecological plausibility.

---

## 1.1 TaxaBind (WACV 2025)
**What it is:** one embedding space for **six modalities**: ground-level species image, geographic location, satellite image, text, audio and environmental features. The species image is the "binding" modality. Other modalities are attached through **multimodal patching**, which distills knowledge from them without destroying the image embedding space. Pretraining data: iSatNat, iSoundNat. Benchmark: TaxaBench-8k.

**Why it matters for us**
- Gives us image, audio *and* location/environment encoders that already live in the same space, so cross-modal comparison is a cosine similarity.
- Location and environment embeddings → a ready-made **ecological-plausibility prior**: P(species | lat, lon, environment).
- Zero-shot species scoring via text embeddings of species names helps with species that have no training labels.

**How we use it**
- Image and audio embeddings → feed the open-set scorer (Topic 4) and the clustering (Topic 5).
- Location + environment embedding similarity to each species → `p_ctx(species)` for the fusion step below.
- Weights: HF `MVRL/taxabind-vit-b-16` (MIT).

---

## 1.2 Adaptive Evidence Weighting — FINCH (arXiv 2602.03817)
**What it is:** fuses a pretrained **audio classifier** with a **spatiotemporal predictor** (location + season) using **adaptive log-linear fusion**. A small **per-sample gate** estimates how reliable the context is and decides how much weight it gets. The weight is **bounded**, and with weight 0 it collapses to the **audio-only classifier**, so there is always an interpretable fallback. No retraining of the base models. Evaluated on CBI and BirdSet; reported to beat fixed-weight fusion and audio-only baselines.

**Why it matters:** this is almost exactly PS2's "assess the ecological plausibility" + "maintain reliable predictions when certain modalities are unavailable".

**Our extension: the fusion equation**
```
log p(y | evidence) ∝ w_a · log p_audio(y)
                    + w_v · log p_image(y)
                    + g(x, c) · log p_ctx(y | location, season, habitat)
```
- `g(x, c) ∈ [0, g_max]` is the learned gate (small MLP on context-entropy + audio-entropy features).
- `w_a`, `w_v` are quality-based reliability weights (SNR, blur score). A missing modality gets weight 0.
- The gate value itself is an **explanation**: "context contributed 30% to this decision".

---

## 1.3 ARL — Asymmetric Representation Learning (ICCV 2025)
**Paper:** "Improving Multimodal Learning via Imbalanced Learning", Wei, Luo & Luo.

**Main claim:** balanced learning across modalities is *not* optimal. A bias–variance analysis shows the best dependency on each modality is **inversely proportional to its variance**.

**Mechanism**
1. Auxiliary regulariser per modality encoder → each branch predicts on its own (the other modality's representation is set to zero).
2. Variance/uncertainty is estimated from each branch's prediction logits.
3. **Asymmetric coefficients** scale each modality's gradients; the original gradient is kept as a residual so no branch stops learning.
4. No extra parameters; works with any fusion type, CNN or Transformer.

Motivating evidence: on CREMA-D (audio-visual), boosting the audio gradient ×5 *improved* performance.

**Relevance and limits for PS2**
- Useful **only if we train a joint audio+image fusion model** on paired data (e.g. SmartWilds, which is time-synchronised).
- With frozen encoders + late fusion (our MVP), the same idea appears at inference time as uncertainty-based weights (`w_a`, `w_v` above).
- The paper's limitation: uncertainty comes from a single inference via entropy, which is cheap but imperfect.
- Code: GitHub `shicaiwei123/ICCV2025-ARL`.

**Decision:** MVP = inference-time inverse-uncertainty weighting (ARL-inspired). Stretch = ARL training if a paired dataset is available.

---

## 1.4 BioVITA (CVPR 2026) — alignment side
**What it is:** aligns images, taxonomic text and audio. Training set: 1.3 M audio clips + 2.3 M images, ~14k species, 34 ecological trait labels. Built on **BioCLIP 2**. Audio encoder trained first, then audio + text jointly. Benchmark covers all six cross-modal retrieval directions at family / genus / species level, including an **unseen-species split**.

**Use for us**
- The **image→audio retrieval** idea is how we link a camera-trap detection with an audio event at the same site/time.
- The three-level taxonomic evaluation is the protocol we copy for reporting open-set results (Topic 4).

---

## 1.5 Conflict resolution (combining the above)
| Situation | Action |
|---|---|
| Audio and image agree, context plausible | Known species, high confidence |
| Audio and image disagree (high JS divergence) | **Ambiguous** → shown to the user with both evidence cards |
| One modality confident, other missing | Use the available one; the FINCH gate controls context weight |
| Prediction confident but context says implausible | Down-weight + **flag as unusual observation** (high investigation priority, not silently suppressed) |
