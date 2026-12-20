# D4 — WCS Camera Traps (LILA BC)

| Owner | Steps | Size (est.) | Licence | Key needed |
|---|---|---|---|---|
| C (A for splits) | E1 (metadata), E4 (frames) | ≈ 1 GB frames + metadata (verify JSON size) | CDLA-Permissive 1.0; credit WCS and LILA BC | None (public bucket) |

## Why we use it
Real motion-triggered camera-trap frames from Asian sites: night/IR, blur, occlusion and **591,874 empty frames** — exactly the "low-quality, blurred and partially obstructed observations" the judges score. It supplies 6 known Western Ghats mammals, the image validation- and test-unknowns, and the empty/night noise frames.

## Species counts checked live (19 Dec 2026)
| Species | Scientific | Images | Our role |
|---|---|---|---|
| Indian muntjac | *Muntiacus muntjak* | 4,895 | known (cap 150) |
| Wild boar | *Sus scrofa* | 1,398 | known |
| Sambar | *Rusa unicolor* | 617 | known |
| Leopard | *Panthera pardus* | 470 | test-unknown (near) |
| Asian elephant | *Elephas maximus* | 325 | known |
| Tiger | *Panthera tigris* | 321 | known |
| Leopard cat | *Prionailurus bengalensis* | 246 | test-unknown (near) |
| Asian palm civet | *Paradoxurus hermaphroditus* | 185 | known |
| Dhole | *Cuon alpinus* | 185 | test-unknown (far) |
| Small Indian civet | *Viverricula indica* | 88 | test-unknown (near; take all) |
| Gaur | *Bos gaurus* | 3 | too few → gaur comes from iNat (D5) |
| Empty | — | 591,874 | noise (300 day + 300 night) |
Validation-unknowns (*Macaca nemestrina*, *Hystrix brachyura*, *Capricornis sumatraensis*): counts confirmed in E1 (verify).

## Method
1. **E1 metadata:** download `wcs_camera_traps.json.zip` (COCO Camera Traps) and `wcs_specieslist.csv`; also the LILA dataset index (base URLs for the GCP/AWS/Azure mirrors) and `lila-taxonomy-mapping_release.csv`. URLs in `backend/config/sources.yaml` (verify).
2. **Join** `images` ↔ `annotations` (`image_id`) ↔ `categories` (`category_id`). Map category names to scientific names **only after** the trap check in `04` (LILA's "tahr" → *Nilgiritragus* is wrong for these frames).
3. **Select** per `04` § 3: drop images with any `human` annotation; ≤ 2 frames per sequence (`seq_id`, verify field name); round-robin over `location`; location-grouped 60/20/20; test-unknowns test-only.
4. **Empty frames:** category `empty`; 300 spread over many locations by day, 300 with hour 19:00–05:00 from `datetime`. After download, confirm night frames are greyscale (mean absolute channel difference < 3) and replace failures.
5. **E4 download:** `<image_base_url>/<file_name>` with 16 workers, resumable; verify with Pillow.

```python
url = f"{cfg.wcs.image_base_url}{img['file_name']}"
download_file(url, f"data/bronze/wcs/images/{img['file_name']}")
```

## Manifest fields
`item_id` = COCO image `id` · `species_raw` = category name · `location_id` = `location` · `group_id` = `location` · `recorded_at` = `datetime` · `width`/`height` · `extra.seq_id`, `extra.frame_num`, `extra.bbox` (if present) · `licence` = `CDLA-Permissive-1.0` · `attribution` = "Wildlife Conservation Society; LILA BC".

## Checks
Images decode · no human frames · no location in both train and test · night empties greyscale · per-species counts vs plan.

## Fallbacks
Mirror switch (AWS/Azure) on 404s · fewer frames than planned → take all and note it in `splits.md`.
