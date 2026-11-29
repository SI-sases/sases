#!/usr/bin/env bash
# Build gate: preflight -> model artifact -> image build -> container smoke.
set -eu
cd "$(dirname "$0")/.."

export SASES_NSFW_MODEL_PATH="${SASES_NSFW_MODEL_PATH:-$PWD/models/nsfw/model_quantized.onnx}"
python3 scripts/preflight.py
python3 scripts/static_manifest.py
if [ ! -f models/nsfw/model_quantized.onnx ]; then
  python3 scripts/fetch_nsfw_model.py
fi
BASE_IMAGE="${BASE_IMAGE:-python:3.12-slim}"
TAG="${TAG:-docker_sases:ci}"
docker build --build-arg BASE_IMAGE="$BASE_IMAGE" \
  --build-arg PIP_INDEX_URL="${PIP_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple}" \
  -f deploy/docker/Dockerfile -t "$TAG" .
docker run --rm "$TAG" python scripts/container_smoke.py
echo "build gate passed: $TAG"
