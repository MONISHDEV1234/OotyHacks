# Topic 5 — Self-Supervised Representations & Pattern Discovery

**Problem statement requirement (Section D):** learn representations from unlabelled observations, discover recurring biological patterns, cluster unfamiliar audio/visual observations, tell biological similarity apart from environmental artefacts.

---

## 5.1 Vision Transformers for Zero-Shot Clustering of Animal Images (arXiv 2602.03894, preprint)
**Study design:** 5 ViT backbones × 5 dimensionality-reduction methods × 4 clustering algorithms (2 supervised, 2 unsupervised); 60 species (30 mammals, 30 birds), 200 validated images each.

**Main result:** **DINOv3 embeddings → t-SNE → HDBSCAN** gives a species-level **V-measure of 0.943** with *no knowledge of the number of species*. Only **1.14 %** of images are rejected as outliers for expert review. Supervised hierarchical clustering with the true k reaches 0.958 (upper bound).

**What we take**
- The recipe is ready to use: **frozen self-supervised ViT + reduction + HDBSCAN**. No training needed.
- HDBSCAN's **outlier label** = an extra "unique / one-off observation" signal.
- Use **UMAP** instead of t-SNE where we need to embed *new* points later (t-SNE can't transform new data); keep t-SNE as a comparison.

## 5.2 MAST — self-training on unlabelled audio
- Masked-reconstruction pretraining → representations from unlabelled spectrograms.
- **Pseudo-label loop:** confident predictions on unlabelled clips → added to training → retrain → refine on expert labels.
- Our light version: pseudo-label unlabelled clips with confidence > τ, retrain the small classifier head only. This uses the "unlabelled observations" in the dataset and shows the SSL requirement in action.

## 5.3 Audio clustering
- Embeddings: TaxaBind / BioVITA / AnimalCLAP audio encoder (taxonomy-structured spaces cluster better by species, per AnimalCLAP).
- Same UMAP + HDBSCAN recipe as for images.
- Cluster per **event region** (not per 5 s window) so overlapping calls don't merge.

## 5.4 Biological pattern vs environmental artefact
For each cluster compute:
| Signal | Biological cluster | Artefact cluster |
|---|---|---|
| Mean noise-gate P(bio) | high | low |
| Spectral flatness | low (tonal) | high (rain/wind) |
| Temporal pattern | dawn/dusk peaks, repeated motifs | weather-correlated, constant |
| Site spread | can recur across sites | often one site/device (device artefact) |
| Image side | animal detections | empty frames / vegetation motion |

Correlating cluster activity with **weather metadata** (rain, wind) is a strong artefact test: a cluster that appears only when it rains is rain.

## 5.5 Cluster quality metrics
- **With labels** (leave-classes-out unknowns): V-measure, NMI, ARI, purity.
- **Without labels:** silhouette score, DBCV (HDBSCAN-native), cluster persistence.
- Report the V-measure next to the paper's 0.943 as a reference point.
