# Topic 6 — Explainability & Scientific Reasoning

**Problem statement requirement (Section F):** confidence scores, evidence-based explanations, evaluation of predictions using habitat/environment, prioritisation of unusual observations.

---

## 6.1 Grad-CAM (ICCV 2017)
Gradient-weighted class activation maps: weights the last convolutional/attention feature maps by the gradient of the target class → a coarse heat map of *where* the evidence is.
- **Images:** heat map over the crop or frame.
- **Spectrograms:** the same method on the audio model highlights the **time-frequency region** that drove the decision. Useful to show the call, not the background noise, was used.
- Library: `pytorch-grad-cam` (supports ViTs via reshape transforms).

## 6.2 Background-shortcut check (PanAf-FGBG)
- Metric: share of Grad-CAM mass **inside** the detection box.
- Below threshold → explanation card warns *"prediction mainly driven by background — low trust"* and confidence is reduced.
- This shows judges we know a real, published failure mode of camera-trap AI.

## 6.3 Interpretable fusion (FINCH)
- The context gate `g` is itself an explanation: *"Audio 70 % · Image 0 % (missing) · Location/season 30 %"*.
- Show **before/after context**: "top-1 changed from X to Y because X has no records within 200 km in this season".

## 6.4 Evidence card — what every observation shows
1. Decision (known / unknown / noise / ambiguous) + **calibrated confidence**
2. Per-modality predictions and their weights
3. Grad-CAM (image) and spectrogram saliency (audio)
4. **Nearest known exemplars** (top-3 most similar labelled examples, playable/viewable)
5. Ecological plausibility: range, season, time of day, habitat, traits (AnimalCLAP-style)
6. Taxonomic fallback level for unknowns
7. Cluster membership + recurrence count
8. NatureLM-audio caption (for prioritised unknowns only)

## 6.5 Investigation priority score
```
priority = novelty          (prototype distance / energy, normalised)
         × P(biological)    (noise gate)
         × recurrence       (log of cluster size, number of sites)
         × unusualness      (1 − ecological plausibility, for confident predictions)
         × quality          (SNR / image quality)
```
Each factor is shown as a bar so a scientist can see *why* something is ranked first.

## 6.6 Calibration
- Temperature scaling per modality; **ECE** and a reliability diagram in the dashboard. The confidence numbers need to mean something before they are used as explanations.
