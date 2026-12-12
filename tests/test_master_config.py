from core import master_config


def test_master_url_from_env(monkeypatch):
    monkeypatch.setenv('SASES_MASTER_URL', 'https://master.example.com/')
    assert master_config.master_url() == 'https://master.example.com'


def test_hive_peers_from_env(monkeypatch):
    monkeypatch.setenv('SASES_HIVE_PEERS', 'https://a, https://b/')
    assert master_config.hive_peers() == ['https://a', 'https://b']
