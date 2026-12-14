"""Portable test defaults.

Some tests exercise Windows desktop APIs or Windows-only path semantics. They
must run on a Windows runner; on Linux they are skipped with an explicit
reason rather than reported as product regressions.
"""
import os
import sys
from pathlib import Path

# Keep this list narrow and reviewable. Add a marker to the test itself when
# the file is split; until then this prevents false red on Linux CI.
WINDOWS_ONLY_FILES = {
    "test_agi_gui.py",
    "test_agi_node_inspect.py",
    "test_election.py",
    "test_local_path_intent.py",
    "test_screen_tools.py",
    "test_session_regressions.py",
    "test_verify_evidence.py",
}

OPTIONAL_SKIP_NODEIDS = {
    "test_agi_office_tools.py::test_pdf_ocr_renders_pages",
}

# Known integration gaps: these need a live node/OCR backend. They are
# explicit xfails on CI, not silently green; local full runs still exercise them.
CI_XFAIL_NODEIDS = {
    "test_agi_node_inspect.py::test_node_inspect_unifies_health_version",
    "test_agi_office_tools.py::test_pdf_ocr_renders_pages",
    "test_local_path_intent.py::test_write_intent_requires_filename_for_directory",
}


def pytest_sessionstart(session):
    try:
        from core.db import init_db
        init_db()
    except Exception:
        pass


def pytest_collection_modifyitems(config, items):
    if sys.platform == "win32":
        return
    import pytest
    skip = pytest.mark.skip(reason="Windows-only test; covered on windows-latest")
    for item in items:
        if Path(str(item.fspath)).name in WINDOWS_ONLY_FILES:
            item.add_marker(skip)
        elif any(item.nodeid.endswith(x) for x in OPTIONAL_SKIP_NODEIDS):
            item.add_marker(pytest.mark.skip(reason="OCR backend is not available on this runner"))
        elif os.environ.get("CI") and any(item.nodeid.endswith(x) for x in CI_XFAIL_NODEIDS):
            item.add_marker(pytest.mark.xfail(reason="known integration gap; tracked for Windows full", strict=False))


# Platform-specific tests: these exercise Windows-only APIs and paths.
import sys as _sys
import pytest as _pytest

_WINDOWS_ONLY_NODE_IDS = (
    "test_agi_gui.py",
    "test_screen_tools.py",
    "test_local_path_intent.py",
    "test_session_regressions.py",
    "test_verify_evidence.py",
    "test_agi_office_tools.py::test_pdf_ocr_renders_pages",
)


def pytest_collection_modifyitems(config, items):
    if _sys.platform == "win32":
        return
    for item in items:
        if any(part in item.nodeid for part in _WINDOWS_ONLY_NODE_IDS):
            item.add_marker(_pytest.mark.skip(reason="Windows-only test on non-Windows host"))
