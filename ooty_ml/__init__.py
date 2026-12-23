"""Beyond the Canopy ML pipeline (Stage A & Stage B)."""

from __future__ import annotations

import sys
from pathlib import Path

# The data package lives in backend/ooty_data (repo layout: backend/, frontend/, docs/); make it importable
# when ooty_ml is run from the repo root without PYTHONPATH=backend.
_BACKEND = Path(__file__).resolve().parents[1] / "backend"
if _BACKEND.is_dir() and str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

__all__ = ["__version__"]
__version__ = "0.1.0"
