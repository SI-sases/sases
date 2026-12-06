#!/usr/bin/env bash
# Deploy one already-built SASES image from Git-tracked artifacts.
# No source edits on the server: the image is built from the repo, this script
# only backs up the DB and switches the container.
set -euo pipefail

IMAGE="${IMAGE:-docker_sases:hq97}"
VERSION="${VERSION:-hq97}"
CONTAINER="${CONTAINER:-docker_sases_1}"
DATA_DIR="${DATA_DIR:-/root/sases-docker/deploy/docker/data}"
ENV_FILE="${ENV_FILE:-/root/sases-docker/deploy/docker/.env}"
PORT_BIND="${PORT_BIND:-127.0.0.1:8001:8001}"

STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$DATA_DIR/backups"

if [ -f "$DATA_DIR/users.db" ]; then
  python3 - "$DATA_DIR/users.db" "$DATA_DIR/backups/users-pre-$VERSION-$STAMP.db" <<'PY'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
dst.close()
src.close()
PY
  echo "backup: $DATA_DIR/backups/users-pre-$VERSION-$STAMP.db"
fi

docker rm -f "$CONTAINER" 2>/dev/null || true
docker run -d \
  --name "$CONTAINER" \
  --restart unless-stopped \
  -p "$PORT_BIND" \
  -v "$DATA_DIR:/data" \
  --env-file "$ENV_FILE" \
  -e SASES_VERSION="$VERSION" \
  -e SASES_AVATAR_MODERATION=none \
  -e SASES_VOICE_ENABLED=0 \
  -e SASES_DELETE_ORPHAN_UPLOADS=1 \
  "$IMAGE" \
  python -m uvicorn app_full:app --host 0.0.0.0 --port 8001 --no-access-log --log-level warning

for i in $(seq 1 30); do
  if curl -fsS -m 3 http://127.0.0.1:8001/health >/tmp/sases-health.json; then
    cat /tmp/sases-health.json
    echo
    exit 0
  fi
  sleep 2
done

echo "health check failed" >&2
docker logs --tail 80 "$CONTAINER" >&2 || true
exit 1
