# Spec card: Tamil (தமிழ்) support

| Owner | Tier | Wave | Time box | Route | Folder |
|---|---|---|---|---|---|
| FE-1 | P0 | 2 | 45 min | all | `frontend/web/src/i18n/` |

**Goal** — explanations and key UI labels in Tamil for local forest staff (Ooty-specific; sponsor feature via Adaption).

**Scope** — Tamil for: shell nav and top bar, bucket labels, decision-card sentences, explanation text (`explanation.ta` from the API), story captions, inbox statuses. Everything else falls back to English.

**Process** — D exports `en.json` keys → Adaption translate → `ta.json`; a Tamil-reading teammate spot-checks the 30 most visible strings. Explanations come translated from the backend cache.

**Acceptance criteria**
1. No missing-glyph boxes (Noto Sans Tamil bundled; test on the demo laptop).
2. Missing Tamil key → English string, never the raw key.
3. Longer Tamil strings do not break layout at 1366×768 (check badges, nav, decision card).
4. `lang=ta` URL param switches language (used by the story).
