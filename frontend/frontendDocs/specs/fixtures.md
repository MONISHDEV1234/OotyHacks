# Spec card: fixtures generator

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| BE (FE-2 reviews) | P0 | 0 | 60 min | — | `backend/api/fixtures/` → writes `frontend/web/src/mocks/fixtures/` and `data/mock_media/` |

**Goal** — realistic, internally consistent mock data and media so every screen can be built before the models exist.

**Build** — `python backend/api/fixtures/generate.py --seed 2026` (numpy, Pillow, soundfile). Deterministic.

**Contents**
| File | Content |
|---|---|
| `sites.json` | 8 synthetic sites inside the Nilgiris box (lat 11.1–11.75, lon 76.2–77.15), elevations 900–2,600 m, e.g. "Mukurthi grassland", "Avalanche shola", "Doddabetta slope", "Kotagiri edge", "Masinagudi scrub" — **marked synthetic** |
| `observations.json` | 600 observations: 420 audio-only, 150 image-only, 30 both; buckets ≈ known 55% · unfamiliar 12% · ambiguous 13% · noise 20%; every bucket assigned by running the rules in `05` on the generated evidence (so data is consistent) |
| `clusters.json` | 12 clusters (3 artefact-like with high `artefact_p`), recurrence over 1–6 nights, 24-value hour histograms |
| `map.json` | 20,000 points (600 linked to observations), known anchors for 15 species |
| `inbox.json` | 25 items ranked by `PriorityBreakdown` (Blueprint weights) |
| `soundscapes.json` | 3 soundscapes × 240 s with overlapping detections |
| `overview.json`, `trends.json`, `data_health.json`, `metrics.json` | Consistent with the above; metrics include `item_scores` for 400 test items |
| `fusion-cases.json` | 20 hand-checked cases covering every row of `05` § 6 |
| `analyze-events.json` | A scripted SSE sequence for the live analysis mock |

**Species** — birds: Malabar Whistling-Thrush (*Myophonus horsfieldii*), Nilgiri Flycatcher (*Eumyias albicaudatus*), Nilgiri Laughingthrush (*Montecincla cachinnans*), Nilgiri Pipit (*Anthus nilghiriensis*), Indian Blackbird (*Turdus simillimus*), Red-whiskered Bulbul (*Pycnonotus jocosus*), Greater Racket-tailed Drongo (*Dicrurus paradiseus*), White-cheeked Barbet (*Psilopogon viridis*), Black-and-orange Flycatcher (*Ochromela nigrorufa*), Nilgiri Wood-Pigeon (*Columba elphinstonii*); mammals: sambar, wild boar, Indian muntjac, Asian elephant, tiger, Asian palm civet, Nilgiri tahr, Nilgiri langur, Indian giant squirrel, gaur. **Scope update (Dataset Plan v5):** target taxa are now mammals, reptiles, amphibians and insects; birds are non-target auxiliaries. Generate frogs and insects for audio, mammals and reptiles for images, and use birds only as "non-target" examples. Replace keys with the training registry's keys once it exists. The same generator feeds the ML stub export (`../../../backend/backendDocs/03-ml-boundary.md` § 4).

**Media** — per audio observation: a 5 s synthetic call (frequency-modulated chirps + pink noise, rain-like noise for noise items) as `.ogg`, its spectrogram WebP rendered with the exact rules in `04` § 4 (magma, 100 px/s, 256 px, HTK mel), an isolated version (noise removed), an attribution PNG. Per image observation: a 1280×960 placeholder (gradient + silhouette box + "MOCK" watermark), thumbnail, boxes.

**Acceptance criteria**
1. Re-running with the same seed gives byte-identical JSON.
2. Every observation passes the zod schemas; every bucket matches `fusion.ts` on its own evidence.
3. All media files exist and stay within the size limits in `04`.
4. Every mock image carries a visible "MOCK" watermark.
