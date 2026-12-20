# D5 — iNaturalist photos of Nilgiri endemics (via GBIF)

| Owner | Step | Size (est.) | Licence | Key needed |
|---|---|---|---|---|
| C | E5 | 0.2 GB (4 × 100) | Per photo: CC0, CC-BY or CC-BY-NC; store rights holder; **never re-host NC photos** | None |

## Why we use it
WCS has no (or almost no) Nilgiri tahr, Nilgiri langur, Indian giant squirrel or gaur. Research-grade iNaturalist photos fill these four known image classes. They are cleaner than camera-trap frames, so they are **known-class training only**; robustness is always measured on WCS.

## Query (one per species)
```
GET https://api.gbif.org/v1/occurrence/search
    ?taxonKey=<accepted key from E1b>
    &datasetKey=50c9509d-22c7-4a22-a47d-8c48425ef4a7      # iNaturalist research-grade (verify)
    &mediaType=StillImage&country=IN
    &license=CC0_1_0&license=CC_BY_4_0&license=CC_BY_NC_4_0
    &limit=300&offset=0
```
| Species | Scientific (display) | Trap handling |
|---|---|---|
| Nilgiri tahr | *Nilgiritragus hylocrius* | GBIF key is *Hemitragus hylocrius*: use it; never widen beyond India (endemic) |
| Nilgiri langur | *Semnopithecus johnii* | — |
| Indian giant squirrel | *Ratufa indica* | — |
| Gaur | *Bos gaurus* | GBIF resolves to *Bos frontalis*: keep only records whose `verbatimScientificName` starts with "Bos gaurus" |

## Selection
- One photo per occurrence (the first `media` item of type `StillImage`).
- Use the photo's **own** licence (`media[].license`); drop photos with no licence or "all rights reserved", even if the record licence is open.
- At most 10 photos per `recordedBy` so one photographer doesn't dominate; newest first.
- Image size "large" (≈ 1024 px) instead of "original": replace `/original.` with `/large.` in the iNat photo URL (verify the URL pattern on the first run).
- Fewer than 100 in India → widen to all countries (not for tahr) and record the shortfall.

## Manifest fields
`item_id` = `<gbifID>_1` · `species_raw` = `verbatimScientificName` · `scientific_name` (display) · `gbif_key` · `licence` from the photo · `attribution` = rights holder / creator + occurrence URL · `lat`, `lon`, `recorded_at` · `group_id` = `recordedBy` (splits grouped by photographer) · `role` = `known`.

## Checks
100 per species (or shortfall recorded) · every photo has a licence and attribution · no gaur rows that are actually gayal.
