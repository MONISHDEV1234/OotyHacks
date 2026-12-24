# QA Audit — Beyond the Canopy

Ooty Hacks 2026 · Mission 02 · full-repository review

**Date:** 2026-12-24
**Scope:** `backend/`, `ooty_ml/`, `frontend/web/`, `tests/`, `docs/`, config and packaging
**Method:** every claim below was produced by running the code, not by reading it. Findings that could not be reproduced by execution are marked as such.

---

## 1. Verification boundary (read this first)

Not everything in this repository can be checked on a clean machine. Being explicit about which numbers are evidence and which are merely reported:

| Area | Status | Reason |
|---|---|---|
| Ghost Population (bonus mission) | **Independently reproduced** | Runs from the organiser CSVs plus pinned libraries. Re-run twice from scratch. |
| Audio / image metrics (`reports/val_final/`, `reports/val/`) | **Not verifiable here** | `data/` and `models/` are git-ignored and absent. |
| Backend, frontend, lint | **Executed** | Full suites run; results in §3. |

The audio and image numbers — bucket macro-F1 0.875 (audio) / 0.721 (image), unknown AUROC 0.894 / 0.897, ECE 0.040 / 0.026 — **were not validated by this audit**. They are not disputed either; there is simply no evidence available without `data/` and `models/`. Anyone presenting them should be able to regenerate them via `make eval` on a machine that still holds those directories.

### A note on environment-induced false alarms

A first pass ran on libraries *below* `requirements.lock` and produced three findings that turned out to be artifacts of the mismatch. They are listed in §6 and retracted. Everything in §5 was re-confirmed on the exact pinned versions. **Do not audit this repository without installing the lock first.**

---

## 2. Environment used

| Component | Version |
|---|---|
| Python | 3.14.5 (see D6 — the lock does not support this) |
| numpy / pandas / scipy / scikit-learn | 2.5.5 / 3.1.2 / 1.18.1 / 1.10.0 (pinned) |
| pydantic / fastapi | 2.14.4 / 0.168.3 (pinned) |
| lightgbm | 4.7.0 |
| Node / pnpm | 24.16.0 / 10.34.10 |
| OS | Windows 11 |
| `ffmpeg` | **not present** — causes 4 backend audio failures |

---

## 3. Test and lint results

All on the pinned stack.

| Suite | Result |
|---|---|
| `tests/` (ML + data) | **55 passed, 0 failed** |
| `backend/tests` | **164 passed, 6 failed, 2 skipped** |
| Frontend `pnpm typecheck` | clean |
| Frontend `pnpm lint` (eslint) | clean |
| Frontend `pnpm test` (vitest) | **18 / 18 passed** |
| `ruff check backend ooty_ml tests` | All checks passed |
| `ruff format --check backend` | 157 files already formatted |
| `pnpm install --frozen-lockfile` | clean — lockfile valid |

Of the 6 backend failures: **4 are the missing `ffmpeg` binary** (environmental, not defects). The remaining 2 are real and appear as D2 and D4 below.

On a POSIX machine with `ffmpeg` installed, the backend suite is expected to be green — but see D1, which prevents it from running on Windows at all.

---

## 4. Requirements coverage

Checked against the original PDFs, not against the team's summary.

### Main problem statement

All of §4 A–F, all six §5 dashboard views, and all seven §6 evaluation criteria map onto implemented code. The dashboard exposes 12 routes, covering the six required views with room to spare.

`docs/PS2_Analysis_Report.md` is a faithful 1:1 expansion of the official statement with **no drift** — it can be trusted as a working reference.

### Bonus mission — The Ghost Population

Verified by execution, not by reading:

| Constraint | Result |
|---|---|
| Field-verification budget ≤ 30 resource units | **exactly 30 / 30** |
| At least two sites per region | **3 / 8 / 9 across the three regions** |
| BLIND sites analysed independently of hidden ground truth | **all 20 selected sites are BLIND; zero CAL overlap** |
| Core processing functions offline | satisfied by the package — **but see D5** |
| All five mission objectives | addressed |

---

## 5. Defects

**Status: D1–D6 and D8 are fixed in this branch. D7 is a deliberate non-fix (reasoning below).**
Each entry keeps the original diagnosis so the fix can be reviewed against it.

After the fixes, on this machine: `tests/` **55 passed**; `backend/tests` **167 passed, 4 failed**
(all four are the missing `ffmpeg` binary) and the suite now **collects in full on Windows**, which
it previously could not do at all. Ruff clean; `ruff format --check` 157 files.

Ordered by the cost of leaving them unfixed.

### D1 — One line disables the entire backend test suite on Windows — **FIXED**
**`backend/tests/api/test_gold_readonly.py:33`**

`os.geteuid()` is called at module scope inside a `@pytest.mark.skipif` decorator. It does not exist on Windows, so the module raises during collection, and pytest aborts the whole run — **all 41 backend test files, not just this one**.

```python
# current
@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file permissions")
# suggested
@pytest.mark.skipif(getattr(os, "geteuid", lambda: 1)() == 0, reason="root ignores file permissions")
```

### D2 — Demo-preparation crash on a Windows console — **FIXED**
**`backend/api/demo.py:169`** (emitted via `print()` at line 259)

The string `"needs ≥ 3 positive ids that exist in gold"` contains `≥` (U+2265). On a Windows console using the cp1252 code page this raises `UnicodeEncodeError`; the demo-prep thread dies, `prep.done` is never set, and callers block until timeout. `test_demo_prep_flags_problems` fails this way after waiting the full 120 s.

**If the demo laptop runs Windows, `make demo-check` breaks.** Fix by replacing `≥` with `>=`, or by forcing UTF-8 on the output stream. The docstring at line 6 contains a `≤` as well.

### D3 — POSIX-only import breaks the benchmark on Windows — **FIXED**
**`ooty_ml/bench.py:8`** — `import resource` is unguarded and does not exist on Windows, so `python -m ooty_ml bench` cannot run.

*Fix:* replaced with a `_peak_rss_gb()` helper that uses `resource` on POSIX and falls back to `psutil` (already pinned) on Windows, returning `None` if neither can report.

### D4 — Paths serialised platform-dependently, corrupting manifest identifiers — **FIXED**
**`backend/ooty_data/gold/organiser.py`** — surfaced as a `KeyError` in `test_intake_end_to_end`, but the underlying defect is larger than a failing test.

Five sites built identifiers with `str(Path)` instead of `.as_posix()`, so on Windows `item_id` came out as `wildlife_audio\Mystery frog\r3.wav` with backslashes. **Manifests built on Windows do not match manifests built on Linux** — joins silently miss and split hashes diverge. Lines 97, 140, 227, 249 and 261 now all use `.as_posix()`.

### D5 — The documented ghost command fails on a clean machine — **FIXED**
**`ooty_ml/cli.py`**

`main()` deliberately defers the ghost import with the comment *"tabular, needs no encoders or ML config"*, and the `ooty_ml.ghost` package genuinely imports with no heavy dependencies. But the **module-level** imports at the top of `cli.py` already pull `ooty_ml.t3_clean`, which imports `cleanlab`. The deferral is defeated:

```
$ python -m ooty_ml ghost --help
ModuleNotFoundError: No module named 'cleanlab'
```

This undercuts the bonus mission's *"core processing must function offline"* requirement.

*Fix:* the `t0`–`t17` imports moved inside `main()`, after the `ghost` and `ghost-adapt` early-returns. Verified — `python -m ooty_ml ghost --help` now works with only pandas/scipy/sklearn present. The `ghost` Docker target exists to keep this honest.

### D6 — `requirements.lock` cannot be installed on Python 3.14 — **FIXED**
`bioacoustics-model-zoo==0.14.2` requires `>=3.11,<3.14`. Because pip resolves all-or-nothing, the entire install aborts and **nothing** is installed. Meanwhile `pyproject.toml` declares:

```toml
requires-python = ">=3.12"   # no upper bound
```

The declared range permits a Python version the lock cannot satisfy. A judge or new teammate on current Python cannot set the project up.

*Fix:* `requires-python = ">=3.12,<3.14"`. The Python cap and its cause are documented at the top of `requirements.txt`, and the Docker image pins 3.12.

### D7 — Deprecation with a known removal date — **deliberately not fixed**
`LogisticRegression(C=…)` is deprecated in scikit-learn 1.10 and **removed in 1.14**.

Left alone on purpose. The lock pins scikit-learn 1.10.0, so nothing breaks today; the change would touch model hyperparameters in ML code owned by B and C; and the Ghost results were just verified to reproduce bit-exactly on the current pins. Trading that guarantee for a warning that fires on a version nobody is running is a bad deal before judging. Revisit at the next scikit-learn bump — `alpha = 1/C` is the documented equivalent.

### D8 — Two direct dependencies missing from the lock — **FIXED**
Found while deriving `requirements.txt` from the actual imports:

| Package | Imported by | Consequence |
|---|---|---|
| `pydantic-settings` | `backend/api/settings.py:11` | **the API cannot start** |
| `rapidfuzz` | `backend/ooty_data/silver/names.py:15` | taxonomy name matching fails |

Neither appeared in `requirements.lock`, so a clean `pip install -r requirements.lock` produced an environment that could not boot the API. This is narrower than — and should not be confused with — the retracted claim in §6: the lock's other 236 pins were correct. Both have been added.

---

## 6. Retracted findings

Recorded so nobody re-raises them. All three were caused by auditing on libraries older than `requirements.lock`:

| Initially reported | Reality |
|---|---|
| `test_select_sites_is_optimal_and_feasible` fails | **Passes** on pinned pandas 3.1.2. Was an index-name regression in pandas 3.0.5. |
| OpenAPI snapshot is stale / contract drifted | **Passes** on pinned pydantic 2.14.4 + fastapi 0.168.3. Snapshot is correct. |
| `requirements.lock` is missing packages | **False.** It correctly pins all 236 packages. |

---

## 7. Strengths

These are worth defending in the pitch, and worth not regressing.

**The core product rule is enforced structurally, not by convention.**
`backend/api/schemas.py:253` is a Pydantic validator that *raises* if `headline_species` is non-null for an `unfamiliar` or `ambiguous` bucket. The most heavily scored requirement in the problem statement — *"avoid forcefully classifying unfamiliar observations into predefined species categories"* — is made impossible to violate through the API. This is the single best decision in the codebase.

**Field-verification selection is provably optimal.**
`ooty_ml/ghost/decisions.py::select_sites` is an exact 0/1 knapsack solved as a MILP, with the budget and the per-region minimum as hard constraints that raise on infeasibility. Not a greedy heuristic. This directly answers *"optimise field-verification site selection under the available resource constraints."*

**CAL / BLIND discipline is clean.**
`reference_occupancy.csv` contains CAL rows only; `GroupKFold` splits over *sites* rather than rows; there is an explicit `assert not set(cal_sites.site_id) & blind_ids`; and per-fold BLIND predictions are aggregated into genuine uncertainty bands (`p_lo`, `p_hi`, `p_sd`). No leakage was found.

**The headline scientific claim is robust.**
SOUTH shows a naive W0→W3 trend of **+0.1325** (apparent biodiversity gain) but a corrected trend of **−0.024** — a sampling artifact masquerading as recovery. This reproduced across both independent runs, *including* the deliberately mismatched environment. It is the mission directive — *"discover what is truly disappearing, not merely what is no longer being detected"* — demonstrated with numbers.

**Results are bit-exactly reproducible.**
An independent re-run on the pinned stack matched the committed `reports/ghost/report.md` to the last digit: accuracy 0.8992, AUC 0.9607, log-loss 0.2626, Brier 0.0773, ECE 0.037, τ = 0.4, BLIND `genuine_loss` = 130, every trend count identical. RULES §1.8 ("no invented numbers") holds for the Ghost module — verified, not assumed.

**Baselines are reported honestly.**
`naive_any_detection` (0.7417) and `naive_two_detections` (0.8246) sit in the same table as the chosen model (0.8992). Model selection uses a *keep-if-better* rule with a 0.005 log-loss margin, which shows real awareness of selection noise.

**Code hygiene is excellent.** Ruff clean across ~35k lines of Python; 157 files correctly formatted; the frontend typechecks and lints clean under TypeScript strict.

---

## 8. Architecture concerns

### Two unreconciled Ghost implementations — the main credibility risk

These are **not** duplicated code. They are two genuinely different models of the same problem:

| | `ooty_ml/ghost/` | `backend/ooty_ghost/` |
|---|---|---|
| Size | 1,107 lines | 1,274 lines |
| Approach | scikit-learn / LightGBM stacking (`p_stack_ctx`) | hand-written parametric occupancy HMM, MLE fit |
| Writes to | `reports/ghost/` | `data/gold/ghost` |
| Consumed by | the committed report and all documented numbers | **the dashboard** (`backend/api/ghost.py`) |

**Every committed number comes from one implementation; the dashboard serves the other.** Nothing in the repository compares them or declares which is authoritative. A judge opening the Ghost page may see figures that differ from the report with no explanation available.

Two independent models converging is a genuine strength *if presented deliberately*, and a red flag if discovered by a judge. Resolve before judging: either point the dashboard at `reports/ghost/`, or publish a short comparison table naming the authoritative source.

### `ooty_ml/` is structurally orphaned
7,688 lines across 42 files, imported by **nothing** in `backend/`, and with no Makefile target that runs it — only a lint target. The offline-train → export → serve split is legitimate architecture, but because it is undocumented it reads as dead code to a newcomer. One paragraph in `RULES.md` §3 fixes this.

### Documented layout has drifted
`RULES.md` §3 lists five directories under `backend/`; ten exist. Undocumented: `backend/ooty_audio/`, `backend/ooty_photo/`, `backend/ooty_ghost/`, and the root-level `ooty_ml/`, `config/`, `reports/`, `tests/`.

---

## 9. Gaps

- **Frontend test coverage is thin.** 4 test files against 55 source files; 18 tests total, all unit-level (`mel`, `fusion`, `fixtures`, `i18n`). **There are no component or route rendering tests for any of the 12 routes.** The backend has 164 tests; the frontend is where a demo visibly breaks.
- **RULES §1.7 ("simulated" labelled everywhere) is unconfirmed.** The word `simulated` appears only in `backend/api/demo.py` and nowhere in `frontend/web/src`. Needs a UI pass before judging. *(verify)*
- **Threshold tuning is reported slightly optimistically.** τ and the occupancy decision threshold are argmax-tuned on the same out-of-fold data they are then reported against. Within the pinned environment this is perfectly reproducible, so it is a *reporting* nuance rather than a bug — but `reports/ghost/report.md` opens with *"All CAL numbers are out-of-fold over held-out sites,"* which is true for **fitting** and not for **selection and thresholding**. `f1@0.5` (0.7016) is the unbiased figure; `best_f1` (0.7059) carries mild winner's-curse bias. One clarifying sentence in the report removes the objection.
- **`progress.md` does not exist** despite being mandated by RULES §0.1.
- **No `ffmpeg` check** in `make doctor` / `make health`, though the audio path depends on it.

---

## 10. Recommended next steps

### Fix first — roughly one hour, disproportionate payoff
1. **D2** — the `≥` character. A live demo-day crash on Windows, fixed by one character.
2. **D5** — ghost CLI imports. ~10 lines; restores the offline-capability claim.
3. **D1** — `os.geteuid`. One line; unblocks 41 test files for Windows teammates.
4. **D6** — the `<3.14` pin. One line; makes the project installable for a judge.

### Then, the item that actually moves the score
Reconcile the two Ghost implementations (§8). Either repoint the dashboard or publish the comparison and name the authoritative source.

### Presentation
Lead with the **SOUTH reversal**: a region that looks like it is recovering and is in fact flat-to-declining, reproducible across environments. That is the mission directive demonstrated, and it is more persuasive than any F1 score.

Add one sentence to `reports/ghost/report.md` clarifying the threshold-tuning caveat (§9) before a judge asks.

### Where *not* to spend time
Further model-accuracy work. Four of the seven official evaluation criteria are not about classification accuracy, and the weakest verifiable dimension of this project is presentation integrity — two sources of truth, unlabelled simulated data — not modelling quality.

---

## Appendix — reproducing this audit

```bash
# 1. Install the lock FIRST. Auditing without it produces false findings (§6).
#    Requires Python 3.12 or 3.13 — the lock does not resolve on 3.14 (D6).
python -m pip install -r requirements.lock

# 2. Python suites
export PYTHONPATH="$PWD/backend"
python -m pytest tests -q                                    # expect 55 passed
python -m pytest -c backend/pyproject.toml backend/tests -q   # needs ffmpeg on PATH

# 3. Lint
python -m ruff check backend ooty_ml tests
python -m ruff format --check backend

# 4. Frontend
cd frontend/web && pnpm install --frozen-lockfile && pnpm verify

# 5. Independent Ghost reproduction (writes outside the repo; compare to reports/ghost/)
python -c "import sys; sys.path.insert(0,'.'); \
from ooty_ml.ghost.run import run_ghost; \
run_ghost('<organiser-data-dir>', '/tmp/ghost_verify', folds=5, seed=0, budget=30, min_per_region=2)"
```

The organiser dataset directory is local-only and must not be committed. Per-site outputs
(`field_verification.csv`, `occupancy_probabilities.csv`, `trends.csv`) are organiser-derived
and are excluded from this report and from git by design.
