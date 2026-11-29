#!/usr/bin/env bash
# Build gate: image build -> container preflight -> container smoke.
set -eu
cd "$(dirname "$0")/.."

if [ ! -f models/nsfw/model_quantized.onnx ]; then
  python3 scripts/fetch_nsfw_model.py
fi
python3 scripts/static_manifest.py
BASE_IMAGE="${BASE_IMAGE:-python:3.12-slim}"
TAG="${TAG:-docker_sases:ci}"
if [ "${SKIP_BUILD:-0}" != "1" ]; then
  docker build --build-arg BASE_IMAGE="$BASE_IMAGE" \
    --build-arg PIP_INDEX_URL="${PIP_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple}" \
    -f deploy/docker/Dockerfile -t "$TAG" .
fi
docker run --rm -v "$PWD/scripts:/app/scripts:ro" \
  -e SASES_PREFLIGHT_PYTEST=0 \
  -e SASES_HEALTH_URL="${SASES_HEALTH_URL:-http://172.17.0.1:8001/health}" \
  "$TAG" python scripts/preflight.py
docker run --rm -v "$PWD/scripts:/app/scripts:ro" "$TAG" python scripts/container_smoke.py
echo "build gate passed: $TAG"
