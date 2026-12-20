# Research Index — Paper → Module Map

Every paper below was checked against its arXiv / conference listing. The "Use in our system" column is what we actually take from it. Anything not needed for PS2 is left out.

| # | Paper | Venue | Problem statement module | Use in our system | Weights / code | Priority |
|---|---|---|---|---|---|---|
| 1 | **TaxaBind** — unified embedding space for ecological applications ([arXiv 2411.00683](https://arxiv.org/abs/2411.00683)) | WACV 2025 | C. Multimodal, F. Ecological | Shared embedding for image + audio + location + environment. Zero-shot species scoring and the ecological prior | Yes — GitHub `mvrl/TaxaBind`, HF `MVRL/taxabind-vit-b-16` (MIT) | **Core** |
| 2 | **BioVITA** — visual-textual-acoustic alignment ([arXiv 2603.23883](https://arxiv.org/abs/2603.23883)) | CVPR 2026 | B, C, E | Image↔audio↔taxonomy alignment, retrieval at family/genus/species level, unseen-taxa evaluation protocol | Project page + HF benchmark | High |
| 3 | **Adaptive Evidence Weighting (FINCH)** — audio-spatiotemporal fusion ([arXiv 2602.03817](https://arxiv.org/abs/2602.03817)) | arXiv 2026 | C, F | Per-sample gate on how much location/season context to trust, with a bounded audio-only fallback | Simple to re-implement | **Core** |
| 4 | **ARL** — Asymmetric Representation Learning, "Improving Multimodal Learning via Imbalanced Learning" ([arXiv 2507.10203](https://arxiv.org/abs/2507.10203)) | ICCV 2025 | C | Weight each modality's gradient by the inverse of its uncertainty when training a fusion model. No extra parameters | Yes — GitHub `shicaiwei123/ICCV2025-ARL` | Medium (only if we train fusion) |
| 5 | **NatureLM-audio** — audio-language foundation model ([arXiv 2411.07186](https://arxiv.org/abs/2411.07186)) | ICLR 2025 | B, E | Zero-shot bioacoustic classification / detection / captioning; a second opinion on unknowns | Yes — weights released | High |
| 6 | **AnimalCLAP** — taxonomy-aware language-audio pretraining ([arXiv 2603.22053](https://arxiv.org/abs/2603.22053)) | ICASSP 2026 | B, E, F | Taxonomy-level fallback for unseen species ("unknown species, likely genus X"), trait inference from sound | Announced on project page; check before relying on it | High (idea), weights TBD |
| 7 | **MAST** — masked audio pretraining + self-training ([arXiv 2609.15221](https://arxiv.org/abs/2609.15221)) | NeurIPS 2026 | B, D | Sound-event *localisation* (time-frequency boxes) with few labels; robust under cross-site shift | Check | Medium (idea for overlapping calls) |
| 8 | **ViT Zero-Shot Clustering of Animal Images** ([arXiv 2602.03894](https://arxiv.org/abs/2602.03894)) | arXiv 2026 (preprint) | D | Recipe for clustering unknowns: DINOv3 + t-SNE + HDBSCAN → V-measure 0.943 on 60 species, no k needed | Uses public models | **Core** |
| 9 | **Grad-CAM** ([arXiv 1610.02391](https://arxiv.org/abs/1610.02391)) | ICCV 2017 | F | Image-region and spectrogram-region saliency | `pytorch-grad-cam` | **Core** |
| 10 | **PanAf-FGBG** — impact of backgrounds in wildlife recognition ([arXiv 2502.21201](https://arxiv.org/abs/2502.21201)) | CVPR 2025 | B, F | Background-shortcut check: is the model looking at the animal or at the camera site? Latent-space background normalisation | Dataset public | Medium |
| D1 | **SmartWilds** — multimodal wildlife monitoring dataset ([arXiv 2509.18894](https://arxiv.org/abs/2509.18894)) | NeurIPS 2025 D&B | A, C | *Synchronised* camera-trap + bioacoustic + drone data with GPS/time. Our best public test bed for real fusion | HF, CC0-1.0 | **Core (data)** |

## Handwritten-notes concepts carried forward
- **ARL (paper 4):** estimate each modality's uncertainty from its own predictions, then scale its training gradients. If audio is more reliable than video for a task, learn more from audio instead of forcing equal contribution. Our notes flag that it *may be adaptable to wildlife data*.
- **Adaptive Representation Learning (general idea, not one paper):** the representation adapts to changing data, tasks or compute limits. For us this means one system that keeps working when a modality is missing, a site changes, or we must run on a CPU. Implemented through FINCH-style gating + modality dropout + frozen foundation encoders.
- **SmartWilds:** dataset (camera traps, bioacoustics, drone footage).
- **AnimalCLAP:** 4,225 h of vocalisations, 6,823 species, test set of 300 rare species. Takeaway: taxonomy-aware language-audio pretraining improves unseen-species recognition and supports ecological-trait prediction.

## Topic files
| File | Covers |
|---|---|
| [01_Multimodal_Fusion.md](01_Multimodal_Fusion.md) | TaxaBind, FINCH, ARL, BioVITA |
| [02_Bioacoustics.md](02_Bioacoustics.md) | NatureLM-audio, AnimalCLAP, MAST |
| [03_Vision_CameraTrap.md](03_Vision_CameraTrap.md) | Detection, BioCLIP/DINO embeddings, PanAf-FGBG |
| [04_Open_Set_Novelty.md](04_Open_Set_Novelty.md) | How the papers combine into known / unknown / noise / ambiguous |
| [05_SSL_Clustering.md](05_SSL_Clustering.md) | ViT zero-shot clustering, MAST self-training |
| [06_Explainability.md](06_Explainability.md) | Grad-CAM, background shortcuts, interpretable gates |
| [07_Datasets.md](07_Datasets.md) | SmartWilds and the other datasets in the papers |
| [08_SOTA_Tools_Benchmarks.md](08_SOTA_Tools_Benchmarks.md) | Perch 2.0, SpeciesNet, MegaDetector v6, BioCLIP 2, Open-Insect, BirdCLEF 2024 (Western Ghats), Agile Modeling, conformal open-set, edge deployment |
| [09_Base_Data_Taxonomy_Embeddings.md](09_Base_Data_Taxonomy_Embeddings.md) | Base data sources and splits, full taxonomy of all 80 species, emb-explorer view, model results with evidence, audit trail |

## Caveats
- Several numbers in later files come from paper abstracts. Figures marked *(unverified)* came from third-party summaries. Check them against the PDF before putting them on a slide.
- MAST and the ViT clustering paper are recent preprints. Cite them as such.
