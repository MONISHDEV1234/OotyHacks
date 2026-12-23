# REQUESTS — cross-area asks (RULES § 0.5, § 10.2)

One line each: **who → whom**, what, why. The owner answers in place (✅ done / ❌ no + reason).

- **BE → C (fusion rules):** a rain-only clip gets `q_audio < 0.15` (rain energy lowers quality), so the bucket order in `frontend/frontendDocs/05` (low_quality before noise) files it as *Ambiguous / low quality*, not *Noise*. Should a high `p_noise` win over low quality, or should the quality score ignore rain/wind energy? The stub floors quality for `rain` files meanwhile.
- **BE → B, C (ML export):** two **optional** columns, so Ecosystem Pulse and candidate taxa work on real data: `results.noise_class` (`rain|wind|chainsaw|engine|other`, noise rows only; drives human-noise alerts) and `clusters.modality` (`audio|image`; otherwise the backend infers it from member presence). Both are already read if present and validated (`backend/backendDocs/03 § 2.1`); needs your sign-off on the boundary doc.
- **BE → D (i18n):** Tamil labels for the Dossier (`backend/api/dossier/__init__.py`, `LABELS["ta"]`, ~45 short strings). Until then `lang=ta` shows English labels with a note; the stored Tamil explanation is used when present.
- **BE → team:** confirm the confidence bands High ≥ 0.80 / Medium ≥ 0.50 (`backend/ooty_data/gold/assemble.py::BANDS`); no doc defines them yet.
- **BE → D (data contract):** optional additions, nothing removed: `location_blur_m` on observations and summaries, `item_scores.sure`, `metrics.models`, and `GET /api/ghost` (`frontend/frontendDocs/04`). Used by the Ghost Population page and the model cards on Trust; needs your sign-off.
- **BE → D (i18n):** Tamil for the Ghost Population page and the model cards: only the titles exist, the rest shows in English. `story.s5` was changed and needs a check.
