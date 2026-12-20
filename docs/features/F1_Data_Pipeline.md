# F1 — Data Preprocessing & Integration

**PS2 section:** 4A · **Research basis:** [07_Datasets](../research/07_Datasets.md), [02_Bioacoustics](../research/02_Bioacoustics.md), [03_Vision](../research/03_Vision_CameraTrap.md)

## Goal
Turn messy audio, images and tables into one clean `Observation` table that every other feature reads.

## Common schema
```
Observation
  obs_id, modality (audio|image), file_path, site_id, device_id,
  timestamp, lat, lon, habitat, weather{temp, rain, wind},
  label (nullable), label_level (species|genus|family|none),
  quality_score, is_duplicate, missing_fields[]
Event  (site_id × time window, e.g. 10 min)
  event_id, obs_ids[], modalities_present[]
```

## Components
| Component | Details |
|---|---|
| Audio loader | Resample 32 kHz mono, 5 s windows / 2.5 s hop, log-mel, SNR, spectral flatness |
| Image loader | EXIF time & camera id, burst grouping (< 3 s apart), blur/brightness/IR flags |
| Tabular loader | CSV/JSON/XLSX → schema; type coercion; unit normalisation |
| Taxonomy normaliser | Common name / scientific name / typos → one canonical ID + genus/family/order |
| Deduplication | File hash (exact), perceptual hash for images, audio fingerprint for near-duplicates; key-based for rows |
| Missing values | Kept explicit in `missing_fields`. Numeric metadata: median-by-site imputation **plus** a missing flag |
| Event builder | Joins audio + image + metadata by site and time window (modalities are rarely paired per animal) |

## Acceptance
- Data quality report: counts per modality, % missing per field, duplicates removed, label-conflict list, class histogram.
- Every downstream feature reads only from this table.

## MVP / stretch
- MVP: all loaders, taxonomy map, event builder, quality report.
- Stretch: automatic synonym resolution via GBIF backbone lookup.
