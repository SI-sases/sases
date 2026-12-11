import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from ui.main_window import MainWindow
from scripts import client_updater


def test_launcher_hides_noise_but_keeps_errors():
    hide = MainWindow._hide_noise
    assert hide("[wrapper] root=D:\\sases")
    assert hide("[timing] create_app 0.1s")
    assert hide("[seed] client seed rows inserted: 0")
    assert hide("[API] GET /messages/conversations - 200 (0.010s)")
    assert hide("[LocalEmbedding] Missing deps")
    assert hide("[DashScope] no key")
    assert not hide("[API] GET /auth/me - 404 (0.100s)")
    assert not hide("[API] POST /x - 500 (0.100s)")
    assert not hide("Traceback (most recent call last)")
    assert not hide("[启动失败] port busy")


def test_updater_default_manifest_is_local_first(monkeypatch):
    monkeypatch.delenv("SASES_CLIENT_UPDATE_URL", raising=False)
    monkeypatch.delenv("SASES_UPDATE_BASE", raising=False)
    import importlib
    reloaded = importlib.reload(client_updater)
    assert reloaded.DEFAULT_MANIFEST_URLS[0].startswith("http://127.0.0.1:8001/")
