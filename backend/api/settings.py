"""Settings: env (OOTY_*) > backend/config/api.yaml > defaults (backend/backendDocs/08 § 1). No secrets needed."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]  # repo root: data/, frontend/web/dist and backend/config resolve from here


class Paths(BaseModel):
    gold_app: Path = Path("data/gold/app")
    gold_ml: Path = Path("data/gold/ml")
    ghost: Path = Path("data/gold/ghost")
    media: Path = Path("data/media")
    fixtures_media: Path = Path("data/mock_media")
    state_db: Path = Path("data/app_state.sqlite")
    uploads: Path = Path("data/uploads")
    cache: Path = Path("data/cache")
    logs: Path = Path("data/logs")
    web_dist: Path = Path("frontend/web/dist")
    snapshot: Path = Path("frontend/web/dist-offline/snapshot")  # make snapshot writes here; the demo check reads it
    models_dir: Path = Path("models")
    intake_status: Path = Path("data/review/intake_stages.json")


class Limits(BaseModel):
    upload_mb: int = 25
    audio_max_s: float = 60
    audio_min_s: float = 1
    image_max_mb: int = 10
    image_max_mpx: int = 40
    queue_max: int = 5
    page_max: int = 200


class FixturesCfg(BaseModel):
    seed: int = 2026
    n_obs: int = 600
    render_media: bool = True


class EventsCfg(BaseModel):
    window_min: int = 10
    burst_gap_s: int = 10


class DuckCfg(BaseModel):
    threads: int = 4
    memory_limit: str = "2GB"


class WriterCfg(BaseModel):
    """The local language model that words the explanations (api/writer.py). It must run on this machine."""

    enabled: bool = True
    url: str = "http://127.0.0.1:11434"
    model: str = "qwen3.5:4b"
    trained_with_adaption: bool = False  # true only for a model that Adaption trained: it changes the label shown
    timeout_s: float = 25
    keep_alive: int | str = -1  # stay loaded


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OOTY_", env_nested_delimiter="__", extra="ignore")

    api_mode: Literal["fixtures", "gold"] = "fixtures"
    models: Literal["stub", "real"] = "stub"
    host: str = "127.0.0.1"
    port: int = 8000
    paths: Paths = Paths()
    limits: Limits = Limits()
    fixtures: FixturesCfg = FixturesCfg()
    events: EventsCfg = EventsCfg()
    duckdb: DuckCfg = DuckCfg()
    writer: WriterCfg = WriterCfg()
    dev_cors: bool = False
    demo: bool = False
    demo_config: Path = Path("backend/config/demo.yaml")
    retrain_enabled: bool = False
    chromium: str = "chromium"  # Dossier PDF via headless Chromium (no Python dependency)
    write_token: str | None = None  # required on writes only if set (LAN mode)
    log_level: str = "INFO"
    root: Path = ROOT

    def path(self, p: Path) -> Path:
        return p if p.is_absolute() else self.root / p


def load_settings(config: Path | None = None, **overrides) -> Settings:
    cfg = config or ROOT / "backend" / "config" / "api.yaml"
    data = yaml.safe_load(cfg.read_text()) if cfg.exists() else {}
    data = data or {}
    if "mode" in data:
        data["api_mode"] = data.pop("mode")
    # env vars win over the file: BaseSettings reads env, then we fill missing keys from the file
    env = Settings()
    merged = {**data, **{k: v for k, v in env.model_dump(exclude_unset=True).items()}, **overrides}
    return Settings(**merged)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
