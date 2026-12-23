# D8 — Adaption corpora (sponsor)

| Owner | Step | Size | Licence | Key needed |
|---|---|---|---|---|
| D | E11 (runs in the background all day) | MB | Ours; every row labelled synthetic | `ADAPTION_API_KEY` |

## Why we use it
Adaption works on text and tables, so we use it where the system speaks and where the data is messy — not for audio or images:
1. **Explanation corpus** — 1,000 instruction pairs: input = one observation's structured evidence (bucket, scores, weights, conflict, ecology flags, taxonomy) → output = a short, grounded explanation. Used to generate and check the explanations the dashboard shows.
2. **Preference pairs** — 500 pairs of (grounded explanation, flawed explanation that invents a species or a number). Used to test our grounding check and, if time allows, a small preference-tuning run.
3. **Adaptive Data** on a sample of the raw GBIF table → a data-quality report **before → after** cleaning (shown on the Data health page).
4. **Tamil** — UI strings and cached explanations translated to Tamil.

## Method (SDK calls are named as in the Adaption docs, docs.adaptionlabs.ai — confirm signatures on first use)
1. `estimate=True` on each job first; record the credit cost in the run record. The free plan caps Invent at 5k rows per request.
2. Seeds: 30 hand-written examples built from the frontend fixtures' `Observation` shape (`../../../frontend/frontendDocs/04-data-contract.md`), covering all four buckets, missing modalities and conflicts.
3. Invent → 1,000 explanation pairs, then 500 preference pairs, in batches of 200 with outputs cached after each batch.
4. Adaptive Data on a 50,000-row stratified sample of the raw D3 table (as soon as E6b lands).
5. Translate `en.json` and the cached explanations → `ta.json` and `explanations_ta.jsonl`; a Tamil reader spot-checks the 30 most visible strings.

## Outputs (`data/bronze/adaption/`)
`seeds.jsonl` · `explanations.jsonl` · `preference_pairs.jsonl` · `adaptive_report.json` (before/after scores, the issues found) · `ta.json` · `explanations_ta.jsonl` · `requests.jsonl` (request IDs, cost, timestamps — no keys).

## Rules
- Every generated row carries `synthetic: true`, the request ID and the seed it came from.
- **Grounding check** (automatic): every species name, number and place in an output must appear in its input JSON; rows that fail are dropped and counted.
- Explanations shown in the app say "Written with Adaption, checked against the data".
- If credits run low: smaller batches, keep what is cached, fall back to template explanations.

## Checks
1,000 + 500 rows (or the shortfall recorded) · grounding failures < 5% after filtering · Adaptive Data report present · Tamil strings render.
