# Complete model: results (branch ml3)

The backend's photo and sound models, with these additions. Every choice was made on validation data; the held-out
test was run afterwards (the photo test was looked at after each kept step: this is the third look).

- `final3_photo.json`: **photo model in use**: look-alikes + 3 857 more camera-trap training photos + 1 594 more
  photo-app (Nilgiri) training photos, naming rule 0.9575 (validation: `it4_0.9575.json`).
- `final2_photo.json`, `bulk_fit_0.955.json`: the earlier step (without the Nilgiri round, rule 0.955).
- `final3_place.json`: place check (no wild record within 500 km -> name withdrawn); the sound model is the backend's.
- `final3_taxon.json`: likely family for unfamiliar photos (BioCLIP 2 text + head, cut 0.6).
