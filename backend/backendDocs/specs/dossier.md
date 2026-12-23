# Spec card: Discovery Dossier

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE (D supplies Tamil strings) | P2 | H14–H17 | 90 min | `backend/api/routes/dossier.py`, `backend/api/dossier/templates/` |

**Goal**: A one-click HTML/PDF evidence report for an observation, cluster or probe, built only from structured fields.

**Read first**: `../04-api.md` § 4 (Dossier); RULES § 1.2, § 1.9

**Inputs**: Observation/cluster/probe data, cached explanations, licences.

**Outputs**: `GET /api/dossier/{kind}/{id}`.

**Steps**
1. Jinja2 templates (en, ta), autoescape.
2. Evidence gallery, set, taxonomy, ecology, priority, licences.
3. PDF via Playwright print; cache by gold version.

**Acceptance criteria**
1. Every number in the dossier exists in the source data (test compares).
2. PDF ≤ 4 s first render.

**Out of scope**: Generating text at request time.
