# Spec card: app shell

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P0 | 1 | 45 min | all | `frontend/web/src/app/` |

**Goal** — the frame every screen lives in: navigation, global status and language.

**Layout** — top nav in four groups with dividers, from `src/app/pages.ts` (the landing page's Explore section uses the same list): Observations · Sites · Feed · Soundscapes | Discover · Inbox · Live analysis | Ecology · Ghost Population | Data health · Trust. The logo goes to the landing page `/`. Page code is preloaded when the browser is idle; a 2 px line shows only if a page takes longer than 120 ms to open; on navigation only the page content cross-fades (the header and the forest stay still). Top bar (56 px): app name "Shola", global search (species or observation ID → result list), bucket legend (4 badges), EN/தமிழ் toggle, API status pill (`/api/health`: live / snapshot / mock), organiser-intake pill (from `/api/overview.intake`).

**States** — API unreachable: status pill red + banner "Showing snapshot data" if the snapshot exists, otherwise "API offline — retrying".

**Interactions** — `g` then `o/f/d/i` jumps to Overview/Feed/Discover/Inbox; `?` opens the keyboard-shortcut sheet; language stored in `localStorage` and the `lang` URL param overrides it.

**Acceptance criteria**
1. Every route is lazy-loaded; nav highlights the active route.
2. Each route is wrapped in an error boundary; one crashed page never blanks the shell.
3. Tamil toggle switches all shell labels instantly with no layout jump > 4 px.
4. Works at 1366×768 without horizontal scroll.
