# backend/backendDocs/10 § 2. Run from the repo root. Uses .venv if present.
# Python packages live in backend/; data/ stays at the repo root.
PY ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
export PYTHONPATH := $(CURDIR)/backend
PYTEST = $(PY) -m pytest -c backend/pyproject.toml

.PHONY: api api-fixtures demo demo-check test perf lint fmt health snapshot stub-export pipeline rehearse

api:            ## dev server, mode from backend/config/api.yaml
	$(PY) -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000 --workers 1

api-fixtures:   ## fixtures + stub models
	OOTY_API_MODE=fixtures OOTY_MODELS=stub $(PY) -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

demo:           ## demo laptop: gold data, real models, one worker
	OOTY_DEMO=true OOTY_API_MODE=gold OOTY_MODELS=real $(PY) -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1

test:
	$(PYTEST)

perf:
	$(PYTEST) -m perf -q

lint:
	$(PY) -m ruff check backend && $(PY) -m ruff format --check backend

fmt:
	$(PY) -m ruff format backend && $(PY) -m ruff check --fix backend

stub-export:    ## fake data/gold/ml from the stub
	$(PY) -m ooty_models_stub export

pipeline:       ## silver then gold
	$(PY) -m ooty_data silver && $(PY) -m ooty_data gold

rehearse:       ## whole pipeline on the real downloads with stub results (labels, not a model)
	$(PY) -m ooty_data silver && $(PY) -m ooty_models_stub rehearse && $(PY) -m ooty_data gold

snapshot:
	$(PY) -m api.export_snapshot --out frontend/web/public/snapshot

health:         ## backend checklist (gold, media, models, heroes, snapshot); A's `ooty_data verify` once it exists
	@$(PY) -m ooty_data verify 2>/dev/null || echo "(ooty_data verify: extraction checks not built yet, owner A)"
	$(PY) -m api.demo

demo-check:     ## the demo checklist with real models, without serving
	$(PY) -m api.demo --models real
