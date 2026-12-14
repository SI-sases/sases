#!/usr/bin/env python3
"""Build the full SOP portable SASES client package."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
import zipfile
import subprocess

ROOT_DEFAULT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = r"D:\sases_build\sases-portable.zip"
DEFAULT_STAGE = r"D:\sases_build\portable_stage"
DEFAULT_EMBED = r"D:\sases\python-embed"

ROOT_DIRS = ("core", "static", "harness_modules", "launcher", "scripts", "wireguard", "agi", "docs/client-ux", "web_adapters", "plugins")
ROOT_FILES = (
    "app_full.py",
    "client_manifest.json",
    "requirements.txt",
    "client_version.json",
    "client_seed.json",
    "BUILD_INFO.json",
    "SASES-start.bat",
    "启动控制台.bat",
    "LICENSE",
    "COMMERCIAL.md",
    "THIRD_PARTY_LICENSES.md",
)
EXCLUDE_DIRS = {
    "__pycache__",
    ".git",
    "build",
    "build_new",
    "dist",
    "onedir",
    "dist-debug",
    "build-debug",
    "dist_onedir",
    "build_debug",
    "build_debug2",
    "build_onedir",
    "build_onedir_release",
    "downloads",
    "_ui_shots",
    ".backups",
    ".update_backup",
    ".update_staging",
    "data",
    "node_modules",
    ".pytest_cache",
}
EXCLUDE_FILES = {
    "users.db",
    "users.db-wal",
    "users.db-shm",
    "remote_users.db",
    "remote_users.db-wal",
    "remote_users.db-shm",
    ".env",
    "local_run.out",
    "local_run.err",
    "remote_run.out",
    "remote_run.err",
    "runtime_port.json",
    "node_identity.json",
    "license.json",
    "message_actions.js",
    "chat.js.bak_api_122834",
}
EXCLUDE_PACKAGES = set()

BAT = """@echo off
cd /d "%~dp0"
set "SASES_PY=%~dp0python-embed\\python.exe"
if not exist "%SASES_PY%" (
  echo python-embed\\python.exe not found: %SASES_PY%
  pause
  exit /b 1
)
if exist "%~dp0scripts\\launcher_update.py" (
  "%SASES_PY%" "%~dp0scripts\\launcher_update.py" >nul 2>&1
)
start "" /min "%SASES_PY%" "%~dp0scripts\\run_forever.py"
:wait_http
timeout /t 2 /nobreak >nul
powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing -Uri http://127.0.0.1:8001/health -TimeoutSec 2).StatusCode | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 goto wait_http
start "" "http://127.0.0.1:8001"
"""

BAT_AGI = """@echo off
cd /d %~dp0
if exist "python-embed\\pythonw.exe" (
  start "" /min "python-embed\\pythonw.exe" -m agi.main_agi --interval 30
) else (
  start "" /min "python-embed\\python.exe" -m agi.main_agi --interval 30
)
"""


def _ignore(directory, names):
    ignored = []
    site_packages = os.path.basename(directory).lower() == "site-packages"
    for name in names:
        keep_static_dist = name == "dist" and os.path.basename(directory).lower() == "static"
        if ((name in EXCLUDE_DIRS or name.startswith(("build_new", "build_icon"))) and not keep_static_dist) or name in EXCLUDE_FILES:
            ignored.append(name)
        elif name.endswith(".pyc") or name.endswith(".pyo"):
            ignored.append(name)
        elif site_packages:
            stem = name.split("-")[0].split(".")[0]
            if name in EXCLUDE_PACKAGES or stem in EXCLUDE_PACKAGES:
                ignored.append(name)
    return ignored


def _remove(path: str) -> None:
    if not os.path.exists(path):
        return

    def _onerror(func, target, _exc):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except Exception:
            pass

    shutil.rmtree(path, onerror=_onerror)


def _copy_tree(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copytree(src, dst, ignore=_ignore, dirs_exist_ok=False)


def _verify(zip_path: str) -> None:
    forbidden = ("users.db", ".env", "static/downloads", "sases_client", "code_update.zip")
    forbidden_prefixes = (
        "docs/architecture/",
        "docs/frontend/",
        "docs/reference/",
        "docs/operations/",
    )
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        bad_docs = [n for n in names if n.startswith(forbidden_prefixes)]
        if bad_docs:
            raise SystemExit("non-generic docs in client package: " + ", ".join(bad_docs[:5]))
        if "docs/client-ux/README.md" not in names:
            raise SystemExit("generic client docs missing: docs/client-ux/README.md")
        forbidden_build = ("launcher/dist_onedir/", "launcher/build_debug/", "launcher/build_debug2/",
                           "launcher/build_onedir/", "launcher/build_onedir_release/")
        names_lower = {str(n).lower() for n in names}
        bad_build = [n for n in names if any(n.lower().startswith(p.lower()) for p in forbidden_build)]
        if bad_build:
            raise SystemExit("launcher build artifacts in package: " + ", ".join(bad_build[:5]))
    for name in names:
        low = name.lower()
        if any(part in low for part in forbidden):
            raise SystemExit(f"forbidden file in package: {name}")
    required = ("SASES启动器.exe", "_internal/vcruntime140.dll", "_internal/vcruntime140_1.dll",
                "_internal/ucrtbase.dll", "_internal/PyQt6/Qt6/plugins/platforms/qwindows.dll",
                "python-embed/python.exe", "python-embed/python312.dll", "python-embed/vcruntime140.dll",
                "core/bootstrap.py", "launcher/launcher.py", "app_full.py", "agi/main_agi.py",
                "docs/client-ux/README.md", "docs/client-ux/04-发布与热更新.md",
                "core/services/node_identity_service.py", "scripts/run_forever.py",
                "scripts/link_agent.py", "scripts/install_sases_node.ps1",
                "static/modules/chat_ask.js", "static/modules/voice_message.js",
                "core/api_routes/mcp_routes.py", "core/api_routes/device_command_routes.py",
                "client_config.example.json",
                "static/dist/app.v2.min.js",
                "static/assets/wisdom/users/manifest.json",
                "static/node_editor.html",
                "static/assets/sases-logo-transparent.svg",
                "static/chat_envelope.js",
                "static/chat_message.js",
                "plugins/sases.media/plugin.json",
                "core/services/node_catalog_service.py",
                "core/services/node_graph_service.py",
                "core/services/node_graph_intent_service.py",
                "core/services/node_graph_run_service.py",
                "core/services/credit_stake_service.py",
                "core/services/readonly_queue_service.py",
                "core/services/credit_risk_service.py",
                "core/api_routes/credit_stake_routes.py",
                "core/api_routes/credit_risk_routes.py",
                "core/services/node_workspace_service.py",
                "core/services/node_asset_service.py",
                "core/services/node_asset_store.py",
                "core/services/feature_flag_service.py",
                "core/services/cdk_service.py",
                "core/services/market_listing_service.py",
                "core/services/market_order_service.py",
                "core/services/node_kind_service.py",
                "core/services/image_ocr_service.py",
                "core/services/node_chat_service.py",
                "core/services/scene_object_service.py",
                "core/services/scene_view_profile_service.py",
                "core/services/plugin_registry_service.py",
                "core/services/media_service.py",
                "core/services/geometry_service.py",
                "core/services/node_job_service.py",
                "core/services/chat_envelope_service.py",
                "core/services/main_agi_context_service.py",
                "core/services/node_graph_repair_service.py",
                "core/services/node_graph_schedule_service.py",
                "core/services/music_service.py",
                "core/services/node_manifest_projection_service.py",
                "core/services/node_trust_service.py",
                "core/services/tool_server_service.py",
                "core/services/tool_executor.py",
                "core/services/tool_result_service.py",
                "core/api_routes/node_workspace_routes.py",
                "core/api_routes/node_asset_routes.py",
                "core/api_routes/feature_routes.py",
                "core/api_routes/market_listing_routes.py",
                "core/api_routes/market_order_routes.py",
                "core/api_routes/node_kind_routes.py",
                "core/api_routes/scene_routes.py",
                "core/api_routes/plugin_routes.py",
                "core/api_routes/tool_server_routes.py",
                "core/api_routes/node_trust_routes.py",
                "core/api_routes/node_catalog_routes.py",
                "core/api_routes/node_graph_routes.py",
                "core/api_routes/capability_routes.py",
                "web_adapters/sases.json",
                "web_adapters/github.json")
    if "client_manifest.json" in names:
        try:
            with zipfile.ZipFile(zip_path) as _zf:
                _manifest = json.loads(_zf.read("client_manifest.json").decode("utf-8"))
            required = tuple(required) + tuple(_manifest.get("required") or [])
            names_lower = {str(n).lower() for n in names}
        except Exception as _exc:
            raise SystemExit("invalid client_manifest.json: " + str(_exc))
    missing = [item for item in required if str(item).lower() not in names_lower]
    if missing:
        raise SystemExit(f"missing required files: {missing}")
    forbidden_exact = ("client_config.json", "data/node_identity.json")
    bad = [item for item in names if os.path.basename(item) in forbidden_exact]
    if bad:
        raise SystemExit(f"per-install file in package: {bad}")
    print(f"[portable] verified {len(names)} files")



def check(root: str) -> int:
    required = [
        "client_manifest.json",
        "core/bootstrap.py", "app_full.py", "launcher/launcher.py",
        "static/index.html", "static/dist/app.v2.min.js",
        "docs/client-ux/README.md", "docs/client-ux/01-小白交互规范.md",
        "docs/client-ux/02-审批与澄清.md", "docs/client-ux/04-发布与热更新.md",
    ]
    try:
        with open(os.path.join(root, "client_manifest.json"), "r", encoding="utf-8") as f:
            required += list(json.load(f).get("required") or [])
    except Exception as exc:
        print("[portable-check] client_manifest error: " + str(exc))
        return 1
    missing = [x for x in required if not os.path.exists(os.path.join(root, x))]
    if missing:
        print("[portable-check] missing: " + ", ".join(missing))
        return 1
    print("[portable-check] ok: " + str(len(required)) + " required files")
    return 0

def build(root: str, out: str, stage: str, embed: str, launcher_exe: str = "",
          version: str = "", build_id: str = "") -> None:
    if not os.path.isdir(embed):
        raise SystemExit(f"python-embed not found: {embed}")
    _embed_py = os.path.join(embed, "python.exe")
    if not os.path.isfile(_embed_py):
        raise SystemExit("python-embed/python.exe missing")
    _probe = subprocess.run([_embed_py, "-c", "import uvicorn, fastapi"], capture_output=True, text=True)
    if _probe.returncode != 0:
        raise SystemExit("python-embed missing runtime deps: " + (_probe.stderr or _probe.stdout)[-300:])
    launcher_exe = launcher_exe or os.path.join(root, "launcher", "dist", "SASES启动器.exe")
    if not os.path.isfile(launcher_exe):
        raise SystemExit("SASES启动器.exe missing; run build_launcher_exe.py first")

    _remove(stage)
    os.makedirs(stage, exist_ok=True)
    _copy_tree(embed, os.path.join(stage, "python-embed"))
    # Client runtime does not use these heavy optional packages.
    for _pkg in ("cv2", "scipy", "scipy.libs", "chromadb", "chromadb_rust_bindings",
                 "kubernetes", "sklearn", "rapidocr_onnxruntime"):
        _path = os.path.join(stage, "python-embed", "Lib", "site-packages", _pkg)
        if os.path.isdir(_path):
            shutil.rmtree(_path, ignore_errors=True)

    for name in ROOT_DIRS:
        src = os.path.join(root, name)
        if os.path.isdir(src):
            _copy_tree(src, os.path.join(stage, name))
    for name in ROOT_FILES:
        src = os.path.join(root, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(stage, name))

    # Ship the static manifest but never ship a database or secrets from data/.
    _example = os.path.join(root, "client_config.example.json")
    if os.path.isfile(_example):
        shutil.copy2(_example, os.path.join(stage, "client_config.example.json"))

    _manifest = os.path.join(root, "data", "static_manifest.json")
    if os.path.isfile(_manifest):
        os.makedirs(os.path.join(stage, "data"), exist_ok=True)
        shutil.copy2(_manifest, os.path.join(stage, "data", "static_manifest.json"))

    # Local version marker only; hot-update manifests are server-side artifacts.
    try:
        _cv = os.path.join(root, "client_version.json")
        _data = json.loads(open(_cv, encoding="utf-8-sig").read()) if os.path.isfile(_cv) else {}
    except Exception:
        _data = {}
    _data.pop("package_url", None)
    _data.pop("sha256", None)
    _data.pop("size", None)
    if version:
        _data["version"] = version
    else:
        _data.setdefault("version", "local")
    if build_id:
        _data["build"] = build_id
    else:
        _data.setdefault("build", "local")
    _data["channel"] = "release" if version else "local"
    with open(os.path.join(stage, "client_version.json"), "w", encoding="utf-8") as _vh:
        json.dump(_data, _vh, ensure_ascii=False, indent=2)
        _vh.write("\n")

    shutil.copy2(launcher_exe, os.path.join(stage, "SASES启动器.exe"))
    _launcher_internal = os.path.join(os.path.dirname(launcher_exe), "_internal")
    if os.path.isdir(_launcher_internal):
        _dst_internal = os.path.join(stage, "_internal")
        if os.path.isdir(_dst_internal):
            shutil.rmtree(_dst_internal, ignore_errors=True)
        shutil.copytree(_launcher_internal, _dst_internal)
    with open(os.path.join(stage, "启动SASES.bat"), "w", encoding="utf-8") as handle:
        handle.write(BAT)
    with open(os.path.join(stage, "启动主AGI.bat"), "w", encoding="utf-8") as handle:
        handle.write(BAT_AGI)

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if os.path.exists(out):
        os.remove(out)
    shutil.make_archive(out[:-4], "zip", stage)
    _verify(out)
    _h = hashlib.sha256()
    with open(out, "rb") as _f:
        for _chunk in iter(lambda: _f.read(1024 * 1024), b""):
            _h.update(_chunk)
    digest = _h.hexdigest()
    with open(out + ".sha256", "w", encoding="utf-8") as handle:
        handle.write(digest + "  " + os.path.basename(out) + "\n")
    print(f"[portable] {out} {os.path.getsize(out) / 1024 / 1024:.1f} MB")
    print(f"[portable] sha256 {digest}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=ROOT_DEFAULT)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--stage", default=DEFAULT_STAGE)
    parser.add_argument("--python-embed", default=DEFAULT_EMBED)
    parser.add_argument("--launcher-exe", default="")
    parser.add_argument("--version", default="")
    parser.add_argument("--build", default="")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        return check(os.path.abspath(args.root))
    build(os.path.abspath(args.root), os.path.abspath(args.out), os.path.abspath(args.stage), os.path.abspath(args.python_embed), os.path.abspath(args.launcher_exe) if args.launcher_exe else "", args.version, args.build)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
