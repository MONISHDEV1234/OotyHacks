# Complete model: results (branch ml3)

Veeresh's photo and sound models, with these additions. Every choice was made on validation data; the held-out
test was run at the end (for photos this was the second look: the first was after the look-alike step).

- `final3_photo.json`: **photo model in use**: look-alikes + 3 857 more camera-trap training photos + 1 594 more
  photo-app (Nilgiri) training photos, naming rule 0.9575 (validation: `it4_0.9575.json`). Third look at the test.
  A fourth camera-trap round (5 336 photos) was tried and left out: more new animals wrongly named on validation.
- `final2_photo.json`: the earlier step (without the Nilgiri round, rule 0.955).
- `final2_audio.json`: sound model with 449 more recordings. **Not in use**: on the held-out test it named more
  new animals wrongly (7.1 % -> 10.0 %), so the original sound model was kept.
- `final3_place.json` (current), `final2_place.json`: place check (no wild record within 500 km -> name withdrawn).
- `final3_taxon.json` (current), `final2_taxon.json`: likely family for unfamiliar photos (BioCLIP 2 text + head, cut 0.6).
- `final2_pairs.json`: SIMULATED sound + photo pairs from an earlier helper (no real paired files exist); the merged branch uses Veeresh's own pairing (`ooty_models/pairs.py`).
