"""Global stop switch for workers."""
from __future__ import annotations

import os
from pathlib import Path


def stop_requested() -> bool:
    if os.environ.get("SASES_STOP", "").lower() in {"1", "true", "yes", "on"}:
        return True
    return Path(os.environ.get("SASES_STOP_FILE", "data/STOP")).exists()
