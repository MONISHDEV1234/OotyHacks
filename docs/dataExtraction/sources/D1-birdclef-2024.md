# D1 — BirdCLEF 2024 (Kaggle)

| Owner | Steps | Size (est.) | Licence | Key needed |
|---|---|---|---|---|
| B (A for metadata + splits) | E1 (metadata), E2 (audio) | ≈ 1.5 GB | Competition rules; each clip keeps its Xeno-canto licence; **never re-host** | Kaggle token + rules accepted |

## Why we use it
182 bird species from the Western Ghats, assembled for BirdCLEF 2024 with Xeno-canto recordings, plus **8,444 unlabelled 4-minute soundscapes from Western Ghats sites**. It gives our known, validation-unknown, test-unknown and auxiliary bird species (`04` § 2) and real field soundscapes for self-training, clustering and the soundscape explorer.

## What is in it
| File | Content |
|---|---|
| `train_metadata.csv` | One row per clip: `primary_label` (eBird code), `secondary_labels`, `type`, `latitude`, `longitude`, `scientific_name`, `common_name`, `author`, `license`, `rating`, `url`, `filename` (`<primary_label>/XC<id>.ogg`) |
| `eBird_Taxonomy_v2021.csv` | eBird code → scientific/common name, family, order |
| `train_audio/<primary_label>/XC<id>.ogg` | Clips, 32 kHz OGG |
| `unlabeled_soundscapes/<id>.ogg` | 8,444 soundscapes, 4 min each, 32 kHz |

## What we take
- Metadata files (E1).
- Clips listed in `data/manifests/plan_audio.parquet` after E1b: ≈ 2,000 at the default caps (40 known × 25, 16 unknown × 25, ≤ 60 auxiliary × 10).
- 150 soundscapes chosen with the seed: 120 `soundscape_train`, 30 `soundscape_demo`.

## Method
```bash
# E1 — metadata
kaggle competitions download -c birdclef-2024 -f train_metadata.csv      -p data/bronze/birdclef/meta
kaggle competitions download -c birdclef-2024 -f eBird_Taxonomy_v2021.csv -p data/bronze/birdclef/meta
# E2 — one file at a time from the plan (the module does this with the Kaggle Python API, 6 workers)
kaggle competitions download -c birdclef-2024 -f train_audio/asbfly/XC134896.ogg -p data/bronze/birdclef/audio/asbfly
```
- Python: `KaggleApi().competition_download_file("birdclef-2024", file_name, path=...)`.
- A file may arrive zipped (`<name>.zip`): unzip, delete the zip, then verify.
- Soundscape names: list `unlabeled_soundscapes/` with `competition_list_files` and its page token (verify that listing reaches all 8,444; fallback: list once inside a Kaggle notebook and save the list as `backend/config/soundscape_list.txt`).
- Verify every file with `soundfile.info`: 32 kHz, duration > 0.

## Manifest fields
`item_id` = `XC<id>` (soundscapes: file stem) · `species_raw` = `primary_label` · `scientific_name` · `group_id` = `author` · `licence` from the `license` column (normalise to SPDX-like: `CC-BY-NC-SA-4.0`, …) · `attribution` = `author` + Xeno-canto URL · `lat`/`lon` from metadata · `duration_s`, `sample_rate` · `role` and `split` from the plan.

## Checks
- All planned files `ok` (≥ 95% per role); decode at 32 kHz.
- No recordist in two splits of one species (check 7).
- Secondary labels: clips whose `secondary_labels` contain an unknown species are **excluded from known training** and logged (prevents unknowns leaking into the known heads).

## Fallbacks
- Throttled: 3 workers; or embed inside a Kaggle notebook (data mounted at `/kaggle/input/birdclef-2024`, free GPU after phone verification) and download only embeddings + demo clips.
- Full zip (≈ 23 GB, reported) overnight on a fast connection.
- No Kaggle access at all: BirdSet (Hugging Face) filtered to the BirdCLEF 2024 species list.

## Verify on first run
Soundscape listing reaches 8,444 · whether single-file downloads arrive zipped · per-file rate.
