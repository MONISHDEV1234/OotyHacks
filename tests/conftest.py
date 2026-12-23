"""These modules import ooty_ml parts that need PyTorch (root requirements.lock, CUDA build). Without it they are left
out of collection, with a note in the header, instead of failing the whole run (CI and backend-only laptops)."""

import importlib.util

NEEDS_TORCH = ["test_ml.py", "test_intake.py", "test_tree_loop.py"]
HAS_TORCH = importlib.util.find_spec("torch") is not None

collect_ignore = [] if HAS_TORCH else NEEDS_TORCH


def pytest_report_header(config):
    if not HAS_TORCH:
        return f"torch not installed: not collecting {', '.join(NEEDS_TORCH)} (install the root requirements.lock)"
    return None
