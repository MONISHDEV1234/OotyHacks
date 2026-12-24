# backend/backendDocs/10 § 2. Run from the repo root. Uses .venv if present.
# Python packages live in backend/; data/ stays at the repo root.
PY ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
export PYTHONPATH := $(CURDIR)/backend
# Read/write text as UTF-8 everywhere. Without this, Windows uses the legacy code page (cp1252)
# and any non-ASCII in a report, log or JSON file raises UnicodeEncodeError.
export PYTHONUTF8 := 1
PYTEST = $(PY) -m pytest -c backend/pyproject.toml

.PHONY: api api-fixtures api-real demo demo-check test perf lint fmt health snapshot stub-export pipeline rehearse \
        doctor metadata names splits audio noise images registry priors smartwilds weights adaption checks data-health ml-test ml-lint \
        train eval models models-check models-pack models-publish offline-check writer

api:            ## dev server, mode from backend/config/api.yaml
	$(PY) -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000 --workers 1

api-fixtures:   ## fixtures + stub models
	OOTY_API_MODE=fixtures OOTY_MODELS=stub $(PY) -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

api-real:       ## real models without the site data: analyse your own photos and recordings (after make models)
	OOTY_API_MODE=fixtures OOTY_MODELS=real $(PY) -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1

demo:           ## demo laptop: gold data, real models, one worker
	OOTY_DEMO=true OOTY_API_MODE=gold OOTY_MODELS=real $(PY) -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1

test:           ## backend tests + data/ML tests
	$(PYTEST) backend/tests
	$(PY) -m pytest -q tests

perf:
	$(PYTEST) -m perf -q backend/tests

lint:
	$(PY) -m ruff check backend && $(PY) -m ruff format --check backend
	$(PY) -m ruff check ooty_ml tests

fmt:
	$(PY) -m ruff format backend && $(PY) -m ruff check --fix backend

stub-export:    ## fake data/gold/ml from the stub
	$(PY) -m ooty_models_stub export

pipeline:       ## silver then gold
	$(PY) -m ooty_data silver && $(PY) -m ooty_data gold

rehearse:       ## whole pipeline on the real downloads with stub results (labels, not a model)
	$(PY) -m ooty_data silver && $(PY) -m ooty_models_stub rehearse && $(PY) -m ooty_data gold

snapshot:         ## offline copy of the dashboard in frontend/web/dist-offline: saved results, no API or models
	cd frontend/web && corepack pnpm run build:offline
	$(PY) -m api.export_snapshot

health:         ## backend checklist (gold, media, models, heroes, snapshot); A's `ooty_data verify` once it exists
	@$(PY) -m ooty_data verify 2>/dev/null || echo "(ooty_data verify: extraction checks not built yet, owner A)"
	$(PY) -m api.demo

offline-check:  ## use the whole app with every outside connection blocked (gold data, real models)
	$(PY) -m api.offline_check --mode gold --models real

demo-check:     ## the demo checklist with real models, without serving
	$(PY) -m api.demo --models real

# --- trained models: downloaded, never committed; backend/config/models.lock.json says which version ---

models:         ## after cloning or pulling: download the models that belong to this code (about 2.4 GB the first time)
	$(PY) backend/get_models.py

writer:         ## the offline text writer: download its model into Ollama (3.3 GB, once), then try it
	ollama pull $$($(PY) -c "from api.settings import load_settings as s; print(s().writer.model)")
	$(PY) -m api.writer try --n 12

models-check:   ## which model files are missing, old or changed here
	$(PY) backend/get_models.py check

models-pack:    ## after training: bundle our trained files and update the lock file (make train does this too)
	$(PY) backend/get_models.py pack

models-publish: ## upload the bundle as a GitHub release; then commit the lock file
	$(PY) backend/get_models.py publish

# --- served models (RULES § 7.3); the GPU laptop, with the downloads in data/ ---
# train makes every choice on val; eval makes none, so running it again gives the same numbers.

train:          ## fit the photo and sound heads and what depends on them (choices on val only), then the Ghost run
	$(PY) -m ooty_photo fit
	$(PY) -m ooty_audio fit
	$(PY) -m ooty_audio fit-noise
	$(PY) -m ooty_place fit
	$(PY) -m ooty_taxon fit
	$(PY) -m ooty_ghost run
	$(PY) backend/get_models.py pack

eval:           ## score each served model on its held-out set, then export → data/gold/ml/metrics.json
	@test -f data/photo/head.npz -a -f data/audio/head.npz || { echo "no trained heads in data/: run make train first"; exit 1; }
	@git diff --quiet HEAD -- 2>/dev/null || echo "note: tracked files differ from HEAD; the records will say git_dirty: true"
	$(PY) -m ooty_photo evaluate
	$(PY) -m ooty_audio evaluate
	$(PY) -m ooty_ghost evaluate
	$(PY) -m ooty_models export

# --- data extraction + ML (our side; packages under backend/, run from the repo root) ---
#
# Everything runs offline by default (OOTY_OFFLINE=1): the model loaders read models/ and never
# download. The targets below genuinely need the internet, so they opt out with ONLINE.
ONLINE = OOTY_OFFLINE=0

doctor:
	$(PY) -m ooty_data doctor

metadata:
	$(PY) -m ooty_data metadata

names:
	$(PY) -m ooty_data names

splits:
	$(PY) -m ooty_data splits

audio:
	$(ONLINE) $(PY) -m ooty_data animalclap
	$(ONLINE) $(PY) -m ooty_data gbif sounds
	$(ONLINE) $(PY) -m ooty_data insectset
	$(ONLINE) $(PY) -m ooty_data birdclef

noise:
	$(ONLINE) $(PY) -m ooty_data esc50

images:
	$(ONLINE) $(PY) -m ooty_data wcs
	$(ONLINE) $(PY) -m ooty_data lila
	$(ONLINE) $(PY) -m ooty_data inat

registry:
	$(ONLINE) $(PY) -m ooty_data gbif fallback

priors:
	$(ONLINE) $(PY) -m ooty_data iucn
	$(ONLINE) $(PY) -m ooty_data dem

smartwilds:
	$(ONLINE) $(PY) -m ooty_data smartwilds

weights:          ## research networks only (AnimalCLAP, BioLingual); the dashboard needs `make models`
	$(ONLINE) $(PY) -m ooty_data weights

adaption:
	$(PY) -m ooty_data adaption prepare   # local only: nothing is sent, no credits are spent

checks:
	$(PY) -m ooty_data checks

data-health:    ## extraction health report (data/manifests)
	$(PY) -m ooty_data health

ml-test:
	$(PY) -m pytest -q tests

ml-lint:
	$(PY) -m ruff check ooty_ml tests backend/ooty_data/sources backend/ooty_data/core backend/ooty_data/build
