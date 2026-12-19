# Topic 8 — State-of-the-Art Tools, Benchmarks & Lessons

Extra research beyond the paper list: production-grade models we can use directly, and benchmark findings that shape our design.

---

## 8.1 Models to use directly
| Tool | What it is | Why we use it | Notes |
|---|---|---|---|
| **Perch 2.0** (Google DeepMind, Aug 2025; [arXiv 2508.04665](https://arxiv.org/abs/2508.04665)) | Bioacoustic foundation model, **14,597 species** (birds, mammals, amphibians, insects), EfficientNet-B3, self-distillation + prototype-learning classifier | SOTA on BirdSet and BEANS; strong **few-shot** embeddings; small enough for CPU/edge | **Primary audio encoder.** Supported by the Perch Hoplite agile-modelling repo |
| **SpeciesNet** (Google, Mar 2025; GitHub `google/cameratrapai`) | MegaDetector + EfficientNetV2-M species classifier, Apache-2.0, built-in **geofencing** | Strong camera-trap baseline; raw (pre-geofence) scores are available | Hard geofencing can wrongly drop real out-of-range sightings, so we use a *soft* prior instead (see §8.4) |
| **MegaDetector v6** (via PyTorch-Wildlife) | Animal/person/vehicle detector, several YOLO variants | Detection + empty-frame filtering | Pick an **MIT/Apache** variant; some v6 variants are AGPL-3.0 |
| **BioCLIP 2** (NeurIPS 2025; [arXiv 2505.23883](https://arxiv.org/abs/2505.23883)) | Trained on TreeOfLife-200M (214 M images) | +18 % species accuracy over BioCLIP. **Emergent:** embeddings line up with habitat and traits, and within-species variation (sex, life stage) is kept in orthogonal directions | Image encoder for recognition, zero-shot taxonomy prompts and trait plausibility |
| **scikit-maad** | Soundscape-ecology toolkit (ACI, NDSI, BI, ADI, AEI…) | Ecosystem-level "acoustic health" layer | Indices are **debated** as biodiversity proxies, so present them as supporting evidence only |

## 8.2 Benchmark lessons
| Source | Finding | What we do with it |
|---|---|---|
| **Open-Insect** (NeurIPS 2025 D&B, [arXiv 2503.01691](https://arxiv.org/abs/2503.01691)) — 38 open-set methods on novel insect species | **Simple post-hoc softmax-based scores remain a strong baseline.** Unseen species from the *same region* are harder (taxonomically closer). Auxiliary species data helps | Start with post-hoc scores (MSP/energy/prototype distance) before anything fancy. Evaluate on *local* held-out species (hardest case). Use background species as auxiliary "known-unknowns" |
| **BirdCLEF 2024** — under-studied birds of the **Western Ghats** | 24,459 Xeno-canto training clips vs Western Ghats **soundscape** test data → **domain shift**; 8,444 unlabelled local soundscapes. Winners used **pseudo-labelling, test-time augmentation, ensembles** | Same domain-shift problem as ours. Copy the recipe: pseudo-label unlabelled soundscapes; TTA (time shift, gain); small ensemble |
| **Agile Modeling** ("The Search for Squawk", [arXiv 2505.03071](https://arxiv.org/abs/2505.03071)) | Fixed embeddings precomputed once → vector search from one example → label → logistic regression → repeat. New classifier in **under an hour** | Basis of our **Discovery Loop** differentiator |
| **Conformal open-set** (Xie et al., [arXiv 2510.13037](https://arxiv.org/abs/2510.13037)) | Conformal p-values test whether a sample belongs to an *unseen* class, with coverage guarantees even under class imbalance | Basis of our **Honest Uncertainty** differentiator. Applying it to multimodal species discovery looks new in the literature |

## 8.3 Local context — Nilgiris / Western Ghats
- Ooty is inside the **Nilgiri Biosphere Reserve** (UNESCO), part of the Western Ghats biodiversity hotspot.
- The reserve holds **14 bird species endemic to the Western Ghats**, e.g. Nilgiri laughingthrush *(per Wikipedia; verify before quoting)*.
- New species are still being found locally. The gecko *Dravidogecko coonoor* was described from Coonoor (Upper Nilgiris) in 2025, and its known population lies **outside the protected-area network**. This is a strong opening story for the pitch: undiscovered life is a few km from the venue.
- BirdCLEF 2024 Western Ghats **soundscapes** → realistic local forest audio (frogs, insects and mammals at night) for self-training and the demo. Since Dataset Plan v5, birds are non-target. The local prior comes from GBIF Nilgiris records for mammals, reptiles, amphibians and insects.
- Western Ghats **endemic herps and mammals** (v5 watchlist): Nilgiri tahr, Nilgiri langur, Nilgiri marten, lion-tailed macaque, Horsfield's spiny lizard, Western Ghats flying lizard, Malabar gliding frog, night frogs, dancing frogs, bush frogs.

## 8.4 Design lesson: soft prior, not hard geofence
SpeciesNet removes predictions for species not known in a country. That stops absurd outputs, but it **deletes exactly the observations a discovery platform should surface**: range shifts, escaped or introduced species, misrecorded ranges.
Our rule: **a confident prediction that is ecologically implausible is not deleted. It is down-weighted, labelled "unusual" and pushed up the investigation queue.**

## 8.5 Edge and field deployment (future scope)
- **BirdNET-Pi:** real-time on-device bird ID on a Raspberry Pi 4B/5 with a USB mic.
- **acoupi:** open-source Python framework for on-device recording + AI (BirdNET, BatDetect2) + real-time wireless messaging on Raspberry Pi.
- **AudioMoth** recorders normally need monthly SD-card visits. On-device inference + alerts remove that delay.
- Perch 2.0 (EfficientNet-B3) and the MegaDetector compact variants are small enough for ONNX/INT8 export to such devices.
