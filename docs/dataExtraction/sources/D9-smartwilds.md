# D9 — SmartWilds (core validation set)

| Owner | Steps | Size (est.) | Licence | Key needed |
|---|---|---|---|---|
| A | E1 (file index), E9 (24 h slice) | ≈ 0.45 GB | CC0 (credit The Wilds / Imageomics) | HF token recommended |

## Why we use it
The only openly licensed dataset with **real, synchronised camera traps and acoustic recorders** at the same site (The Wilds, Ohio; arXiv 2509.18894). We use it to fit the fusion's single parameter λ and to measure fused vs single-modality results and missing-modality behaviour on real paired data. It is **not** used for species training (wrong region).

## Facts checked live (19 Dec 2026)
| Repo (Hugging Face datasets) | Files | Size | Licence |
|---|---|---|---|
| `imageomics/thewilds_bioacousticmonitors` | 317 | 6.3 GB | CC0 |
| `imageomics/thewilds_cameratraps` | 20,023 | (images + videos) | CC0 |

## Method
1. **E1 index:** `HfApi().list_repo_tree(repo_id, repo_type="dataset", recursive=True)` for both repos → `data/bronze/smartwilds/index.parquet` (`path, size, sensor_id, timestamp`).
2. **Timestamps:** parse from file names (verify the format). If names carry no times, read EXIF `DateTimeOriginal` from ~50 camera files and the audio file headers, then infer the naming scheme.
3. **Pick the window:** for every 24 h window, count camera triggers in hours covered by audio; choose the window with the most covered triggers. Prefer a camera and recorder that are co-located (sensor map from the dataset card; verify).
4. **Budget:** if the window across all sensors is > 1 GB, keep only the best co-located camera + recorder pair. Exclude videos (`*.mp4`, `*.MP4`) — still frames only.
5. **E9 download:**
```python
snapshot_download(repo_id="imageomics/thewilds_bioacousticmonitors", repo_type="dataset",
                  allow_patterns=chosen_audio, local_dir="data/bronze/smartwilds/audio")
snapshot_download(repo_id="imageomics/thewilds_cameratraps", repo_type="dataset",
                  allow_patterns=chosen_frames, local_dir="data/bronze/smartwilds/camera")
```
6. **Labels for λ:** SmartWilds has almost no species labels. Label ≈ 100 paired events (frame + overlapping audio) with BioCLIP 2 suggestions checked by a person, saved as `data/bronze/smartwilds/paired_labels.csv` (`event_id, frame, audio, t0, t1, species, labeller`). If there is no time, fit λ on simulated pairs only and say so on the slides.

## Manifest fields
`item_id` = repo path · `location_id` = `sensor_id` · `recorded_at` · `role` = `validation` · `licence` = `CC0-1.0` · `attribution` = "SmartWilds, The Wilds / Imageomics (arXiv 2509.18894)".

## Checks
Chosen 24 h has continuous audio coverage · camera triggers in ≥ 12 of the 24 hours · all files decode.
