from core import master_config


def test_master_url_from_env(monkeypatch):
    monkeypatch.setenv('SASES_MASTER_URL', 'https://master.example.com/')
    assert master_config.master_url() == 'https://master.example.com'


def test_master_url_local_fallback_only_for_master(monkeypatch):
    monkeypatch.delenv('SASES_MASTER_URL', raising=False)
    monkeypatch.delenv('HIVE_MASTER', raising=False)
    monkeypatch.setenv('HIVE_ROLE', 'master')
    monkeypatch.setenv('SASES_PORT', '8123')
    assert master_config.master_url() == 'http://127.0.0.1:8123'
    monkeypatch.setenv('HIVE_ROLE', 'slave')
    assert master_config.master_url() == ''


def test_hive_peers_from_env(monkeypatch):
    monkeypatch.setenv('SASES_HIVE_PEERS', 'https://a, https://b/')
    assert master_config.hive_peers() == ['https://a', 'https://b']
