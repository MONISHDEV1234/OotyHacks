# backend/backendDocs/10 § 2. Run from the repo root. Uses .venv if present.
# Python packages live in backend/; data/ stays at the repo root.
PY ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
export PYTHONPATH := $(CURDIR)/backend
# Read/write text as UTF-8 everywhere. Without this, Windows uses the legacy code page (cp1252)
# and any non-ASCII in a report, log or JSON file raises UnicodeEncodeError.
export PYTHONUTF8 := 1
PYTEST = $(PY) -m pytest -c backend/pyproject.toml

.PHONY: api api-fixtures demo demo-check test perf lint fmt health snapshot stub-export pipeline rehearse \
        doctor metadata names splits audio noise images registry priors smartwilds weights adaption checks data-health ml-test ml-lint \
        train eval offline-check explain

api:            ## dev server, mode from backend/config/api.yaml
	$(PY) -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000 --workers 1

api-fixtures:   ## fixtures + stub models
	OOTY_API_MODE=fixtures OOTY_MODELS=stub $(PY) -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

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

snapshot:       ## offline fallback → frontend/web/public/snapshot (paths.snapshot)
	$(PY) -m api.export_snapshot

health:         ## backend checklist (gold, media, models, heroes, snapshot); A's `ooty_data verify` once it exists
	@$(PY) -m ooty_data verify 2>/dev/null || echo "(ooty_data verify: extraction checks not built yet, owner A)"
	$(PY) -m api.demo

offline-check:  ## use the whole app with every outside connection blocked (gold data, real models)
	$(PY) -m api.offline_check --mode gold --models real

explain:        ## the local writer's texts for the stored observations, then the gold build that shows them
	OOTY_API_MODE=gold $(PY) -m api.writer fill && $(PY) -m ooty_data gold

demo-check:     ## the demo checklist with real models, without serving
	$(PY) -m api.demo --models real

# --- served models (RULES § 7.3); the GPU laptop, with the downloads in data/ ---
# train makes every choice on val; eval makes none, so running it again gives the same numbers.

train:          ## fit the photo and sound heads (choices on val only), then the Ghost Population run
	$(PY) -m ooty_photo fit
	$(PY) -m ooty_audio fit
	$(PY) -m ooty_ghost run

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

weights:          ## download model weights into models/ (needs the network, once)
	$(ONLINE) $(PY) -m ooty_data weights

adaption:
	$(PY) -m ooty_data adaption prepare
	$(ONLINE) $(PY) -m ooty_data adaption estimate

checks:
	$(PY) -m ooty_data checks

data-health:    ## extraction health report (data/manifests)
	$(PY) -m ooty_data health

ml-test:
	$(PY) -m pytest -q tests

ml-lint:
	$(PY) -m ruff check ooty_ml tests backend/ooty_data/sources backend/ooty_data/core backend/ooty_data/build
