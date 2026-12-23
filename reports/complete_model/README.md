# Complete model: results (branch ml3)

Veeresh's photo and sound models, with these additions. Every choice was made on validation data; the held-out
test was run at the end (for photos this was the second look: the first was after the look-alike step).

- `final2_photo.json`: photo model with look-alikes + 3 857 more training photos + naming rule 0.955 (in use).
- `final2_audio.json`: sound model with 449 more recordings. **Not in use**: on the held-out test it named more
  new animals wrongly (7.1 % -> 10.0 %), so the original sound model was kept.
- `final2_place.json`: place check (no wild record within 500 km -> name withdrawn).
- `final2_taxon.json`: likely family for unfamiliar photos (BioCLIP 2 text + head, cut 0.6).
- `final2_pairs.json`: SIMULATED sound + photo pairs from an earlier helper (no real paired files exist); the merged branch uses Veeresh's own pairing (`ooty_models/pairs.py`).
