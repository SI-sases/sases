"""Portable test defaults.

Some tests exercise Windows desktop APIs or Windows-only path semantics. They
must run on a Windows runner; on Linux they are skipped with an explicit
reason rather than reported as product regressions.
"""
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
