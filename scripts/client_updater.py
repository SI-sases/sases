#!/usr/bin/env python3
"""SASES client hot updater.

Downloads a signed-by-hash update bundle, verifies SHA256, and atomically
replaces only code directories. User data (users.db/.env/data/uploads) is
never touched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import urllib.request
import zipfile
from urllib.parse import urljoin

# Built-in update entry.  Do not depend on .env: a freshly copied client
# must still be able to find the release manifest.
DEFAULT_UPDATE_BASES = [
    "http://10.0.0.1:8001",
    "https://vessel-goal-diamonds-blowing.trycloudflare.com",
]
DEFAULT_MANIFEST_URLS = [base.rstrip("/") + "/static/downloads/client_version.json"
                         for base in DEFAULT_UPDATE_BASES]
DEFAULT_MANIFEST_URLS.append("http://127.0.0.1:8001/static/downloads/client_version.json")
_update_base = os.getenv("SASES_UPDATE_BASE", "").strip().rstrip("/")
if _update_base:
    DEFAULT_MANIFEST_URLS.append(_update_base + "/static/downloads/client_version.json")
_env_urls = os.getenv("SASES_CLIENT_UPDATE_URL", "").strip()
if _env_urls:
    DEFAULT_MANIFEST_URLS = [u.strip() for u in _env_urls.split(",") if u.strip()]
ALLOWED_ROOTS = ("core", "static", "scripts", "launcher", "wireguard", "harness_modules")
ALLOWED_ROOT_FILES = ("BUILD_INFO.json", "client_config.example.json", "SASES启动器.exe", "启动SASES.bat", "启动主AGI.bat")
EXCLUDED_PARTS = {"__pycache__", ".git", "build", "node_modules"}


class UpdateError(Exception):
    pass


def _version_tuple(value: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", value or "")) or (0,)


def _read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def local_version(root: str) -> dict:
    for name in ("client_version.json", "version.json"):
        path = os.path.join(root, name)
        if os.path.exists(path):
            try:
                data = _read_json(path)
                return {"version": str(data.get("version") or ""), "build": str(data.get("build") or ""), "raw": data}
            except Exception:
                pass
    return {"version": "", "build": "", "raw": {}}


def fetch_manifest(urls=None) -> tuple[dict, str]:
    errors = []
    for url in urls or DEFAULT_MANIFEST_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SASES-Updater"})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if not data.get("version") or not data.get("package_url"):
                raise UpdateError("manifest missing version/package_url")
            return data, url
        except Exception as exc:
            errors.append(f"{url}: {exc}")
    raise UpdateError("no update manifest reachable: " + " | ".join(errors))


def is_newer(remote: dict, local: dict) -> bool:
    rv = _version_tuple(remote.get("version", ""))
    lv = _version_tuple(local.get("version", ""))
    if rv != lv:
        return rv > lv
    return bool(remote.get("build") and remote.get("build") != local.get("build"))


def download(url: str, expected_sha: str, expected_size: int | None, dest: str) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "SASES-Updater"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    digest = hashlib.sha256()
    total = 0
    with opener.open(req, timeout=60) as resp, open(dest, "wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            digest.update(chunk)
            total += len(chunk)
    if expected_size and total != int(expected_size):
        raise UpdateError(f"size mismatch: {total} != {expected_size}")
    actual = digest.hexdigest()
    if expected_sha and actual.lower() != str(expected_sha).lower():
        raise UpdateError(f"sha256 mismatch: {actual}")


def extract_safe(zip_path: str, staging: str) -> None:
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            parts = [p for p in name.split("/") if p]
            if not parts or name.startswith("/") or ".." in parts:
                continue
            if parts[0] not in ALLOWED_ROOTS:
                if len(parts) == 1 and parts[0] in ALLOWED_ROOT_FILES:
                    target = os.path.join(staging, parts[0])
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with zf.open(info) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                continue
            if any(part in EXCLUDED_PARTS for part in parts):
                continue
            target = os.path.join(staging, *parts)
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


def _safe_rel(name: str) -> str:
    name = name.replace("\\", "/").lstrip("/")
    parts = [p for p in name.split("/") if p and p not in (".", "..")]
    if not parts:
        raise UpdateError("path not allowed: " + name)
    if len(parts) == 1 and parts[0] in ALLOWED_ROOT_FILES:
        return parts[0]
    if parts[0] not in ALLOWED_ROOTS:
        raise UpdateError("path not allowed: " + name)
    return "/".join(parts)


def validate_bundle(staging: str, mode: str) -> None:
    """Refuse a full-directory bundle that would delete required modules."""
    if mode == "files":
        return
    required = [
        "core/services",
        "core/api_routes",
        "core/services/node_identity_service.py",
        "scripts/run_forever.py",
        "scripts/client_ops_agent.py",
        "scripts/link_agent.py",
        "scripts/install_sases_node.ps1",
        "static/modules/chat_ask.js",
        "static/modules/voice_message.js",
    ]
    for rel in required:
        if not os.path.exists(os.path.join(staging, *rel.split("/"))):
            raise UpdateError("incomplete full bundle, missing: " + rel)


def apply_files(root: str, staging: str, files: list[str], backup_root: str) -> list[str]:
    changed = []
    for name in files:
        rel = _safe_rel(str(name))
        src = os.path.join(staging, *rel.split("/"))
        if not os.path.isfile(src):
            raise UpdateError("bundle missing file: " + rel)
        dst = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isfile(dst):
            bak = os.path.join(backup_root, *rel.split("/"))
            os.makedirs(os.path.dirname(bak), exist_ok=True)
            shutil.copy2(dst, bak)
        shutil.copy2(src, dst)
        changed.append(rel)
    return changed


def apply_update(root: str, manifest: dict, manifest_url: str) -> dict:
    package_url = urljoin(manifest_url, manifest["package_url"])
    staging = os.path.join(root, ".update_staging")
    backup_root = os.path.join(root, ".update_backup", time.strftime("%Y%m%d_%H%M%S"))
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging, exist_ok=True)
    os.makedirs(backup_root, exist_ok=True)

    zip_path = os.path.join(staging, "update.zip")
    download(package_url, manifest.get("sha256", ""), manifest.get("size"), zip_path)
    extract_safe(zip_path, staging)

    mode = str(manifest.get("scope") or ("files" if manifest.get("files") else "legacy")).lower()
    if mode not in ("files", "full", "legacy"):
        raise UpdateError("invalid scope: " + mode)
    if mode == "full" and manifest.get("require_complete"):
        validate_bundle(staging, mode)

    moved = []
    try:
        if mode == "files":
            files = manifest.get("files") or []
            if not files:
                raise UpdateError("files mode requires files[]")
            moved = apply_files(root, staging, files, backup_root)
        else:
            for name in ALLOWED_ROOTS:
                src = os.path.join(root, name)
                dst = os.path.join(backup_root, name)
                if os.path.exists(src):
                    os.replace(src, dst)
                    moved.append(name)
                new = os.path.join(staging, name)
                if os.path.exists(new):
                    os.replace(new, src)
            # Keep /version metadata and first-run template in sync.
            for meta in ("BUILD_INFO.json", "client_config.example.json"):
                src_meta = os.path.join(staging, meta)
                dst_meta = os.path.join(root, meta)
                if os.path.exists(src_meta):
                    if os.path.exists(dst_meta):
                        shutil.copy2(dst_meta, os.path.join(backup_root, meta))
                    shutil.copy2(src_meta, dst_meta)
                    moved.append(meta)
        with open(os.path.join(root, "client_version.json"), "w", encoding="utf-8") as handle:
            json.dump({
                "version": manifest.get("version"),
                "build": manifest.get("build", ""),
                "channel": manifest.get("channel", "test"),
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }, handle, ensure_ascii=False, indent=2)
    except Exception:
        if mode in ("full", "legacy"):
            for name in ALLOWED_ROOTS:
                src = os.path.join(root, name)
                dst = os.path.join(backup_root, name)
                if os.path.exists(src):
                    shutil.rmtree(src, ignore_errors=True)
                if os.path.exists(dst):
                    os.replace(dst, src)
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    return {
        "version": manifest.get("version"),
        "build": manifest.get("build", ""),
        "backup": backup_root,
        "package_url": package_url,
        "mode": mode,
        "changed": moved,
    }


def check_and_apply(root: str, urls=None, apply: bool = True) -> dict:
    if os.getenv("SASES_CLIENT_UPDATE_DISABLE", "").strip().lower() in ("1", "true", "yes"):
        return {"updated": False, "disabled": True}
    local = local_version(root)
    manifest, manifest_url = fetch_manifest(urls)
    if not is_newer(manifest, local):
        return {"updated": False, "local": local.get("version"), "remote": manifest.get("version")}
    if not apply:
        return {"updated": False, "available": True, "local": local.get("version"), "remote": manifest.get("version")}
    result = apply_update(root, manifest, manifest_url)
    result["updated"] = True
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    parser.add_argument("--manifest", action="append", help="manifest URL, repeatable")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = check_and_apply(args.root, args.manifest, apply=not args.check)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
