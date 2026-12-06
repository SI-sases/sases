import importlib.util
import sys
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "scripts" / "check_node_versions.py"
spec = importlib.util.spec_from_file_location("check_node_versions", PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_version_check_accepts_same_schema(monkeypatch):
    monkeypatch.setattr(mod, "fetch", lambda url: {"node_id": "x", "commit": "abc", "schema_version": 24, "credit_protocol": "sases-credit-v1"})
    monkeypatch.setattr(sys, "argv", ["check", "http://a", "http://b"])
    assert mod.main() == 0


def test_version_check_rejects_schema_drift(monkeypatch):
    values = iter([
        {"node_id": "a", "commit": "x", "schema_version": 24, "credit_protocol": "sases-credit-v1"},
        {"node_id": "b", "commit": "y", "schema_version": 18, "credit_protocol": "sases-credit-v1"},
    ])
    monkeypatch.setattr(mod, "fetch", lambda url: next(values))
    monkeypatch.setattr(sys, "argv", ["check", "http://a", "http://b"])
    assert mod.main() == 1
