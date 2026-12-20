# F6 — Self-Supervised Pattern Discovery & Clustering

**PS2 section:** 4D · **Research basis:** ViT zero-shot clustering, MAST → [05_SSL_Clustering](../research/05_SSL_Clustering.md)

## Goal
Group unknown and unlabelled observations into recurring patterns, and separate real biological groups from artefacts.

## Components
| Component | Details |
|---|---|
| Embeddings | Images: BioCLIP 2 (beats DINOv3 on camera traps). Audio: Perch 2.0 or AnimalCLAP, whichever wins the val A/B (Kather et al.'s finding that Perch/BirdNET cluster best was measured on birds; re-check on frogs, mammals and insects). Noise subspace projected out first |
| Reduction | UMAP (raised AMI 0.418 → 0.476 in Kather et al.) |
| Clustering | **GCD semi-supervised k-means** (known centroids fixed, k by Brent search) as main method; HDBSCAN as comparison; keep whichever scores higher ACC(New) |
| Cluster profile | Size, sites, time-of-day histogram, mean `p_bio`, spectral flatness, weather correlation, medoid sample |
| Artefact classifier | Rules from the profile → biological pattern vs artefact |
| Incremental assignment | New unknowns are assigned to existing clusters or stay outliers |
| **Discovery Loop** | Scientist confirms 3–5 examples of a cluster → logistic-regression probe on stored embeddings → new known species → retro-scan of the archive (Agile Modeling; STRATEGY ★1) |
| Cross-modal candidate taxa | Link audio and image unknown clusters that co-occur by site and time (STRATEGY ★4) |

## Acceptance metrics
- GCD ACC on All / Old / New (Hungarian-matched), AMI, per-cluster biological purity (Blueprint v4 §7). V-measure as a secondary reference (0.943 for images in the ViT clustering paper).
- Silhouette / DBCV on truly unlabelled data.
- % of clusters correctly identified as artefacts (on injected noise clips).

## MVP / stretch
- MVP: noise-subspace projection → UMAP → GCD k-means (+ HDBSCAN comparison), cluster profiles, artefact rules, AnimalCLAP/BioLingual family + trait placement.
- P1: Discovery Loop (it is the main demo moment).
- Stretch: pseudo-label self-training loop, cross-modal candidate taxa.
