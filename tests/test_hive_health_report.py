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


def test_health_report_webhook_on_dead_letter(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "health2.db"))
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(mod.config, "HIVE_PEERS", [])
    monkeypatch.setattr(mod.hive_event_service, "stats", lambda: {"events": 0, "pending": 0, "dead_letters": 1, "archived": 0, "last_event_at": None})
    calls = []
    class Opener:
        def open(self, req, timeout=0):
            calls.append(req.full_url)
            class R:
                def read(self): return b"{}"
            return R()
    monkeypatch.setattr(mod.urllib.request, "build_opener", lambda *a, **k: Opener())
    monkeypatch.setenv("SASES_HIVE_ALERT_WEBHOOK", "http://hook/test")
    assert mod.main() == 0
    assert calls == ["http://hook/test"]
