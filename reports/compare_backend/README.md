# Our ML (`ooty_ml`) vs the backend models (`backend/ooty_photo`, `ooty_audio`, `ooty_ghost`) — 2026-12-23

Both models kept fully separate: the backend models rebuilt from their own scripts and configs into a separate folder
(repo `data/`, `models/` links, git-excluded); ours untouched in `ooty-cache`. Same test files given to each; answers compared.
Files either model trained/tuned on were removed from the other's test pool (924 identical photos found; 0 sounds).
Our test split was not used.

**Pools:** "backend ground" = the backend models' held-out test/final files; "our ground" = our val files. Only species both models know count
as "known"; animals on neither list as "unknown". Numbers: `head_to_head.csv`.

| Test | Ours | Backend | Better |
|---|---|---|---|
| Photos, backend ground: known named right | 0.525 | 0.575 | backend |
| Photos, backend ground: right when named | 0.818 | 0.973 | backend |
| Photos, backend ground: unknown given a name (bad) | 0.214 | 0.018 | backend |
| Photos, backend ground: empty frames rejected | 0.279 | 0.833 | backend |
| Photos, our ground: known named right | 0.826 | 0.812 | ours (tie) |
| Photos, our ground: unknown given a name (bad) | 0.062 | 0.066 | tie |
| Photos, our ground: unknown flagged "unfamiliar" | 0.835 | 0.393 (rest "ambiguous") | ours |
| Photos, our ground: empty frames rejected | 0.687 | 0.904 | backend |
| Sounds, backend ground: known named right / wrongly named | 0.392 / 0.134 | 0.433 / 0.021 | backend |
| Sounds, our ground: known named right / wrongly named | 0.540 / 0.120 | 0.500 / 0.020 | backend (far fewer wrong names) |
| Sounds, our ground: unknown given a name (bad) | 0.154 | 0.012 | backend |
| Sounds, our ground: noise rejected | 0.970 | 0.954 | tie |
| Noise added 10/5/0 dB: named right | 0.40/0.36/0.35 | 0.40/0.33/0.29 | ours slightly |
| Noise added 10/5/0 dB: wrongly named | 0.13/0.11/0.07 | 0.01/0.01/0.02 | backend |
| SmartWilds photos (US): wrongly named | 0.001 | 0.005 | tie |
| SmartWilds sounds (US): wrongly named | 0.12 | 0.00 | backend |
| SmartWilds hand-labelled frames: empties rejected / animals kept | 0.47 / 1.00 | 1.00 / 1.00 | backend |
| Bird soundscapes: wrongly named | 0 | 0 | tie |
| Ghost Population (60 sites, site-held-out CV): accuracy / AUC | 0.899 / 0.961 | 0.920 / 0.977 | backend |
| Unit tests | 55/55 pass | 171 backend tests pass (needs scikit-learn, pinned on Poorna's main) | both fine |

Caveats: the backend data was re-downloaded today with the backend recipe (GBIF results can differ slightly from the original run).
Our model was not given `--meta` (place/season checks off) in these runs. Speed per file was similar (0.04–0.27 s).
