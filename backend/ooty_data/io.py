"""Small Parquet/JSON helpers with atomic writes (backend/backendDocs/02 § 4)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

JSON_SUFFIX = "_json"


def _encode(rows: list[dict]) -> list[dict]:
    """Columns ending in _json are stored as JSON text; everything else as native Arrow types.

    Every row gets every column (union of keys, first-seen order, missing = None): pyarrow's from_pylist takes
    the columns from the first row only, so mixed rows (audio + image quality) would silently lose columns."""
    keys: dict[str, None] = {}
    for r in rows:
        keys.update(dict.fromkeys(r))
    out = []
    for r in rows:
        out.append(
            {
                k: (json.dumps(v, separators=(",", ":")) if k.endswith(JSON_SUFFIX) and v is not None else v)
                for k in keys
                for v in (r.get(k),)
            }
        )
    return out


def write_parquet(path: Path, rows: list[dict], schema: pa.Schema | None = None, sort_by: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = _encode(rows)
    if sort_by:
        rows = sorted(rows, key=lambda r: (r.get(sort_by) is None, r.get(sort_by)))
    table = pa.Table.from_pylist(rows, schema=schema) if rows else (schema.empty_table() if schema else pa.table({}))
    tmp = path.with_suffix(path.suffix + ".tmp")
    pq.write_table(table, tmp, row_group_size=10_000, compression="zstd")
    os.replace(tmp, path)


def read_parquet(path: Path) -> list[dict]:
    rows = pq.read_table(path).to_pylist()
    for r in rows:
        for k in list(r):
            if k.endswith(JSON_SUFFIX) and isinstance(r[k], str):
                r[k] = json.loads(r[k])
    return rows


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=None, separators=(",", ":"), default=str))
    os.replace(tmp, path)


def read_json(path: Path):
    return json.loads(Path(path).read_text())


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
