# 09 — Base data, taxonomy, embedding exploration and model evidence

Research report for Mission 02 "Beyond the Canopy" (Ooty Hacks 2026). Research part: Monish (MONISHDEV1234). 20 December 2026.

Every number here was measured on our own data and is stored in the `ml` branch (`reports/val/`, `reports/test/`, `progress.md`). Test numbers come from one run on held-out data that no model, threshold or design choice was tuned on. Where something is not yet validated, the report says so.

> A Word version with sample dataset photos is shared inside the team, outside git: `AGENTS.md` forbids re-hosting downloaded media.

## 1. Summary

The platform listens to wildlife audio and looks at camera-trap and field photos. For every file it says whether the animal is a **known species**, an **unfamiliar biological** signal, **noise** (rain, wind, engines, empty frames) or **ambiguous**, and it places every animal in the taxonomy from kingdom to species. Unknown animals are clustered into recurring patterns so a scientist can label and add them.

| Test split, through the shipped `predict` tool | Audio | Images |
|---|---|---|
| Known species: correct species (top-1) | 88.6 % | 86.1 % |
| Spotting an unseen species (AUROC) | 0.91 | 0.76 |
| Noise detection (precision / recall) | 0.93 / 0.95 | 0.59 / 0.74 |
| Calibration error (ECE) | 0.049 | 0.036 |
| Prediction sets contain the true species (target 0.90) | 0.899 | 0.904 |
| 4-bucket macro-F1 (known / unfamiliar / noise) | 0.87 | 0.72 |

**Key findings**
- Frozen biology foundation models are enough for strong species recognition: Perch 2.0 for audio, BioCLIP 2 for images, with small heads on cached embeddings.
- BioCLIP 2's embedding space follows the taxonomy: mammals, reptiles and amphibians form separate regions, and empty frames sit apart (Figure 4).
- Audio spots unseen species well (AUROC 0.91; 0.98 for distant relatives). Image open-set detection is the main weakness (0.76 on test).
- An independent audit found and fixed 12 problems that would have made results invalid or the app unusable, and found 2 more that are still open (section 9).

![Pipeline](figures/09_fig_pipeline.png)

*Figure 1. Every file passes a noise gate, a species head and an open-set score; unknowns go to clustering and taxonomy placement.*

## 2. Problem and scope

Mission 02: recognise known species, flag unknown biological observations without forcing them into a known class, separate environmental noise from real signals, and cluster, rank and explain unknowns.

- **Targets (Dataset Plan v5):** mammals, reptiles and amphibians in images; mammals, amphibians and insects in audio.
- **Non-targets:** birds appear only as auxiliary outliers and in Western Ghats soundscapes. Reptiles are image-only (almost silent). Bats are excluded from audio (ultrasonic).
- **Design:** encoders stay frozen and only small heads are trained. Training takes minutes on an 8 GB laptop GPU (peak VRAM 0.88 GB, BioCLIP 2), so the team can retrain on event day.

## 3. Base data

### 3.1 Sources

All data is public and licensed for research. Media is not re-hosted; the repository holds only manifests, code and metrics.

| Source | Modality | What it gives | Files | Species | Size | Licence |
|---|---|---|---|---|---|---|
| AnimalCLAP (iNaturalist sounds) | Audio | Frogs, mammals, insects: known and unknown | 2,817 | 70 | 4.98 GB | CC-BY / CC-BY-NC per file |
| InsectSet459 | Audio | Cicadas and Orthoptera | 491 | 16 | 0.75 GB | CC-BY 4.0 |
| BirdCLEF 2024 (Kaggle) | Audio | 60 bird species as outliers; 150 Western Ghats soundscapes | 600 + 150 | 60 | 0.18 GB | Competition rules |
| ESC-50 | Audio | Noise (rain, wind, engines, human) and domestic animals | 1,996 | 50 classes | 0.88 GB | CC-BY-NC 3.0 |
| GBIF sound records (India) | Audio | Indian frogs (*Uperodon*, *Raorchestes*, *Nyctibatrachus*) | 140 | 13 | 0.28 GB | CC0 / CC-BY / CC-BY-NC |
| iNaturalist photos (via GBIF) | Images | Western Ghats mammals, reptiles, amphibians | 3,624 | 22 | 1.96 GB | CC-BY / CC-BY-NC |
| WCS Camera Traps (LILA BC) | Images | Trap frames, empty frames (noise), outliers | 2,697 | 24 | 1.17 GB | CDLA-Permissive 1.0 |
| LILA Small Animals | Images | US reptiles and amphibians in real trap frames | 863 | 64 | 0.53 GB | As listed on LILA BC |
| SWG Camera Traps (LILA BC) | Images | Bengal monitor and others in traps | 203 | 3 | 0.29 GB | As listed on LILA BC |
| SmartWilds (Imageomics) | Audio + images | Synchronised camera traps and acoustic monitors, Ohio | 18,165 | - | 6.86 GB | CC0 1.0 |

*Table 1. Sources after cleaning (silver layer). SmartWilds was still downloading when this was written.*

![Spectrograms](figures/09_fig_spectrograms.png)

*Figure 2. Mel spectrograms of training audio: a frog, an insect chorus, a mammal and rain (noise). Insect choruses are broadband like rain, so the noise gate uses content, not only spectral flatness.*

### 3.2 Splits

Splits are **grouped** so that no recordist (audio) or photographer or camera location (images) appears in two splits: 60 / 20 / 20 to train / validation / test, seed 2026, at most 10 clips per species and recordist. Each species has **one role across both modalities**. Frozen hash `b99bce195a40e972993cc1414d0a90fe03654b75af711c1ff26fce7968331a54`.

| Role | Meaning | Audio train / val / test | Images train / val / test |
|---|---|---|---|
| known | Species the heads learn | 1,733 / 450 / 454 | 2,684 / 905 / 907 |
| validation unknown | Unseen species that tune open-set thresholds | - / 247 / - | - / 603 / - |
| test unknown | Unseen species sealed until the final test | - / - / 246 | - / - / 720 |
| noise | Rain, wind, engines, human, empty frames | 909 / 303 / 304 | 334 / 114 / 114 |
| outlier exposure / aux | Non-target species shown in training as "not known" | 848 birds / - / - | 294 / - / - |
| probe | Real animal sounds outside our classes (must not be noise) | 288 / 96 / 96 | - |
| herp trap test | Reptiles and amphibians in traps from other sites | - | - / - / 658 |

*Table 2. Files per role and split. ESC-50 noise follows its own folds: 1–3 train, 4 validation, 5 test.*

An unknown is **near** if it shares a genus or family with a known species, and **far** otherwise. Both are reported.

### 3.3 Cleaning

- SHA-256 duplicates and near-duplicate photos (perceptual hash ≤ 4): 306 rows quarantined, each with a reason.
- After embedding, pairs with cosine similarity above 0.98 were removed: 98 images and 6 audio clips.
- The build stops if any file URL or hash sits in two rows, or any (species, group) sits in two splits. Both were 0 at freeze.

## 4. Taxonomy

Every record carries **kingdom → phylum → class → order → family → genus → species**. Names were matched to the **GBIF Backbone Taxonomy**: all 80 species re-checked, 79 exact matches; *Sceloporus* matched at genus rank, as intended.

> GBIF's backbone has no class "Reptilia": lizards and snakes are filed under class Squamata with no order. Tables mark these with \* (Reptilia / Squamata). GBIF returns the older genus *Hemitragus* for the Nilgiri tahr.

![Taxonomy](figures/09_fig_taxonomy.png)

*Figure 3. Known species by class and order. Audio: 12 amphibians, 10 mammals, 8 insects. Images: 12 mammals, 6 reptiles, 4 amphibians.*

### 4.1 Known audio species (30)

| Common name | Scientific name | Class | Order | Family | Files |
|---|---|---|---|---|---|
| American Toad | *Anaxyrus americanus* | Amphibia | Anura | Bufonidae | 80 |
| Duttaphrynus melanostictus | *Duttaphrynus melanostictus* | Amphibia | Anura | Bufonidae | 80 |
| Gulf Coast Toad | *Incilius nebulifer* | Amphibia | Anura | Bufonidae | 77 |
| Eastern Narrow-mouthed Toad | *Gastrophryne carolinensis* | Amphibia | Anura | Microhylidae | 79 |
| Western Narrow-mouthed Toad | *Gastrophryne olivacea* | Amphibia | Anura | Microhylidae | 77 |
| East Asian Ornate Chorus Frog | *Microhyla fissipes* | Amphibia | Anura | Microhylidae | 79 |
| American Bullfrog | *Lithobates catesbeianus* | Amphibia | Anura | Ranidae | 80 |
| Green Frog | *Lithobates clamitans* | Amphibia | Anura | Ranidae | 80 |
| Northern Leopard Frog | *Lithobates pipiens* | Amphibia | Anura | Ranidae | 79 |
| Wood Frog | *Lithobates sylvaticus* | Amphibia | Anura | Ranidae | 77 |
| Black-spotted Frog | *Pelophylax nigromaculatus* | Amphibia | Anura | Ranidae | 46 |
| Marsh Frog | *Pelophylax ridibundus* | Amphibia | Anura | Ranidae | 79 |
| Floury Baker | *Aleeta curvicosta* | Insecta | Hemiptera | Cicadidae | 110 |
| Ash Cicada | *Cicada orni* | Insecta | Hemiptera | Cicadidae | 159 |
| Green Grocer | *Cyclochila australasiae* | Insecta | Hemiptera | Cicadidae | 126 |
| Cassin's 17-year Cicada | *Magicicada cassini* | Insecta | Hemiptera | Cicadidae | 86 |
| Decim Periodical Cicadas | *Magicicada septendecim* | Insecta | Hemiptera | Cicadidae | 84 |
| Black Prince | *Psaltoda plaga* | Insecta | Hemiptera | Cicadidae | 117 |
| Silver Princess | *Yoyetta celis* | Insecta | Hemiptera | Cicadidae | 159 |
| Common True Katydid | *Pterophylla camellifolia* | Insecta | Orthoptera | Tettigoniidae | 160 |
| Western Roe Deer | *Capreolus capreolus* | Mammalia | Artiodactyla | Cervidae | 79 |
| Muntiacus | *Muntiacus* | Mammalia | Artiodactyla | Cervidae | 80 |
| Sus scrofa | *Sus scrofa* | Mammalia | Artiodactyla | Suidae | 27 |
| Coyote | *Canis latrans* | Mammalia | Carnivora | Canidae | 80 |
| Red Fox | *Vulpes vulpes* | Mammalia | Carnivora | Canidae | 80 |
| Funambulus palmarum | *Funambulus palmarum* | Mammalia | Rodentia | Sciuridae | 57 |
| California Ground Squirrel | *Otospermophilus beecheyi* | Mammalia | Rodentia | Sciuridae | 80 |
| Eastern Gray Squirrel | *Sciurus carolinensis* | Mammalia | Rodentia | Sciuridae | 80 |
| Eastern Chipmunk | *Tamias striatus* | Mammalia | Rodentia | Sciuridae | 80 |
| American Red Squirrel | *Tamiasciurus hudsonicus* | Mammalia | Rodentia | Sciuridae | 80 |

### 4.2 Known image species (22)

| Common name | Scientific name | Class | Order | Family | Files |
|---|---|---|---|---|---|
| Asian common toad | *Duttaphrynus melanostictus* | Amphibia | Anura | Bufonidae | 196 |
| Skipper frog | *Euphlyctis cyanophlyctis* | Amphibia | Anura | Dicroglossidae | 200 |
| Indian bullfrog | *Hoplobatrachus tigerinus* | Amphibia | Anura | Dicroglossidae | 198 |
| Common tree frog | *Polypedates maculatus* | Amphibia | Anura | Rhacophoridae | 199 |
| Gaur | *Bos gaurus* | Mammalia | Artiodactyla | Bovidae | 198 |
| Nilgiri tahr | *Nilgiritragus hylocrius* | Mammalia | Artiodactyla | Bovidae | 198 |
| Muntiacus | *Muntiacus* | Mammalia | Artiodactyla | Cervidae | 250 |
| Sambar | *Rusa unicolor* | Mammalia | Artiodactyla | Cervidae | 246 |
| Wild boar | *Sus scrofa* | Mammalia | Artiodactyla | Suidae | 250 |
| Tiger | *Panthera tigris* | Mammalia | Carnivora | Felidae | 160 |
| Asian palm civet | *Paradoxurus hermaphroditus* | Mammalia | Carnivora | Viverridae | 170 |
| Bonnet macaque | *Macaca radiata* | Mammalia | Primates | Cercopithecidae | 197 |
| Nilgiri langur | *Semnopithecus johnii* | Mammalia | Primates | Cercopithecidae | 200 |
| Asian elephant | *Elephas maximus* | Mammalia | Proboscidea | Elephantidae | 245 |
| Palm squirrel | *Funambulus palmarum* | Mammalia | Rodentia | Sciuridae | 197 |
| Indian giant squirrel | *Ratufa indica* | Mammalia | Rodentia | Sciuridae | 196 |
| Garden lizard | *Calotes versicolor* | Reptilia\* | Squamata | Agamidae | 199 |
| Rat snake | *Ptyas mucosa* | Reptilia\* | Squamata | Colubridae | 197 |
| Spectacled cobra | *Naja naja* | Reptilia\* | Squamata | Elapidae | 200 |
| Keeled grass skink | *Eutropis carinata* | Reptilia\* | Squamata | Scincidae | 200 |
| Bengal monitor | *Varanus bengalensis* | Reptilia\* | Squamata | Varanidae | 201 |
| Russells viper | *Daboia russelii* | Reptilia\* | Squamata | Viperidae | 199 |

### 4.3 Unknown species

| Split | Name | Scientific name | Class | Family | Near / far | Files |
|---|---|---|---|---|---|---|
| Validation | Spring Peeper | *Pseudacris crucifer* | Amphibia | Hylidae | far | 48 |
| Validation | Common Eastern Froglet | *Crinia signifera* | Amphibia | Myobatrachidae | far | 50 |
| Validation | Scissor Grinder | *Neotibicen pruinosus* | Insecta | Cicadidae | near | 100 |
| Validation | Southern Flying Squirrel | *Glaucomys volans* | Mammalia | Sciuridae | near | 49 |
| Test | Uperodon | *Uperodon* | Amphibia | Microhylidae | near | 12 |
| Test | Ticking Frog | *Geocrinia leai* | Amphibia | Myobatrachidae | far | 7 |
| Test | Nyctibatrachus | *Nyctibatrachus* | Amphibia | Nyctibatrachidae | far | 12 |
| Test | Rio Grande Leopard Frog | *Lithobates berlandieri* | Amphibia | Ranidae | near | 48 |
| Test | Raorchestes | *Raorchestes* | Amphibia | Rhacophoridae | far | 50 |
| Test | Plains Cicada | *Megatibicen dealbatus* | Insecta | Cicadidae | near | 60 |
| Test | Slightly Musical Conehead Katydid | *Neoconocephalus exiliscanorus* | Insecta | Tettigoniidae | near | 7 |
| Test | Domestic Dog | *Canis familiaris* | Mammalia | Canidae | near | 22 |
| Test | Leopard | *Panthera pardus* | Mammalia | Felidae | far | 2 |
| Test | Mountain Brush-tailed Possum | *Trichosurus cunninghami* | Mammalia | Phalangeridae | far | 6 |
| Test | Yellow-bellied Marmot | *Marmota flaviventris* | Mammalia | Sciuridae | near | 12 |
| Test | Asian House Gecko | *Hemidactylus frenatus* | Reptilia\* | Gekkonidae | far | 8 |

*Table 3a. Audio unknowns.*

| Split | Name | Scientific name | Class | Family | Near / far | Files |
|---|---|---|---|---|---|---|
| Validation | Mainland serow | *Capricornis sumatraensis* | Mammalia | Bovidae | near (pipeline tag: far) | 199 |
| Validation | Malayan porcupine | *Hystrix brachyura* | Mammalia | Hystricidae | far | 199 |
| Validation | Gartersnake | *Thamnophis* | Reptilia\* | Colubridae | near (pipeline tag: far) | 105 |
| Validation | Fence lizard | *Sceloporus* | Reptilia\* | Phrynosomatidae | far (pipeline tag: near) | 100 |
| Test | Night frogs | *Nyctibatrachus* | Amphibia | Nyctibatrachidae | far (pipeline tag: near) | 99 |
| Test | Malabar gliding frog | *Rhacophorus malabaricus* | Amphibia | Rhacophoridae | near | 100 |
| Test | Dhole | *Cuon alpinus* | Mammalia | Canidae | far | 87 |
| Test | Leopard | *Panthera pardus* | Mammalia | Felidae | near | 81 |
| Test | Leopard cat | *Prionailurus bengalensis* | Mammalia | Felidae | near | 97 |
| Test | Small indian civet | *Viverricula indica* | Mammalia | Viverridae | near | 56 |
| Test | Wg flying lizard | *Draco dussumieri* | Reptilia\* | Agamidae | near | 100 |
| Test | Indian rock python | *Python molurus* | Reptilia\* | Pythonidae | far (pipeline tag: near) | 100 |

*Table 3b. Image unknowns. "pipeline tag" marks the 5 species whose near/far tag in the pipeline is wrong (section 9, open issue 2); the corrected tag comes first.*

### 4.4 Placing unknowns in the taxonomy

A flagged unknown gets only higher ranks (family, sometimes genus), never a species. The candidate list comes from the full **iNaturalist taxonomy export** (79,072 rows: 1,643 families, 77,411 genera), never from our own splits.

| Method (validation unknowns) | Family top-1 | Family top-3 | Genus top-1 |
|---|---|---|---|
| Audio: nearest family prototype, Perch 2.0 train embeddings (chosen) | 0.52 | 0.59 | 0.00\* |
| Audio: BioLingual zero-shot prompts | 0.01 | 0.02 | 0.00 |
| Images: BioCLIP 2 zero-shot, full-rank prompts (chosen) | 0.16 | 0.25 | 0.12 |
| Images: nearest family prototype, train embeddings | 0.11 | 0.17 | 0.11 |

*Table 4. \*A prototype cannot name a genus it has never seen. On test, family accuracy on flagged unknowns was 0.36 (audio) and 0.04 (images).*

## 5. Embedding explorer

The [Imageomics emb-explorer](https://github.com/Imageomics/emb-explorer) is an open-source Streamlit app (MIT). It:
- loads precomputed embeddings;
- projects them with UMAP, t-SNE or PCA;
- runs KMeans;
- colours points by any taxonomy column;
- shows each record's full taxonomy on click.

![emb-explorer demo](figures/09_hf_emb_explorer_demo.png)

*Figure 4a. The public [emb-explorer demo](https://huggingface.co/spaces/netzhang/emb-explorer-demo): t-SNE of 960 BioCLIP embeddings with KMeans controls.*

We export the same format:
- `gold/results/emb_explorer_images.parquet`: 7,485 rows, 768-d BioCLIP 2.
- `gold/results/emb_explorer_audio.parquet`: 6,200 rows, Perch 2.0.

Each file holds taxonomy columns, source, bucket, KMeans cluster, and UMAP and t-SNE coordinates. **Test rows carry no labels:** taxonomy, role, bucket and path are blank and IDs are hashed, enforced by a unit test.

![Image embeddings](figures/09_fig_emb_images.png)

*Figure 4b. Our BioCLIP 2 image embeddings (train + validation), coloured by class. Mammals, reptiles and amphibians separate; empty camera frames (red) sit in the centre.*

![Audio embeddings](figures/09_fig_emb_audio.png)

*Figure 4c. Our Perch 2.0 audio embeddings, coloured by class. "other" is the auxiliary birds and ESC-50 animal sounds.*

Open our files locally (nothing is uploaded):

```bash
git clone https://github.com/Imageomics/emb-explorer && cd emb-explorer
uv venv && uv pip install -e .
emb-precalculated   # then load gold/results/emb_explorer_images.parquet
```

## 6. Models and methods

| Step | Method | Why | Ref |
|---|---|---|---|
| Audio encoder | Perch 2.0 (frozen), 5 s windows, max-pooled | Won the encoder comparison: val macro-F1 0.887 vs 0.859 BioLingual, 0.793 AnimalCLAP | [1] |
| Image encoder | BioCLIP 2 (frozen) on MegaDetector v6 crops | Trained on 214 M organism images; embeddings follow the taxonomy | [2], [3] |
| Species heads | Logistic regression + class prototypes, outlier exposure | Fast and stable on small data | [16] |
| Label cleaning | Confident learning on out-of-fold predictions | Flags mislabelled training clips | [15] |
| Calibration | Temperature scaling on validation | ECE 0.24 → 0.02 (audio), 0.28 → 0.02 (images) | [13] |
| Noise gate | Embedding + quality features | Insect choruses kept as biological (99.6 %) | - |
| Open-set score | Energy (audio), max softmax probability (images); cut tuned on validation unknowns | Best validation AUROC among MSP, energy, kNN, relative Mahalanobis | [12], [24], [25] |
| Prediction sets | Split conformal, α = 0.1 | Coverage 0.90 on validation and test | [14] |
| Audio + image fusion | Evidential fusion (TMC) weighted by quality (QMF) | Handles a missing or noisy modality | [9], [10] |
| Discovery | GCD semi-supervised k-means; HDBSCAN compared | Groups unknowns into candidate species | [11], [26] |
| Discovery loop | Label 3–5 examples, retrain, rescan the archive | Demo: 4 examples found 27 of 33 held-out clips | - |

## 7. Results

All results come from running the **shipped `predict` tool** on copies of the files under random names, so no label can come from a path. Validation was used for every choice; test was run once at the end.

![Results](figures/09_fig_results.png)

*Figure 5. End-to-end results, validation vs test.*

| Metric | Audio val | Audio test | Images val | Images test |
|---|---|---|---|---|
| Species top-1 | 0.887 | 0.886 | 0.851 | 0.861 |
| Species macro-F1 | 0.873 | 0.862 | 0.852 | 0.862 |
| Known labelled "known" | 85 % | 87 % | 71 % | 68 % |
| Correct species and labelled known | 79 % | 81 % | 70 % | 68 % |
| Unknown AUROC | 0.894 | 0.910 | 0.872 | 0.761 |
| near unknowns | 0.885 | 0.874 | 0.860† | 0.771† |
| far unknowns | 0.908 | 0.979 | 0.883† | 0.745† |
| Unknowns flagged | 81 % | 78 % | 87 % | 72 % |
| Noise precision / recall | 0.93 / 0.97 | 0.93 / 0.95 | 0.55 / 0.68 | 0.59 / 0.74 |
| ECE | 0.040 | 0.049 | 0.027 | 0.036 |
| Conformal coverage | 0.902 | 0.899 | 0.901 | 0.904 |
| 4-bucket macro-F1 | 0.875 | 0.867 | 0.722 | 0.719 |

*Table 5. Source files: `reports/val/via_predict.json`, `reports/test/via_predict.json`. †Image near/far re-sliced with corrected tags (section 9).*

| Discovery (validation) | Audio: accuracy all / new | Images: accuracy all / new |
|---|---|---|
| GCD semi-supervised k-means | 0.84 / 0.92 | 0.60 / 0.43 (chosen) |
| HDBSCAN | 0.80 / 0.93 (chosen) | 0.58 / 0.35 |

Reproduce:

```bash
python -m ooty_ml run-stage-a                                   # T2–T17 from the frozen splits, seed 2026
python -m ooty_ml evaluate --split val --via-predict --out reports/val_vp
python -m ooty_ml predict --input <folder> --out preds.parquet
```

## 8. Limits

- **Pretraining overlap.** Perch 2.0 and BioCLIP 2 were trained partly on iNaturalist, our main source.
  - On recordings outside AnimalCLAP's training split, AnimalCLAP's macro-F1 fell from 0.79 to 0.48 and Perch 2.0's from 0.89 to 0.80.
  - Organiser field data will likely score lower.
- **Clean recordings.** iNaturalist clips usually hold one animal close to the microphone; forest soundscapes overlap.
- **Fusion is barely validated.** Only one known species appears in both modalities. Fusion was checked on 20 simulated pairs and 20 SmartWilds pairs.
- **Image open-set and placement are weak:** AUROC 0.76 on test, and family placement 0.04 for flagged unknown photos.
- **Hand-set settings, not tuned:** 5 s windows, detector cutoff 0.20, and a 50/50 head ensemble.

## 9. Audit trail

The pipeline was built by a coding agent; every claim was checked against the files on disk.

| # | Issue found | Effect if missed | Fix |
|---|---|---|---|
| 1 | Muntjac was both a species and a genus class | Two labels for one animal | Merged |
| 2 | Validation unknowns all far, no insect | Thresholds tuned on the easy case | 2 near + 2 far, incl. an insect |
| 3 | AnimalCLAP grouped by observation, not recordist | Same recordist in train and test | iNaturalist observer lookup (3,313 / 3,320) |
| 4 | A species known in audio was unknown in images | Contradictory roles | One role per species, pinned |
| 5 | Test unknowns silently re-drawn | Signed-off test set changed | Restored and pinned |
| 6 | 3 audio URLs in several species' rows | Duplicates across splits | Dropped; URL and hash gate |
| 7 | Audio noise had no split | Noise cut untunable and untestable | ESC-50 folds 1–3 / 4 / 5 |
| 8 | Test photos dropped when MegaDetector found nothing | Test filtered by the model | Relabel only in training |
| 9 | Taxonomy candidates built from our own splits | Answers leaked to placement | External iNaturalist vocabulary |
| 10 | Explorer export kept test paths and roles | Test labels visible | Stripped and hashed; unit test |
| 11 | `predict` compared a score with another score's threshold | 0 % of known animals labelled known | Shared scoring module; val-tuned cuts |
| 12 | Image noise gate used picture quality only | 25 % of unknown photos called empty | Content + quality: 10 % |
| Open 1 | 26 image species unmatched to the taxonomy | Empty class in exports and predictions | Use the GBIF matches in section 4 |
| Open 2 | Near/far tags wrong for 5 image unknowns | Near/far breakdown mis-sliced | Recompute tags from the fixed taxonomy |

## 10. Event-day plan

Organiser data arrives at 12:00 with a two-hour window.

1. Copy the data as it is, profile it and map its names to the GBIF taxonomy.
2. Check overlap with our data (hash, perceptual hash, embedding) before anything else.
3. **B1:** test all their labelled data with the model unchanged.
4. **B2:** split by site, recorder or camera. Adapt the heads on 20–30 % and test on the other 70–80 %. Never tune on the held-out part.

Command: `python -m ooty_ml intake --input <organiser-folder>`.

## 11. References

1. van Merriënboer et al. *Perch 2.0: The Bittern Lesson for Bioacoustics.* [arXiv:2508.04665](https://arxiv.org/abs/2508.04665), 2025.
2. Gu et al. *BioCLIP 2: Emergent Properties from Scaling Hierarchical Contrastive Learning.* NeurIPS 2025. [arXiv:2505.23883](https://arxiv.org/abs/2505.23883).
3. Hernandez et al. *Pytorch-Wildlife: A Collaborative Deep Learning Framework for Conservation* (MegaDetector). [arXiv:2405.12930](https://arxiv.org/abs/2405.12930).
4. Shinoda et al. *AnimalCLAP: Taxonomy-Aware Language-Audio Pretraining for Species Recognition and Trait Inference.* ICASSP 2026. [arXiv:2603.22053](https://arxiv.org/abs/2603.22053).
5. Robinson et al. *Transferable Models for Bioacoustics with Human Language Supervision* (BioLingual). [arXiv:2308.04978](https://arxiv.org/abs/2308.04978).
6. Faiß, Ghani, Stowell. *InsectSet459: an open dataset of insect sounds for bioacoustic machine learning.* Scientific Data, 2026. [arXiv:2503.15074](https://arxiv.org/abs/2503.15074).
7. Piczak. *ESC: Dataset for Environmental Sound Classification.* ACM Multimedia 2015. [doi:10.1145/2733373.2806390](https://doi.org/10.1145/2733373.2806390).
8. Kline et al. *SmartWilds: Multimodal Wildlife Monitoring Dataset.* [arXiv:2509.18894](https://arxiv.org/abs/2509.18894).
9. Han, Zhang, Fu, Zhou. *Trusted Multi-View Classification.* ICLR 2021. [arXiv:2102.02051](https://arxiv.org/abs/2102.02051).
10. Zhang et al. *Provable Dynamic Fusion for Low-Quality Multimodal Data* (QMF). ICML 2023. [arXiv:2306.02050](https://arxiv.org/abs/2306.02050).
11. Vaze, Han, Vedaldi, Zisserman. *Generalized Category Discovery.* CVPR 2022. [arXiv:2201.02609](https://arxiv.org/abs/2201.02609).
12. Liu, Wang, Owens, Li. *Energy-based Out-of-distribution Detection.* NeurIPS 2020. [arXiv:2010.03759](https://arxiv.org/abs/2010.03759).
13. Guo, Pleiss, Sun, Weinberger. *On Calibration of Modern Neural Networks.* ICML 2017. [arXiv:1706.04599](https://arxiv.org/abs/1706.04599).
14. Angelopoulos, Bates. *A Gentle Introduction to Conformal Prediction.* [arXiv:2107.07511](https://arxiv.org/abs/2107.07511).
15. Northcutt, Jiang, Chuang. *Confident Learning: Estimating Uncertainty in Dataset Labels.* JAIR 2021. [arXiv:1911.00068](https://arxiv.org/abs/1911.00068).
16. Hendrycks, Mazeika, Dietterich. *Deep Anomaly Detection with Outlier Exposure.* ICLR 2019. [arXiv:1812.04606](https://arxiv.org/abs/1812.04606).
17. McInnes, Healy, Melville. *UMAP.* [arXiv:1802.03426](https://arxiv.org/abs/1802.03426).
18. van der Maaten, Hinton. *Visualizing Data using t-SNE.* [JMLR 9, 2008](https://www.jmlr.org/papers/v9/vandermaaten08a.html).
19. Imageomics. [emb-explorer](https://github.com/Imageomics/emb-explorer) and [Hugging Face demo](https://huggingface.co/spaces/netzhang/emb-explorer-demo).
20. [GBIF Backbone Taxonomy, species match API](https://api.gbif.org/v1/species/match).
21. [iNaturalist open data (taxonomy export)](https://github.com/inaturalist/inaturalist-open-data).
22. [LILA BC](https://lila.science): WCS Camera Traps, SWG Camera Traps, Small Animals.
23. [BirdCLEF 2024, Kaggle](https://www.kaggle.com/competitions/birdclef-2024).
24. Hendrycks, Gimpel. *A Baseline for Detecting Misclassified and Out-of-Distribution Examples.* ICLR 2017. [arXiv:1610.02136](https://arxiv.org/abs/1610.02136).
25. Ren et al. *A Simple Fix to Mahalanobis Distance for Improving Near-OOD Detection.* [arXiv:2106.09022](https://arxiv.org/abs/2106.09022).
26. McInnes, Healy, Astels. *hdbscan.* JOSS 2017. [doi:10.21105/joss.00205](https://doi.org/10.21105/joss.00205).
27. [Imageomics SmartWilds collection](https://huggingface.co/collections/imageomics/smartwilds) (camera traps, bioacoustic monitors, drones, metadata).

Further papers supplied by the author, to annotate:
- https://paperswithcode.co/share/bd671e8c-170e-4f44-a62a-d58ffaba3d83
- https://paperswithcode.co/share/dea2697f-94ab-452c-b634-c4349b2722aa
- https://paperswithcode.co/share/42560f00-40fa-40b7-8ee4-19cb63e6e5cb
- https://paperswithcode.co/share/fd81627b-1e08-42e4-b13d-84cbe63c805b
