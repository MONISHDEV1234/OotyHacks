# Spec card: Presentation mode

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P1 | 3 | 30 min | any + `?present=1` | `frontend/web/src/app/` |

**Goal** — legible from the back of the room on a projector.

**Behaviour** — root font 18 px, hit areas ≥ 44 px, developer chrome hidden (gallery link, debug badges), light theme forced, cursor highlight ring, `present` persisted for the session.

**Acceptance criteria** — every P0 route at 1366×768 + `?present=1` has no clipped text or horizontal scroll; tested on the real projector before H19.
