"""JSON Lines logs to data/logs/api.jsonl (rotating 10 MB × 5) + readable console (backend/backendDocs/08 § 2)."""

from __future__ import annotations

import json
import logging
import logging.handlers
from datetime import datetime
from pathlib import Path

from api.state import IST

_STD = set(vars(logging.LogRecord("", 0, "", 0, "", (), None)).keys()) | {"message", "asctime"}
_REDACT = {"authorization", "cookie", "x-write-token", "password", "token", "api_key"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        d = {
            "ts": datetime.fromtimestamp(record.created, IST).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for k, v in record.__dict__.items():
            if k not in _STD:
                d[k] = "[redacted]" if k.lower() in _REDACT else v
        if record.exc_info:
            d["exc"] = self.formatException(record.exc_info)
        return json.dumps(d, default=str)


def setup_logging(log_dir: Path, level: str = "INFO") -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("ooty")
    if getattr(root, "_ooty_configured", False):
        return
    root.setLevel(level)
    fh = logging.handlers.RotatingFileHandler(log_dir / "api.jsonl", maxBytes=10 * 2**20, backupCount=5)
    fh.setFormatter(JsonFormatter())
    ch = logging.StreamHandler()
    ch.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root.addHandler(fh)
    root.addHandler(ch)
    root.propagate = False
    root._ooty_configured = True  # type: ignore[attr-defined]
