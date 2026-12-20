# Topic 3 — Vision / Camera-Trap Imagery

**Problem statement requirements covered (Section B):** identify species from imagery, multiple animals per frame, blurred / partly hidden / low-quality images.

---

## 3.1 Image embedding backbones (from the papers)
| Backbone | Source paper | Strength for us |
|---|---|---|
| **TaxaBind image encoder** | TaxaBind | Same space as audio + location → direct fusion |
| **BioCLIP 2** | base of BioVITA | Tree-of-life trained; zero-shot species names; taxonomy-aware |
| **DINOv3 / DINOv2** | ViT clustering paper | Best *unsupervised* clustering features (DINOv3 avg V-measure 0.817, DINOv2 0.769 *(third-party summary, unverified)*) |

**Decision:** BioCLIP 2 / TaxaBind for **recognition**; DINOv3 (or DINOv2 if v3 is not available) for **clustering unknowns**.

## 3.2 Pipeline
```
image → EXIF time + camera id → burst grouping
  → animal detector (MegaDetector: animal / person / vehicle / empty)
       └─ empty / person / vehicle → noise / false-detection bin
  → crop each animal box (multiple animals per frame)
  → quality score: blur (Laplacian variance), brightness, IR/night, box size, truncation at edge
  → embedding → known classifier + open-set score
  → burst-level aggregation (average over frames of the same event)
```

## 3.3 Low-quality and occluded observations
- Low quality **lowers confidence**; it does not change the label. The quality score enters as the image reliability weight in fusion (Topic 1).
- **Burst aggregation:** camera traps fire 3–10 frames; the best-quality frame and the mean embedding are more reliable than a single frame.
- Tiny or edge-truncated boxes go to **ambiguous** unless audio supports them.

## 3.4 PanAf-FGBG (CVPR 2025) — background shortcut problem
**What it is:** 20–21 h of wild chimpanzee camera-trap video from ~350–389 locations. Every chimp ("foreground") video is **paired with a background-only video from the same camera**. This allows direct in-distribution vs out-of-distribution testing. Finding: models lean on backgrounds; a **latent-space background normalisation** gives +5.42 % mAP (CNN) and +3.75 % mAP (Transformer) out of distribution.

**Why it matters for PS2**
- A model that learns "this camera site = this species" will misclassify a new species at that site as the usual one. That is the **opposite** of open-set detection.
- **Our checks**
  1. Run Grad-CAM; if the heat is mostly outside the detection box → flag "background-driven prediction".
  2. Classify **crops** (not full frames) to cut background influence.
  3. Optional: subtract the mean embedding of empty frames from the same camera (a simple version of their latent normalisation).
