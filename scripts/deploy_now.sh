#!/usr/bin/env bash
# Gate first, then switch the container. Never switch an unverified image.
set -eu
cd "$(dirname "$0")/.."
TAG="${TAG:-docker_sases:latest}"
export TAG
bash scripts/deploy_gate.sh
docker rm -f docker_sases_1 || true
docker run -d --name docker_sases_1 --restart unless-stopped \
  -p 0.0.0.0:8001:8001 \
  -v "$PWD/deploy/docker/data:/data" \
  --env-file "$PWD/deploy/docker/.env" \
  -e SASES_DELETE_ORPHAN_UPLOADS=1 "$TAG" \
  python -m uvicorn app_full:app --host 0.0.0.0 --port 8001 --no-access-log --log-level warning
sleep 15
curl -sf http://127.0.0.1:8001/health
echo "deployed $TAG"
