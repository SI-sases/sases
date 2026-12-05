import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    path = ROOT / "harness_modules" / name / "main.py"
    spec = importlib.util.spec_from_file_location("test_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_dir_tree_allows_external_non_c_path():
    mod = _load("dir_tree")
    assert mod._safe_path("D:/xiaomai/翻墙") == "D:/xiaomai/翻墙"
    assert mod._safe_path(r"D:\xiaomai") == "D:/xiaomai"
    assert mod._safe_path("C:/Windows") is None
    assert mod._safe_path("../secret") is None


def test_file_read_allows_external_non_c_path():
    mod = _load("file_read")
    assert mod._safe_path("D:/xiaomai/翻墙") == "D:/xiaomai/翻墙"
    assert mod._safe_path("C:/Windows") is None


def test_user_home_c_path_is_allowed():
    import os
    home = os.path.abspath(os.path.expanduser("~")).replace("\\", "/")
    mod = _load("file_read")
    assert mod._safe_path(home + "/Desktop/manifest.json") == home + "/Desktop/manifest.json"
    assert mod._safe_path("C:/Windows/win.ini") is None


def test_file_write_allows_user_home_only():
    import os
    home = os.path.abspath(os.path.expanduser("~")).replace("\\", "/")
    mod = _load("file_write")
    assert mod._validate_path(home + "/Desktop/x.txt") == home + "/Desktop/x.txt"
    try:
        mod._validate_path("C:/Windows/x.txt")
        assert False
    except ValueError:
        pass
