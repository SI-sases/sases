#!/usr/bin/env bash
# Safely recreate the SASES Docker container with a new env file.
# Usage:
#   SASES_ENV_FILE=/root/sases_recreate.env bash deploy/recreate-sases-docker.sh --dry-run
#   SASES_ENV_FILE=/root/sases_recreate.env bash deploy/recreate-sases-docker.sh
set -euo pipefail

CONTAINER="${SASES_CONTAINER:-docker_sases_1}"
ENV_FILE="${SASES_ENV_FILE:-}"
DRY_RUN=0
[ "${1:-}" = "--dry-run" ] && DRY_RUN=1

if [ -z "$ENV_FILE" ] || [ ! -f "$ENV_FILE" ]; then
  echo "SASES_ENV_FILE must point to an existing env file" >&2
  exit 2
fi
if ! docker inspect "$CONTAINER" >/dev/null 2>&1; then
  echo "container not found: $CONTAINER" >&2
  exit 2
fi

IMAGE="$(docker inspect -f '{{.Config.Image}}' "$CONTAINER")"
PORT="$(docker inspect -f '{{(index (index .HostConfig.PortBindings "8001/tcp") 0).HostPort}}' "$CONTAINER")"
BIND="$(docker inspect -f '{{range .HostConfig.Binds}}{{println .}}{{end}}' "$CONTAINER" | head -n1)"
STAMP="$(date +%Y%m%d%H%M%S)"
BACKUP_TAG="${IMAGE%%:*}-backup-${STAMP}"
OLD_NAME="${CONTAINER}_old_${STAMP}"

echo "image=$IMAGE"
echo "port=$PORT"
echo "bind=$BIND"
echo "env_file=$ENV_FILE"
echo "backup_tag=$BACKUP_TAG"
echo "old_name=$OLD_NAME"

if [ "$DRY_RUN" = "1" ]; then
  echo "[dry-run] would commit, stop, rename, run and health-check"
  exit 0
fi

docker commit "$CONTAINER" "$BACKUP_TAG" >/dev/null
docker stop "$CONTAINER" >/dev/null
docker rename "$CONTAINER" "$OLD_NAME"

rollback() {
  echo "rollback..." >&2
  docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
  docker rename "$OLD_NAME" "$CONTAINER" >/dev/null 2>&1 || true
  docker start "$CONTAINER" >/dev/null 2>&1 || true
}
trap rollback ERR

docker run -d --name "$CONTAINER" --restart unless-stopped   -p "0.0.0.0:${PORT}:8001" -v "$BIND" --env-file "$ENV_FILE" "$IMAGE" >/dev/null
sleep 6
code="$(curl -s --max-time 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:${PORT}/health" || true)"
if [ "$code" != "200" ]; then
  echo "health check failed: $code" >&2
  false
fi
trap - ERR
echo "recreated: $CONTAINER (backup=$BACKUP_TAG old=$OLD_NAME)"
