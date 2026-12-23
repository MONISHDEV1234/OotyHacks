# Requests from the frontend

One line each: who is asked, what, why. The UI works today with the stub described.

## Backend / data contract (owner: API)
| What | Why | Stub in the UI |
|---|---|---|
| Publish OpenAPI for `backend/api/schemas.py` | generate `api-types.ts` | types written by hand in `src/lib/types.ts` |
| Add `similarity_threshold` to `fusion.closest_known` (or confirm it is `1 − tau_novel`) | "0.41 (threshold 0.62)" line | `1 − tau_novel` from `/api/metrics` |
| Add `near` / `far` to `metrics.item_scores` | ROC near vs far curves | one ROC (unknown vs known) plus both AUROC numbers |
| Set `obs_id` on soundscape detections | click a mark → evidence board | mock links a representative observation |
| Accept `site` and `from` / `to` on `/api/trends` | ecology filters for every chart | filters apply to weather plots and anomalies only |
| Serve all media under `/media/*` | the dev proxy forwards only `/api` and `/media` | generated in the browser |
| `/api/analyze/{job}/events` as server-sent events (`data: <AnalyzeEvent>`) | stage timeline | mocked |
| Sample files for the live analysis page | the three sample buttons | shown in mock mode only |
| Define the priority formula and the High / Medium / Low limits | shown in inbox and confidence | mock weights; High ≥ 0.8, Medium ≥ 0.5 |

## Frontend lead (decisions)
| What | Why |
|---|---|
| Approve not using shadcn/ui, TanStack Table, MapLibre + PMTiles | components and table are hand-written; the site map is a schematic relief (no offline tile extract exists) |
| Approve the pinned versions in `package.json` | first scaffold |
| Mock fixtures live in `src/mocks` (TypeScript) rather than `backend/api/fixtures` | frontend work must not touch `backend/api/` |
| `.env.mock` / `.env.live` replaced by a `define` in `vite.config.ts` | `.gitignore` excludes `.env.*`, so a clone would have started without mocks |
| Have a Tamil reader check `src/i18n/ta.json` and the mock explanation text | not yet reviewed |
| Approve the "Night stage" redesign (3D forest backdrop, translucent panels, firefly-lime accent, hub/leaderboard patterns, new palette, Schibsted Grotesk + IBM Plex Mono instead of Inter + JetBrains Mono, top navigation) | asked for by the frontend user; `frontend/frontendDocs/03-design-system.md` updated to match |
| New dependency: `three@0.187.0` (+ `@types/three`) for the 3D animal stage and forest backdrop; lazy-loaded, ~136 KB gz, not in the initial bundle | asked for by the frontend user |
| Agent rule 1 bent on purpose: unfamiliar / ambiguous observations show a grey **group** silhouette in 3D (closest group, captioned "not an identification"); headline stays the bucket label | chosen by the frontend user; team to confirm |
