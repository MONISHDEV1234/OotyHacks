# 01 — Overview

## Goal
Build a clean, reproducible **bronze layer** (raw files exactly as downloaded, each recorded in a manifest) for every dataset and model Blueprint v4 needs, plus the frozen species splits — fast enough to run in ≈ 2–2.5 h with four people, and safe to re-run after any failure.

## What we extract
| ID | Source | Role in the system | Target pull | Licence |
|---|---|---|---|---|
| D1 | BirdCLEF 2024 | Known, unknown and auxiliary birds; unlabelled Western Ghats soundscapes | ≈ 2,000 clips (v4 budget ≤ 3.7k) + 150 soundscapes | Competition rules; Xeno-canto licence per clip; never re-host |
| D2 | ESC-50 | Noise bank (abiotic + human); out-of-taxon probes | 2,000 clips (all) | CC BY-NC 3.0 |
| D3 | GBIF registry | Location / month / elevation priors; species list; messy-data demo (4A); Adaption input | 748,666 rows (checked live) | Per dataset; cite the download DOI |
| D4 | WCS Camera Traps | Real camera-trap frames: known and unknown mammals, empty and night frames | ≈ 2.3k frames | CDLA-Permissive 1.0 |
| D5 | iNaturalist via GBIF | Nilgiri endemics missing from WCS (tahr, langur, giant squirrel, gaur) | 4 × 100 photos | CC0 / CC-BY / CC-BY-NC per photo |
| D6 | IUCN via GBIF | Threat weight in the priority score | One category per species | Use only; don't redistribute |
| D7 | Elevation | Elevation for every coordinate (only 1,989 GBIF rows have one) | Unique coordinates at 0.001° | Free; attribute Copernicus |
| D8 | Adaption | Explanation and preference text, data-quality report, Tamil | 1,000 + 500 rows | Ours; labelled synthetic |
| D9 | SmartWilds | Real synchronised audio + camera: fits λ, validates fusion and missing modalities | One 24 h window ≈ 0.45 GB | CC0 |
| M1 | Model weights | Perch 2.0, BioCLIP 2, MegaDetector, AnimalCLAP, BioLingual, BirdNET Geomodel | ≈ 4 GB (est.) | Per model |
| O1 | Organiser data | Becomes the primary data at 12:00 | ? | Organiser terms |

## Principles
1. **Metadata first.** E1 pulls only metadata; the species splits (E1b) decide exactly which media files to fetch. We never download "everything just in case".
2. **One manifest row per file**, with hash, licence and attribution. If it isn't in the manifest, it doesn't exist.
3. **Bronze is read-only.** Cleaning happens in silver; nothing overwrites raw files.
4. **Every step is re-runnable** and resumes where it stopped; failures go to a retry list.
5. **Polite and private.** Generic User-Agent, per-host limits, backoff; secrets only from `.env`, never logged.
6. **Splits are frozen** after a 10-minute team sign-off; their hash is recorded so results are reproducible.
7. **Organiser data uses the same pipeline** — no special code path at 12:00.

## Totals and timing (est.)
- Data ≈ 4.3 GB · model weights ≈ 4 GB · Python env with CUDA PyTorch ≈ 6 GB → keep **≥ 20 GB free**.
- Wall clock ≈ 2–2.5 h with four people at ~50 Mbps; the GBIF download job runs asynchronously (minutes to hours) and is submitted first.
