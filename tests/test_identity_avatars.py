import sqlite3
from core.services import identity_avatars


def test_identity_avatar_write_and_read(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "users.db"))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    identity_avatars.set(cur, "user", 1, "/a.jpg", "h1")
    identity_avatars.set(cur, "ai", 1, "/b.jpg", "h2")
    conn.commit()
    assert identity_avatars.get(conn, "user", 1) == "/a.jpg"
    assert identity_avatars.get(conn, "ai", 1) == "/b.jpg"
    conn.close()
