# Agent rules — Shola Discovery Studio (web)

> Copy this file to `frontend/web/CLAUDE.md` **and** `frontend/web/AGENTS.md` at scaffold time. Every AI session reads it first. The repo-wide `RULES.md` applies on top of it (it wins on conflicts).

## Project
Biodiversity discovery dashboard for Ooty Hacks 2026 (Mission 02). Shows wildlife audio and camera-trap observations sorted into 4 buckets: **Known species · Unfamiliar biological · Ambiguous · Noise**. Specs live in `../frontendDocs/`.

## Stack (versions are pinned in package.json — never upgrade or add a major dependency without the owner)
Vite · React 19 · TypeScript strict · pnpm · Tailwind CSS v4 · shadcn/ui (Radix) · lucide-react · React Router v7 · TanStack Query / Table / Virtual · Apache ECharts · wavesurfer.js v7 · MapLibre GL + PMTiles · react-i18next · zod · Zustand · MSW · Vitest · Playwright.

## Hard rules
1. **Bucket first, never a forced species.** For `unfamiliar` and `ambiguous`, the headline is the bucket label. Species names appear only as "Closest known: X · similarity 0.41 (threshold 0.62) — not a match" or as "Candidates: A or B".
2. **Confidence always comes with context**: calibrated % + band (High/Medium/Low), plus the prediction set when the API provides one. Never a bare percentage.
3. **Missing data is a designed state.** Use `<MissingModality>`; never hide the panel or show an error for a missing modality.
4. **Use tokens and shared components only.** No raw hex, no inline colours, no new fonts. Bucket colours come from `buckets.ts` / CSS variables. Text never uses a bucket colour.
5. **Every visible string goes through i18n** (`t('key')`), keys in `src/i18n/en.json` (Tamil in `ta.json`).
6. **No network except `/api/*` and `/media/*`.** No CDN links, no Google Fonts, no remote map tiles.
7. **Stay in your folder** (`src/features/<name>/`). Need a shared change? Add a line to `frontend/web/REQUESTS.md` and stub locally.
8. **Never edit** `src/lib/api-types.ts` (generated), `src/components/ui/*` or `src/styles/*` unless you are the owner's session.
9. Every screen handles: loading (skeleton), empty (with a hint), error (panel-level boundary + retry), missing modality.
10. Accessibility: keyboard reachable, visible focus, `aria-label` on icon-only buttons, colour never the only signal (icon + label).
11. Charts: follow `../frontendDocs/03-design-system.md` § Charts (one y-axis, max 3 hues in scatter, hover tooltips, table view). Never generate new hues.
12. Mock mode shows the "MOCK DATA" ribbon — never remove it.

## Commands
- `pnpm dev` — app with MSW mocks · `pnpm dev:api` — app against the local FastAPI
- `pnpm verify` — typecheck + lint + unit tests (must pass before you report done)
- `pnpm shot <route>` — Playwright screenshots of a route at 1920×1080 and 1366×768 into `frontend/web/shots/`
- `pnpm e2e` — demo path end to end
- `pnpm gen:types` — regenerate `src/lib/api-types.ts` from the API's OpenAPI (FE-2 only)

## Done means
`pnpm verify` green · screenshots attached · every acceptance criterion in your spec card met · no new warnings in the browser console · report lists anything stubbed.

## Commits
Conventional style, e.g. `feat(feed): virtualised list`. No AI attribution trailers or footers.
