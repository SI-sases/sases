import sqlite3

from agi import verify


def test_verify_rolls_back_bad_python(tmp_path, monkeypatch):
    root = tmp_path
    (root / "sample.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setenv("SASES_REPO_ROOT", str(root))
    db = sqlite3.connect(str(tmp_path / "agi.db"))
    assert verify.begin(db, 1, ["sample.py"])["ok"] is True
    (root / "sample.py").write_text("def broken(:\n", encoding="utf-8")
    result = verify.verify(db, 1)
    assert result["ok"] is False
    assert "x = 1" in (root / "sample.py").read_text(encoding="utf-8")
    db.close()


def test_verify_accepts_good_change(tmp_path, monkeypatch):
    root = tmp_path
    (root / "sample.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setenv("SASES_REPO_ROOT", str(root))
    db = sqlite3.connect(str(tmp_path / "agi.db"))
    assert verify.begin(db, 2, ["sample.py"])["ok"] is True
    (root / "sample.py").write_text("x = 2\n", encoding="utf-8")
    result = verify.verify(db, 2)
    assert result["ok"] is True
    assert result["status"] == "verified"
    db.close()
