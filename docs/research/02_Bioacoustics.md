# Topic 2 — Bioacoustics

**Problem statement requirements covered (Section B, parts of D/E):** identify species from vocalisations, detect overlapping calls, separate environmental noise from biological signals, handle low-quality recordings, recognise unseen taxa.

---

## 2.1 NatureLM-audio (ICLR 2025, Earth Species Project)
**What it is:** the first audio-language foundation model built for bioacoustics. Audio encoder → windowing → Q-Former → LLM. Trained on text-audio pairs from bioacoustics, speech and music; shows transfer from speech/music to animal sounds. New benchmark **BEANS-Zero**; state of the art on several tasks including **zero-shot classification of unseen species**. Weights, benchmark and training code are released.

**Use for us**
- **Second-opinion model** for clips our main classifier rejects as unknown: prompt "What species is vocalising?" / "Is there an animal vocalisation in this clip?".
- Free-text **captions** for the explanation card ("a rapid series of clicks, likely a bush frog").
- Detection prompt doubles as a **biological-vs-noise** check.

**Cost warning:** it's LLM-sized. Run it only on the *short list* of high-priority unknowns, not every clip.

---

## 2.2 AnimalCLAP (ICASSP 2026)
**What it is:** taxonomy-aware language-audio pretraining. Dataset: **~4,225 h of vocalisations, 6,823 species**, each with taxonomic labels and **22 ecological trait labels**. Evaluation on a held-out set of rare/unseen species (our notes: 300 rare species). Motivation: CLAP-style models (BioLingual, NatureLM-audio) struggle with species absent from training; the class → order → family → genus → species hierarchy helps generalisation.

**Reported results** (from the abstract/project page):
- Beats CLAP on unseen-species zero-shot accuracy.
- Infers traits from sound much better than CLAP — e.g. activity pattern, locomotion mode *(exact F1 figures unverified)*.
- Embeddings cluster more cleanly by taxonomic level.

**Use for us — the key idea**
- **Hierarchical fallback for unknowns:** if species-level confidence is low, report the deepest confident level: *"Unknown species — likely family Rhacophoridae (tree/bush frogs), nocturnal"*. This is much more scientifically useful than "unknown", and it is exactly what PS2 means by "not forcefully classifying".
- **Trait inference** (nocturnal/diurnal, habitat) → compare with the recording's time/habitat for a plausibility check.
- Code/weights: announced on the project page. If not available in time, apply the same idea with text prompts at each taxonomic level on TaxaBind / BioVITA / NatureLM-audio.

---

## 2.3 MAST (NeurIPS 2026)
**What it is:** label-efficient sound **detection/localisation** for biodiversity monitoring.
1. Masked-reconstruction pretraining of an encoder on unlabelled spectrograms.
2. A detector with an audio-aware adapter + light FPN + box-level contrastive loss → predicts **time-frequency boxes**.
3. Staged self-training: pseudo-labels → retrain → refine on expert labels.

Reported gains under **cross-site shift**: rainforest +0.22 mAP / +0.24 F1; birds +0.12 mAP / +0.10 F1 over the strongest baseline.

**Use for us**
- Time-frequency **boxes** are the natural way to handle **overlapping vocalisations**: two boxes = two animals, each classified separately.
- The **self-training loop** is the recipe for using our unlabelled recordings (PS2 section D).
- Hackathon scope: we likely won't train MAST end to end. Practical version: energy/onset-based region proposals on the spectrogram + per-region embedding + pseudo-labelling of confident unlabelled clips.

---

## 2.4 Audio pipeline we derive from these
```
raw audio → resample 32 kHz mono → 5 s windows (2.5 s hop) → log-mel
  → [noise gate]  bio vs non-bio (AudioSet-style categories / NatureLM detection prompt)
  → [event regions] spectrogram energy boxes (MAST idea) → handles overlaps
  → [embedding]    Perch 2.0 or AnimalCLAP (frogs, mammals, insects; A/B on val)
  → [known head]   multi-label sigmoid classifier
  → [open-set]     distance to class prototypes + energy score (Topic 4)
  → [unknown]      taxonomy-level fallback (AnimalCLAP idea) + NatureLM caption
```

## 2.5 Noise vs biological signal (PS2 "misleading environmental signals")
- Rain and wind are broadband and aperiodic (high spectral flatness). Engines/hum are narrowband and stationary. Frog and mammal calls are tonal or pulsed, with repeated structure. **Insect choruses (cicadas, crickets) are also broadband**, but strongly periodic (steady pulse rates), so periodicity, not flatness, separates them from rain.
- Features to log per clip: spectral flatness, SNR, harmonicity, periodicity. These go into the noise gate and into the explanation card.
