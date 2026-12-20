# Spec card: Story mode

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P0 | 2 | 75 min | any route + `?story=1` | `frontend/web/src/features/story/` |

**Goal** — a guided, repeatable 3-minute demo (see `06-story-script.md`).

**Data** — `features/story/script.json` (format: `story-script.example.json`); captions in i18n keys `story.s1…s9`.

**Behaviour** — overlay with a spotlight around `target` (CSS `[data-story=…]` selector), caption card (large type), step counter "3 / 9". Each step navigates by deep link only. `→`/`Space` next, `←` back, `Esc` exit, `S` resume from the last step. Optional steps are skipped if their target is not on the page.

**Acceptance criteria**
1. All steps run in the live build and in the snapshot build.
2. A missing target never blocks: the caption shows centred and a console warning names the selector.
3. Respects reduced motion; spotlight never covers the caption.
4. Editing `script.json` (route, caption, heroes) needs no code change.
