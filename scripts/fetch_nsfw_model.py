"""Fetch and verify the NSFW model artifact for image builds.

The 84MB model is intentionally not committed to Git.  Build pipelines run
this once, verify the checksum, then pass `models/nsfw` as build context.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import urllib.request
from pathlib import Path

BASE = "https://hf-mirror.com/onnx-community/nsfw_image_detection-ONNX/resolve/main"
FILES = {
    "config.json": "config.json",
    "preprocessor_config.json": "preprocessor_config.json",
    "model_quantized.onnx": "onnx/model_quantized.onnx",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default="models/nsfw")
    parser.add_argument("--sha256", default="")
    args = parser.parse_args()
    out = Path(args.dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, remote in FILES.items():
        target = out / name
        if target.is_file():
            continue
        url = BASE + "/" + remote
        print("fetch", url)
        with urllib.request.urlopen(url, timeout=120) as resp:
            data = resp.read()
        target.write_bytes(data)
    model = out / "model_quantized.onnx"
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    expected = args.sha256.strip().lower()
    if expected and digest != expected:
        print(f"checksum mismatch: {digest} != {expected}")
        return 1
    (out / "model.sha256").write_text(digest + "\n", encoding="utf-8")
    print("model sha256", digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
