# Topic 4 — Open-Set Recognition & Novelty Detection

**Problem statement requirement (Section E):** distinguish known species / potentially unfamiliar observations / environmental noise / ambiguous. **Never force an unknown into a known class.** This topic carries the most evaluation weight.

---

## 4.1 What the papers contribute
| Paper | Contribution to open-set |
|---|---|
| AnimalCLAP | Taxonomy-aware embeddings → unknowns can still be placed at genus/family level |
| NatureLM-audio | Zero-shot classification of unseen species → second opinion on rejected clips |
| BioVITA | Unseen-species split + family/genus/species evaluation → our reporting protocol |
| TaxaBind | Zero-shot scoring against species *not* in our label set via text embeddings |
| ViT clustering | Unknowns that are close together form discoverable groups (Topic 5) |
| PanAf-FGBG | Background shortcuts produce confident wrong answers → a known failure mode to test |

## 4.2 Four-way decision logic
```
                        ┌──────────────────────┐
 observation ──────────►│ biological?          │── no ──► ENVIRONMENTAL NOISE / FALSE DETECTION
                        │ (noise gate/detector)│
                        └─────────┬────────────┘
                                  │ yes
                        ┌─────────▼────────────┐
                        │ calibrated fused conf│
                        │ + prototype distance │
                        └─────────┬────────────┘
        high conf & near prototype│   mid band / modalities disagree │  low conf & far from all prototypes
                 ▼                │              ▼                   │              ▼
          KNOWN SPECIES           │         AMBIGUOUS                │    UNKNOWN BIOLOGICAL
                                                                     │  + taxonomy-level guess
                                                                     │  + sent to clustering
```

## 4.3 Scores we compute (all cheap)
1. **Calibrated max probability** — temperature scaling fitted on validation data.
2. **Energy score** — `−T · logsumexp(logits / T)`; usually separates out-of-distribution better than softmax.
3. **Prototype distance** — cosine distance from the embedding to each known class's mean embedding (or kNN distance to training examples). Per-class thresholds handle species with tight vs wide variation.
4. **Modality disagreement** — Jensen–Shannon divergence between audio and image distributions.
5. **Taxonomic consistency** — do the top-k predictions share a genus/family? If yes, an unknown can be reported at that level.

## 4.4 Threshold tuning — leave-classes-out protocol
- Hold out ~20 % of known species entirely during training and treat them as "unknown" at validation.
- Tune thresholds to balance known-class accuracy with unknown recall.
- Report: **AUROC**, **FPR@95 %TPR**, **OSCR** (open-set classification rate), plus accuracy at family / genus / species (BioVITA-style).

This experiment gives us a hard number for "effectiveness of unknown species detection", which judges otherwise have to guess.

## 4.5 Taxonomic fallback output (AnimalCLAP idea)
Example output for an unknown:
> **Unknown biological observation** · not matched to any of 25 known species (nearest: *Polypedates maculatus*, distance 0.41 vs threshold 0.28) · consistent at **family Rhacophoridae** (0.82) · predicted nocturnal; recorded 02:14 ✔ plausible · cluster U-07 (12 similar recordings across 3 sites) · **priority: HIGH** (Western Ghats bush frogs are highly endemic)
