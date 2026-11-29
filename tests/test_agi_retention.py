import os
import time
from agi.retention import cleanup


def test_retention_removes_old_files(tmp_path):
    old = tmp_path / "verify" / "1"
    old.mkdir(parents=True)
    old_file = old / "x"
    old_file.write_text("x")
    old_time = time.time() - 10 * 86400
    os.utime(old_file, (old_time, old_time))
    os.utime(old, (old_time, old_time))
    out = cleanup(tmp_path, {"verify": 7})
    assert out["verify"] == 1
