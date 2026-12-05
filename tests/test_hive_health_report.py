import importlib.util
import json
from pathlib import Path

import core.db as db

PATH = Path(__file__).resolve().parents[1] / "scripts" / "hive_health_report.py"
spec = importlib.util.spec_from_file_location("hive_health_report", PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_health_report_writes_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "health.db"))
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    assert mod.main() == 0
    log = tmp_path / "data" / "hive_health.log"
    assert log.exists()
    row = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert "stats" in row and "peers" in row
    assert row["stats"]["pending"] == 0
