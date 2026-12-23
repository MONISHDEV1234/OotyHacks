# Spec card: Organiser data intake (12:00)

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE + A (everyone helps) | P0 | 12:00–14:00 | 2 h, hard | `backend/ooty_data/gold/organiser.py`, `backend/config/organiser_map.yaml` |

**Goal**: Organiser data from USB to silver in under 2 hours, with zero-shot and adaptation splits, without touching their raw files.

**Read first**: `../02-data-pipeline.md` § 3; `../../../docs/dataExtraction/sources/O1-organiser-data.md`; `../../../docs/DATA_FETCH.md` § 1

**Inputs**: The organisers' folder.

**Outputs**: Bronze copy + manifest, inventory and profile reports, mapped manifest rows, silver tables, `organiser_test`/`organiser_adapt` split labels, intake stages in Data Health.

**Steps**
1. Before 12:00: run the whole path on a synthetic organiser folder (rehearsal).
2. copy → inventory → profile (≤ 30 min).
3. Fill `organiser_map.yaml` from the profile (≤ 40 min).
4. map → silver (≤ 30 min).
5. Zero-shot split first; then site-grouped adaptation split; hand to ML for re-export.

**Acceptance criteria**
1. Raw files unchanged (hashes before and after).
2. No group in both adapt and test; sealed unknowns never in adapt.
3. Dashboard shows intake stages live.

**Out of scope**: Retraining (ML), deciding which species are unknown (team).
