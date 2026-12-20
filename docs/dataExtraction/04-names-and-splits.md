# 04 — Name matching and species splits (step E1b)

This is the one decision point in extraction: it fixes which species are "known", which are hidden as "unknown", and therefore which files E2/E4/E5 download. It must be deterministic (seed `OOTY_SEED=2026`), reviewed by the team for 10 minutes, then frozen.

## 1. Name matching
**Inputs** — scientific + common names from: BirdCLEF `train_metadata.csv` (+ `eBird_Taxonomy_v2021.csv` for family/order), WCS categories (+ LILA taxonomy mapping), the iNat target list (`splits.yaml`), the image unknown lists, and later the GBIF registry species.

**Call** — `GET https://api.gbif.org/v1/species/match?name=<scientific>&kingdom=Animalia&strict=false&verbose=true` (cache every response in `data/bronze/names/match/<slug>.json`; ≤ 3 requests/s).

**Stored per name** — `source, source_name, source_common, matched_name, canonical_name, usage_key, accepted_key, rank, status, match_type, confidence, class, order, family, genus`.

**Flag for human review when any is true**
- `match_type` ≠ `EXACT` (FUZZY, HIGHERRANK, NONE)
- `confidence` < 90
- `status` is `SYNONYM` or `DOUBTFUL` (join on `accepted_key`, keep the source name for display)
- `rank` ≠ `SPECIES`
- matched `class` differs from the expected class (birds must be Aves; WCS/iNat targets Mammalia)
- the name is on the **known-traps list** below

**Known traps (found live on 19 Dec 2026)**
| Source name | What happens | Rule |
|---|---|---|
| LILA "tahr" | LILA maps New Zealand's Himalayan tahr to *Nilgiritragus hylocrius* | Never use LILA "tahr" frames as Nilgiri tahr |
| *Bos gaurus* (gaur) | GBIF backbone resolves to *Bos frontalis* (merges gayal) | Keep "gaur / *Bos gaurus*" for display; filter iNat records by `verbatimScientificName` |
| *Nilgiritragus hylocrius* | GBIF uses *Hemitragus hylocrius* | Join on the accepted key; display *Nilgiritragus* |
| *Sholicola major* | GBIF uses *Myiomela major* | Same |
| *Montecincla* spp. | GBIF uses *Trochalopteron* | Same |

**Review sheet** — `data/review/name_flags.csv`: every flagged row plus columns `decision` (`accept` / `override` / `drop`), `override_key`, `reviewer`, `note`. `splits` refuses to run while a flagged row has an empty `decision` (use `--accept-all-flags` only for smoke tests).

**Display rule** — the app shows the eBird/IUCN common name and the source's scientific name; joins and IUCN lookups use the GBIF `accepted_key`.

## 2. Audio splits (BirdCLEF 2024: 182 species)
Species table: `species_key` (BirdCLEF `primary_label`), scientific, common, genus (first word of the scientific name), family (eBird taxonomy), `n_good` = clips with `rating ≥ 3`, `n_recordists` = distinct `author`.

Algorithm (all ties broken by `species_key` ascending, randomness from `numpy.random.default_rng(seed)`):
1. **Eligibility.** Known candidates: `n_good ≥ 25` and `n_recordists ≥ 3`. Unknown candidates: `n_good ≥ 10` and `n_recordists ≥ 2`.
2. **Reserve endemics.** From `splits.yaml: endemics` (Western Ghats / Nilgiri endemics), take the 2 eligible unknown candidates with the most `n_good` → reserved for test-unknown.
3. **Known (40).** Top 40 known candidates by `n_good`, excluding reserved species.
4. **Test-unknown (12).** 6 **near** (genus or family present among known) and 6 **far** (family absent from known), drawn at random from the remaining unknown candidates, preferring distinct families; reserved endemics count towards near or far by their family.
5. **Validation-unknown (4).** 2 near + 2 far from the remaining candidates, **genus-disjoint** from all test-unknowns. Used only to choose the open-set score and thresholds; never reported as a result.
6. **Auxiliary outliers (≤ 60).** From all remaining species, remove every genus present in validation- or test-unknowns; take up to 60 by `n_good`.
7. **Clip selection per species.** Caps: known 25, unknowns 25, auxiliary 10. Order clips by `rating` desc, then round-robin across `author` so recordists are spread, prefer duration ≤ 60 s.
8. **Known clip split 60/20/20 grouped by `author`.** Assign whole recordists greedily (largest first) to train/val/test to hit the proportions per species; a recordist never appears in two splits of the same species.
9. **Soundscapes.** 150 from `unlabeled_soundscapes/` at random: 120 `soundscape_train` (self-training + clustering), 30 `soundscape_demo` (held back).
10. **Probes.** ESC-50 classes 0–9, 13 (crickets) and 14 (chirping_birds) are out-of-taxon probes; they are never noise.

At the §5 caps this is ≈ 2,000 clips (40×25 + 16×25 + 60×10). If the team raises caps, the v4 budget is ≤ 3.7k.

## 3. Image splits
| Role | Species | Source | Cap |
|---|---|---|---|
| Known | sambar, wild boar, Indian muntjac, Asian elephant, tiger, Asian palm civet | WCS | 150 each |
| Known | Nilgiri tahr, Nilgiri langur, Indian giant squirrel, gaur | iNat via GBIF | 100 each |
| Validation-unknown | *Macaca nemestrina*, *Hystrix brachyura*, *Capricornis sumatraensis* | WCS | 100 each (verify counts in E1) |
| Test-unknown | leopard (near, *Panthera*), leopard cat (near, Felidae), small Indian civet (near, Viverridae), dhole (far, Canidae) | WCS | ≤ 100 (small Indian civet has 88) |
| Noise | empty frames: 300 day + 300 night/IR (false triggers) | WCS | 600 |

WCS frame selection:
1. Exclude any image that has a `human` annotation (privacy; not needed).
2. Per species, group frames by `seq_id` (verify the field name) and keep at most 2 frames per sequence.
3. Spread across camera `location`s by round-robin.
4. Assign **locations** to train/val/test (60/20/20 of locations, per species where possible); test-unknown frames are test-only.
5. Night/IR empties: pick by `datetime` hour 19:00–05:00, then confirm greyscale after download (mean channel difference < 3); replace failures.

## 4. Freezing
`python -m ooty_data splits --freeze` writes:
- `data/manifests/plan_audio.parquet`, `plan_images.parquet`, `plan_soundscapes.parquet` (what E2/E4/E5 download)
- `data/review/splits.md` (tables of species per role, counts, families — the team sign-off sheet)
- `split_hash` = SHA-256 of the sorted `(species_key, role, item_id, split)` rows, stored in the run record

After freezing, changing splits means a new hash and re-running E2/E4/E5 for the changed rows.
