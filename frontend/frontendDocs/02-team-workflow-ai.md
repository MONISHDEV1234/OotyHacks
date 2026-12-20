# 02 — Team workflow with AI agents

Two frontend people, each directing 2–3 AI coding-agent sessions at once. With agents, typing is cheap. What's scarce is **clear specs, consistent design, a stable contract, fast review and clean merges**. This doc sets those up.

## Roles
| | FE-1 (D) | FE-2 |
|---|---|---|
| Title | Experience & design-system owner | Data-viz, interaction & API owner |
| Owns (only they merge changes here) | `frontend/web/src/styles/`, `frontend/web/src/components/ui/`, `frontend/web/src/components/evidence/`, `frontend/web/src/i18n/`, `features/story`, shell layout | `frontend/web/src/lib/api*.ts`, `frontend/web/src/lib/schemas.ts`, `frontend/web/src/lib/fusion.ts`, `frontend/web/src/mocks/`, `features/discover`, every chart wrapper |
| Screens | overview, observation (evidence board), inbox, data-health, story, presentation, what-if, compare | feed, discover, trust, ecology, soundscape, analyze, snapshot, feedback loop, lasso, field report |
| Besides the UI | Runs the Adaption jobs (explanations, Tamil, preference pairs); fact-checks explanation text against the data | Consumes the API built by the backend owner (`../../backend/backendDocs/`); reports contract needs in `REQUESTS.md` |
| Human-only work | Visual taste review, story script, choosing hero items with the team, pitch | Integration checkpoints, performance and offline tests, merge decisions |

If FE-2 is also needed elsewhere, FE-2's wave-2 cards move to FE-1 in this order: ecology → soundscape → trust.

## Repository rules
- One repo: `github.com/Poorna36/OotyHacks`, cloned at `~/Projects/WORK/ooty`. Code goes to `main`; docs started on `research` (merged into `main` at H0). Repo-wide rules: `../../RULES.md`.
- **One spec card = one branch = one worktree = one agent session:**
  ```bash
  git worktree add ../ooty-feed -b feat/feed main     # FE-2's feed agent works only in ../ooty-feed
  git worktree add ../ooty-evidence -b feat/evidence main
  ```
- **Folder ownership is the conflict guard.** An agent writes only inside its feature folder (`frontend/web/src/features/<name>/`) plus its spec's test files. If it needs a shared component changed, it writes a request in `frontend/web/REQUESTS.md` (one line: who, what, why) and continues with a local stub. The owner picks it up.
- **The contract changes only through BE, with FE-2:** BE edits `backend/api/schemas.py` → FE-2 runs `pnpm gen:types` → update fixtures → announce it in the team chat with the diff.
- Commit messages: `feat(feed): virtualised list + filters`, `fix(evidence): playhead drift`. No AI attribution trailers or footers.

## Handing a spec card to an agent (prompt template)
```
You are building the <card name> for Shola Discovery Studio.
Read, in order: frontend/web/CLAUDE.md, frontend/frontendDocs/03-design-system.md, frontend/frontendDocs/04-data-contract.md,
frontend/frontendDocs/specs/<card>.md. Work only inside <folder>. Use fixtures from frontend/web/src/mocks/fixtures.
Time box: <n> minutes of work. When done, run: pnpm verify && pnpm shot <route>
Report: what you built, anything you stubbed, screenshot paths, open questions.
Do not change shared components or the contract; add requests to frontend/web/REQUESTS.md instead.
```

## Review loop (≤ 10 minutes per agent result)
1. Open the screenshots (`frontend/web/shots/<route>-1920.png`, `-1366.png`) and the gallery (`/dev/gallery`).
2. Check against the card's acceptance criteria and the review checklist below.
3. Pass → merge into `main` (rebase first). Fail → send **one precise instruction** back to the same session, e.g. "Decision card shows species name as headline for an Unfamiliar item; follow Copy rule 1."
4. Never merge with a red `pnpm verify`.

### Review checklist
- [ ] Bucket shown first; no forced species for Unfamiliar or Ambiguous
- [ ] Every number has a unit or label; confidence shows the % + band (+ set when present)
- [ ] Loading, empty, error and missing-modality states all exist (check with the `?state=` param, see `07`)
- [ ] Only tokens and shared components; no raw hex, no new fonts
- [ ] Every string goes through i18n keys
- [ ] Keyboard path works; focus is visible
- [ ] No network calls outside `/api` and `/media`

## Integration checkpoints (every 2 h: H2, H4, H6, …)
1. Both owners merge whatever passed review.
2. On `main`: `pnpm verify && pnpm e2e` (demo path against the snapshot/mocks).
3. If red: **everyone stops new work** until `main` is green again (≤ 20 min target).
4. Post a one-line status in the team chat: what merged, what's next, any blocker for the ML side.

## Waves (from `01`)
| Wave | Hours | FE-1 sessions | FE-2 sessions |
|---|---|---|---|
| 0 Foundation | H0–H1.5 | scaffold · design tokens + core components + gallery · agent rules | contract (`schemas.py` + types) · fixtures generator · API skeleton + MSW |
| 1 P0 screens | H1.5–H6 | shell + overview · evidence audio panel · evidence right column + image panel | feed · discover · API over DuckDB + snapshot export |
| 2 P0 finish + P1 | H6–H11 | inbox · story + Tamil · data health | analyze · trust · soundscape · ecology |
| Integration | H11–H15 | real data into FE-1 screens | real data into the API; organiser data flows through |
| 3 Wow | H15–H18 | what-if · compare · presentation | feedback loop · lasso · field report |
| Hardening | H18–H19 | projector + Tamil checks | e2e, offline, performance |
| Freeze | H19→ | bug fixes only | snapshot build, backup video |

Wave 0 is done **in order and by humans first**: the contract and tokens must exist before any screen agent starts, or the agents will invent their own.

## What the frontend needs from A/B/C, and when
| When | What | From |
|---|---|---|
| H1 | Agreement on `04-data-contract.md` and the bucket rules in `05` | A, B, C |
| H10 | First gold export: observations with buckets and audio evidence | B (audio), A |
| H14 | Clusters, map coordinates, priorities, soundscape detections | A, B |
| H16 | Metrics with per-item scores, cached EN/TA explanations, `/api/analyze` on the GPU, head-retrain function (P2) | A, C, D |

## Failure playbook
| Problem | Do this |
|---|---|
| An agent keeps drifting from the design | Point it at `/dev/gallery` and the exact component name; if it persists, start a fresh session with the card |
| Agent invents a library API | Give it the pinned version from `package.json` and the library's docs page; ask it to check the installed type definitions in `node_modules` |
| Contract changed mid-wave | FE-2 regenerates types; every agent session runs `pnpm typecheck` and fixes its own breakage |
| Real data looks different from fixtures | Trust the real data; FE-2 updates fixtures to match within 30 min |
| Backend down during demo | Switch to the snapshot build (`specs/snapshot.md`) |
