# 07 — QA checklist (owner: FE-2)

## Definition of done (every spec card)
- [ ] `pnpm verify` green (typecheck, lint, unit tests)
- [ ] `pnpm shot <route>` screenshots at 1920×1080 and 1366×768 reviewed by the owner
- [ ] All acceptance criteria of the card met
- [ ] States reachable via `?state=loading|empty|error` and a fixture with a missing modality
- [ ] No console errors or warnings; no network requests outside `/api` and `/media` (check the Network tab)
- [ ] Strings in `en.json` (and `ta.json` where the card says so)

## Every checkpoint (H2, H4, …)
- [ ] `main` builds: `pnpm build`
- [ ] `pnpm e2e` passes (demo path against mocks/snapshot)
- [ ] Gallery `/dev/gallery` renders without errors

## Before the feature freeze (H18–H19)
**Demo path**
- [ ] Story mode runs all steps on real data, in live and snapshot builds
- [ ] Hero items chosen; caption numbers match the screen
- [ ] Tamil explanation renders (no missing-glyph boxes) on the demo laptop

**Robustness**
- [ ] Unplug the network: app, map, media and what-if still work
- [ ] Kill the API: the snapshot build serves the full story (live analysis shows its "offline" note)
- [ ] Cold start (`make demo`) to usable UI < 10 s; models warm for live analysis
- [ ] Live analysis: 3 sample files end to end; a bad file shows a clear error, not a hang

**Performance**
- [ ] Initial JS < 300 KB gzipped (`pnpm build` report); ECharts and MapLibre load lazily
- [ ] Discovery map with all points pans/zooms/lassos smoothly
- [ ] Feed scrolls 5,000 rows smoothly (virtualised)
- [ ] Spectrograms ≤ 150 KB each

**Accessibility and legibility**
- [ ] Lighthouse accessibility ≥ 90 on `/`, `/feed`, `/obs/:id`, `/discover`, `/inbox`
- [ ] Keyboard-only run of the feed and story mode
- [ ] Presentation mode on the real projector: labels readable from the back of the room
- [ ] No mock data anywhere in the demo (MOCK DATA ribbon absent)

## After freeze (H19–H21)
- [ ] Bug fixes only, each with a screenshot before/after
- [ ] Snapshot build exported and tested on a second laptop
- [ ] Backup video of the full story recorded (screen + narration)
