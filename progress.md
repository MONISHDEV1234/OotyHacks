# Progress logbook

Append-only: add new entries at the bottom; never edit or delete earlier ones (RULES.md §0).

Format:

    ## YYYY-MM-DD — short title
    role: frontend | backend | integration
    - done:
    - checked:
    - not done / stubbed:
    - rules:

## 2026-12-20 — Frontend first build (web/)
role: frontend
- done: React + TypeScript dashboard in `web/` with mock data: overview, feed, evidence board with what-if, discover, inbox, soundscapes, live analysis, ecology, data health, trust, story mode, English and Tamil strings; `web/REQUESTS.md`.
- checked: typecheck, lint, 16 unit tests and production build pass; scripted browser run of 10 flows passes (the only console error is the intended 404); screenshots at 1920×1080 and 1366×768 reviewed. Initial JS about 270 KB gzipped in mock mode (by adding chunk sizes; Lighthouse not run).
- not done / stubbed: all data is mock (ribbon shown); relabel and compare actions; component gallery; end-to-end test suite and generated API types; offline snapshot build; Lighthouse; Tamil not reviewed by a reader. `verify` needs `pnpm` on PATH (`corepack enable`); run here through corepack one script at a time. Nothing committed or pushed.
- rules: re-read after a context reset; no changes to backend folders; no attribution or personal details found in the new files.

## 2026-12-20 — Demo run and mock data fix
role: frontend
- done: ran the dashboard locally; fixed two mock clusters that had no members; added a test for it.
- checked: typecheck, lint and 17 unit tests pass; scripted flows re-run.
- not done / stubbed: unchanged from the entry above. Nothing committed or pushed.
- rules: no attribution or personal details added.

## 2026-12-20 — Visual redesign ("Nocturne")
role: frontend
- done: new dark palette and bundled fonts; top navigation instead of sidebar; 3D ridgeline terrain hero drawn on canvas (no new animation library); specimen seal on decisions; scan-in page change; fixed out-of-order mock priority list and scroll carry-over between pages; design system doc updated. Font packages swapped (Inter and JetBrains Mono out).
- checked: typecheck, lint, 18 unit tests, build; 10 scripted flows pass (only the intended 404 logged); screenshots reviewed at 1366×768 and 1920×1080.
- not done / stubbed: no light theme; not tried on a projector; frame rate not measured on other hardware. Nothing committed or pushed.
- rules: no attribution or personal details in changed files; bucket colours validated.

## 2026-12-20 — Visual redesign v2 ("Paper", replaces "Nocturne")
role: frontend
- done: dark theme dropped for a light, minimal one (warm paper, near-black ink, bucket colours as the only colour); one typeface; single-row top bar; overview rebuilt around an interactive dot chart (one dot per observation, regroup by bucket / night / site, hover to inspect, click to open); terrain hero, sorting canvas and serif font removed; decision ring simplified; design system doc updated.
- checked: bucket colours validated on the new surface; typecheck, lint, 18 unit tests, build; 10 scripted flows pass (only the intended 404); screenshots reviewed at 1366×768 and 1440×900.
- not done / stubbed: Tamil text for the new overview strings falls back to English; nothing committed or pushed.
- rules: no attribution or personal details in changed files.

## 2026-12-20 — Palette change ("Slate")
role: frontend
- done: warm paper palette replaced by cool grey and white with a midnight-slate accent (primary buttons, logo, single-series bars), slate sequential ramp, faint slate-to-champagne wash at the top of pages; bucket colours retuned (emerald, terracotta, indigo, grey); design doc updated.
- checked: bucket colours validated on white and grey; typecheck, lint, 18 unit tests, build; screenshots reviewed.
- not done: nothing committed or pushed.

## 2026-12-20 — Dark "Console" theme
role: frontend
- done: grey/white palette replaced by a flat dark theme (no gradients) with one blue accent; top bar uses underlined tabs; metadata chips on the overview and cluster cards; Trust metrics shown as a ranked leaderboard table; design doc updated. Patterns are inspired by ML hub and competition sites; no logos or brand colours copied.
- checked: bucket colours validated on both dark surfaces; typecheck, lint, 18 unit tests, build; 10 scripted flows; screenshots reviewed.
- not done: Tamil text for new labels falls back to English; not tried on a projector; nothing committed or pushed.

## 2026-12-20 — "Night stage" template and live 3D animals
role: frontend
- done: dark "console" theme replaced by a 3D night-forest backdrop with translucent panels and a firefly-lime accent; 24 code-built low-poly animal bodies that move with the live audio level (vocal sacs, wings, jaws, trunk) and emit sound rings; stage on the overview hero (pick and hear a known call), every evidence board and Soundscapes (follows the call under the playhead); unfamiliar/ambiguous shown as grey group silhouettes, never named; reduced-motion pose bug found and fixed; design doc and REQUESTS updated.
- new dependency: three@0.187.0 and @types/three (lazy chunk, initial bundle unchanged).
- checked: typecheck, lint, 18 unit tests, build; 10 scripted flows pass; screenshots of every body plan and of the stage while audio plays.
- not done / stubbed: models are stylised, not lifelike; frame rate measured only in software GL (12 fps headless), not on the demo laptop; Tamil text for new labels falls back to English; nothing committed or pushed.
- rules: bucket rule bent by user choice (grey group silhouettes), recorded in REQUESTS.md; no attribution or personal details in changed files.

## 2026-12-20 — Fix: hard reload broke mock mode
role: frontend
- done: a hard reload (Ctrl+Shift+R) bypasses the mock service worker, so the app called the absent backend and looked like the server was down. The app now reloads once normally when that happens.
- checked: simulated hard reload in Chrome, page recovers with mock data; typecheck and lint pass. Nothing committed or pushed.

## 2026-12-20 — Frontend pushed to its own branch
role: frontend
- done: created branch `frontend` from the team repo's latest `research` and pushed the frontend in small commits (scaffold, styles and i18n, core lib, mocks, shared components, 3D stage, shell, screens, design doc, this log), as asked.
- left out on purpose: `AGENTS.md` files (kept local by request), local `.gitignore` tweak, `node_modules/`, `dist/`, `web/shots/`.
- rules re-read before committing, 0 issues found; no attribution or personal details in the files.
