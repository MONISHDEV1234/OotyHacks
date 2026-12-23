"""DataStore interface (backend/backendDocs/04 § 2) and shared query helpers."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from typing import Literal, Protocol

SortKey = Literal["time", "priority", "confidence"]


@dataclass
class ObsQuery:
    bucket: list[str] = field(default_factory=list)
    modality: str | None = None
    missing: str | None = None
    site: list[str] = field(default_factory=list)
    from_: str | None = None
    to: str | None = None
    conf_min: float | None = None
    conflict: bool | None = None
    q: str | None = None
    cluster: str | None = None
    sort: SortKey = "time"
    cursor: str | None = None
    limit: int = 50


class BadCursor(ValueError):
    pass


def encode_cursor(key, obs_id: str) -> str:
    raw = json.dumps({"k": key, "id": obs_id}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[object, str]:
    try:
        pad = "=" * (-len(cursor) % 4)
        d = json.loads(base64.urlsafe_b64decode(cursor + pad))
        return d["k"], str(d["id"])
    except Exception as e:  # noqa: BLE001
        raise BadCursor("invalid cursor") from e


def sort_value(s: dict, sort: SortKey):
    """Sort key for a summary; descending order everywhere, missing values last."""
    if sort == "time":
        return s["recorded_at"]
    if sort == "priority":
        return s.get("priority") if s.get("priority") is not None else -1.0
    return s.get("p") if s.get("p") is not None else -1.0


class DataStore(Protocol):
    kind: str

    def version(self) -> str: ...
    def overview_static(self) -> dict: ...
    def list_observations(self, q: ObsQuery, tau_conflict: float) -> tuple[list[dict], str | None, int]: ...
    def get_observation(self, obs_id: str) -> dict | None: ...
    def summaries_for(self, ids: list[str]) -> list[dict]: ...
    def list_clusters(self) -> list[dict]: ...
    def get_cluster(self, cid: str) -> dict | None: ...
    def map_points(self) -> dict: ...
    def list_soundscapes(self) -> list[dict]: ...
    def get_soundscape(self, sid: str) -> dict | None: ...
    def inbox_base(self) -> list[dict]: ...
    def trends(self, site: str | None, from_: str | None, to: str | None) -> dict: ...
    def data_health(self) -> dict: ...
    def metrics(self) -> dict: ...
    def sites(self) -> list[dict]: ...
    def species(self) -> list[dict]: ...
    def exists(self, obs_id: str) -> bool: ...
    def species_raw(self) -> list[dict]: ...
    def nearby_records(self) -> dict[tuple[str, str], int]: ...
    def pulse(self, site: str | None = None) -> list[dict]: ...
    def candidates(self) -> list[dict]: ...
    def licences(self, obs_ids: list[str]) -> dict[str, list[dict]]: ...
