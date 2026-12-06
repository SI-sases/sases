import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("verify_evidence", ROOT / "harness_modules" / "verify_evidence" / "main.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_verify_file_line(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text("one\ntwo\n", encoding="utf-8")
    r = mod.run({"path": str(p), "line": 2, "expected": "two"})
    assert r["success"] is True
    assert r["evidence"]["line"] == 2


def test_reject_mismatch(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text("one\n", encoding="utf-8")
    assert mod.run({"path": str(p), "line": 1, "expected": "two"})["success"] is False
