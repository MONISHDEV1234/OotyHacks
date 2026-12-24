# Beyond the Canopy — Ooty Hacks 2026, Mission 02
#
# Targets
#   runtime  (default)  full platform: FastAPI + the built React dashboard
#   ghost               slim image for the 12th-hour bonus mission, tabular only
#
# The trained models with the dashboard, in one command (docs/MODEL_GUIDE.md):
#   docker compose up --build                    # http://localhost:8000, on the processor
#   docker compose -f compose.yaml -f compose.gpu.yaml up --build      # on an NVIDIA card
#
# Without models (made-up sample data and a stand-in for the models):
#   docker build -t ooty .
#   docker run --rm -p 127.0.0.1:8000:8000 ooty
#
# With real gold data and model weights mounted from the host:
#   docker run --rm --gpus all -p 127.0.0.1:8000:8000 \
#     -v "$PWD/data:/app/data" -v "$PWD/models:/app/models" \
#     -e OOTY_API_MODE=gold -e OOTY_MODELS=real ooty
#
# Ghost Population only — small, fast, no ML stack ("core processing must function offline"):
#   docker build --target ghost -t ooty-ghost .
#   docker run --rm -v "$PWD/hackathon_data:/data:ro" -v "$PWD/out:/out" ooty-ghost \
#     python -m ooty_ml ghost --data /data/PS2_THE_GHOST_POPULATION_Datasets_Final --out /out
#
# Python is pinned to 3.12: bioacoustics-model-zoo requires >=3.11,<3.14, and because pip
# resolves all-or-nothing a single incompatible pin aborts the entire install.


# ---------------------------------------------------------------- 1. build the dashboard
FROM node:24-bookworm-slim AS web-build
WORKDIR /web

# pnpm version comes from package.json "packageManager"
RUN corepack enable
COPY frontend/web/package.json frontend/web/pnpm-lock.yaml ./
RUN corepack install && pnpm install --frozen-lockfile

COPY frontend/web/ ./
# The pages that talk to the API of this image. (`pnpm build` makes the mock version, which never calls it.)
RUN pnpm run build:api


# ---------------------------------------------------------------- 2. build the python env
# Full image (not -slim): hdbscan, pynndescent and friends compile from source.
FROM python:3.12-bookworm AS py-build

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# requirements.lock carries its own --extra-index-url for the CUDA 12.8 torch wheels.
# --build-arg TORCH=cpu installs the same versions without the CUDA parts: a much smaller image, for any computer.
ARG TORCH=cu128
COPY requirements.lock requirements.txt ./
RUN if [ "$TORCH" = cpu ]; then \
      sed -i -e '/^nvidia-.*-cu12==/d' -e '/^cuda-/d' -e '/^triton==/d' -e 's/cu128/cpu/' requirements.lock; \
    fi \
 && pip install --upgrade pip && pip install -r requirements.lock


# ---------------------------------------------------------------- 3. runtime
FROM python:3.12-slim-bookworm AS runtime

# ffmpeg is a BINARY dependency, not a pip package: audio decoding needs it, and without it
# 4 tests in backend/tests/audio/test_embed.py fail.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg libgomp1 \
 && rm -rf /var/lib/apt/lists/*

# PYTHONUTF8: read and write text as UTF-8 regardless of the container locale. Reports and
# JSON files contain non-ASCII; a legacy code page raises UnicodeEncodeError.
# OOTY_OFFLINE=1: model loaders read /app/models and never reach the network. A missing weight
# becomes a clear error instead of a container that hangs trying to download. Override with
# -e OOTY_OFFLINE=0 if you want the image to fetch weights on first run.
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUTF8=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/backend \
    OOTY_OFFLINE=1 \
    HF_HOME=/app/models/hf \
    TORCH_HOME=/app/models/torch

COPY --from=py-build /opt/venv /opt/venv

WORKDIR /app
COPY backend/ ./backend/
COPY ooty_ml/ ./ooty_ml/
COPY config/ ./config/
COPY Makefile pyproject.toml requirements.lock requirements.txt ./
COPY --from=web-build /web/dist ./frontend/web/dist

# data/ and models/ are git-ignored and never baked in; mount them at run time.
RUN mkdir -p data models

# Run as a non-root user. Note: backend/tests/api/test_gold_readonly.py checks that the API
# never writes to gold, which only means anything for a non-root user.
RUN useradd --create-home --uid 10001 ooty && chown -R ooty:ooty /app
USER ooty

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status==200 else 1)"

# One worker: the ML models are loaded once per process (RULES section 7.5).
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]


# ---------------------------------------------------------------- 4. ghost (bonus mission)
# Deliberately does NOT install torch or any encoder. Proves the bonus mission's
# "core processing must function offline" claim and builds in a fraction of the time.
FROM python:3.12-slim-bookworm AS ghost

ENV PYTHONUTF8=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

RUN pip install --no-cache-dir \
      numpy==2.5.5 \
      pandas==3.1.2 \
      scipy==1.18.1 \
      scikit-learn==1.10.0

WORKDIR /app
COPY ooty_ml/__init__.py ooty_ml/__main__.py ooty_ml/cli.py ./ooty_ml/
COPY ooty_ml/ghost/ ./ooty_ml/ghost/

RUN useradd --create-home --uid 10001 ooty && chown -R ooty:ooty /app
USER ooty

ENTRYPOINT ["python", "-m", "ooty_ml"]
CMD ["ghost", "--help"]
