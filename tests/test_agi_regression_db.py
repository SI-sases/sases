import core.db as db


def test_temp_db_path_and_init_reset(tmp_path, monkeypatch):
    path = tmp_path / "users.db"
    monkeypatch.setattr(db, "DB_PATH", str(path))
    db._INIT_DONE = False
    db.init_db()
    assert path.exists()
    with db.get_db() as conn:
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='users'").fetchone()
