"""Shared filesystem root enforcement for AGI tools."""
from __future__ import annotations

import os
from pathlib import Path


def root() -> Path:
    return Path(os.environ.get("SASES_FS_ROOT", os.getcwd())).resolve()


def check(path: str) -> Path:
    raw = str(path or ".")
    root_path = root()
    target = Path(raw)
    if not target.is_absolute():
        target = root_path / target
    target = target.resolve()
    try:
        inside = os.path.commonpath([os.path.normcase(str(root_path)),
                                     os.path.normcase(str(target))]) == os.path.normcase(str(root_path))
    except ValueError:
        inside = False
    if not inside:
        raise PermissionError("path escapes SASES_FS_ROOT")
    return target
