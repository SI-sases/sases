"""Publish a client package only after the engineering release gate passes."""
from __future__ import annotations
import argparse, json, os, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.services import engineering_service as eng

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--dest", required=True, help="target directory, e.g. static/downloads")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--remote", default="")
    ap.add_argument("--remote-user", default="root")
    ap.add_argument("--remote-dir", default="")
    ap.add_argument("--remote-password", default=os.environ.get("SASES_REMOTE_PASSWORD", ""))
    args = ap.parse_args()
    gate = eng.release_ready(args.zip)
    print(json.dumps(gate, ensure_ascii=False, indent=2))
    if not gate.get("ok"):
        print("[publish] refused by release gate", file=sys.stderr)
        return 1
    src = Path(args.zip)
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / src.name
    shutil.copy2(src, target)
    if args.manifest and Path(args.manifest).is_file():
        shutil.copy2(args.manifest, dest / Path(args.manifest).name)
    if args.remote:
        if not args.remote_dir:
            print("[publish] --remote-dir required", file=sys.stderr)
            return 1
        import paramiko
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect(args.remote, username=args.remote_user, password=args.remote_password, timeout=20)
        c.exec_command("mkdir -p " + args.remote_dir, timeout=20)
        sftp = c.open_sftp()
        remote_zip = args.remote_dir.rstrip("/") + "/" + src.name
        sftp.put(str(src), remote_zip)
        if args.manifest and Path(args.manifest).is_file():
            sftp.put(args.manifest, args.remote_dir.rstrip("/") + "/" + Path(args.manifest).name)
        sftp.close()
        _, stdout, _ = c.exec_command("sha256sum " + remote_zip, timeout=30)
        remote_hash = stdout.read().decode().split()[0] if stdout else ""
        c.close()
        if remote_hash != gate.get("zip_sha256"):
            print("[publish] remote sha mismatch: " + str(remote_hash), file=sys.stderr)
            return 1
        target = remote_zip
    print(json.dumps({"ok": True, "published": str(target), "sha256": gate.get("zip_sha256")}, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
