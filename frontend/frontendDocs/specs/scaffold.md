# Spec card: scaffold

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P0 | 0 | 45 min | — | `frontend/web/` |

**Goal** — a running app skeleton that every other agent builds on, with every rule from `agent-rules.md` enforceable by tooling.

**Build**
1. `pnpm create vite web --template react-ts`; TypeScript `strict: true`, `noUncheckedIndexedAccess: true`.
2. **Pin exact versions** in `package.json` (no `^`): react 19, react-router 7, @tanstack/react-query, @tanstack/react-table, @tanstack/react-virtual, tailwindcss 4 + @tailwindcss/vite, shadcn/ui (init with the Radix base), lucide-react, echarts, wavesurfer.js 7, maplibre-gl, pmtiles, react-i18next + i18next, zod, zustand, msw, vitest, @playwright/test, @fontsource/inter, @fontsource/jetbrains-mono, @fontsource/noto-sans-tamil, openapi-typescript.
3. Tailwind v4 with `src/styles/tokens.css` exactly as `03` § 1.5; fonts imported once in `main.tsx`.
4. Providers: QueryClient (staleTime 60 s), i18n (en default, ta), theme (`data-theme` on `<html>`), router with lazy routes for every feature folder (placeholder pages).
5. MSW: `src/mocks/browser.ts`, enabled when `VITE_MOCKS=1`; `<MockRibbon>` visible whenever MSW runs.
6. Vite dev proxy: `/api` and `/media` → `http://localhost:8000` when `VITE_MOCKS=0`; when mocks are on, a dev-only middleware serves `../../data/mock_media` (relative to `frontend/web/`) at `/media`.
7. Scripts: `dev` (mocks on), `dev:api` (mocks off), `build`, `build:snapshot` (`--mode snapshot`), `verify` (`tsc --noEmit && eslint . && vitest run`), `shot` (Playwright script: `pnpm shot /feed` → `shots/feed-1920.png`, `shots/feed-1366.png`), `e2e`, `gen:types` (`openapi-typescript http://localhost:8000/openapi.json -o src/lib/api-types.ts`).
8. ESLint rules: no raw hex colours in `src/features/**` (regex rule), no `fetch(` outside `src/lib/api.ts`, no imports from `src/components/ui` internals.
9. Copy `frontend/frontendDocs/agent-rules.md` (repo root) to `frontend/web/CLAUDE.md` and `frontend/web/AGENTS.md`; create empty `frontend/web/REQUESTS.md`.
10. `src/lib/buckets.ts`: bucket → `{ light, dark, icon, labelKey }` using the validated values in `03`.

**Acceptance criteria**
1. `pnpm dev` shows the shell placeholder with the MOCK DATA ribbon; `pnpm verify` is green on a clean clone.
2. `pnpm shot /` produces both screenshots.
3. A raw hex colour inside `src/features/x/` fails lint.
4. No request leaves `localhost` (check the Network tab with fonts loaded).

**Out of scope** — real screens, real API.
