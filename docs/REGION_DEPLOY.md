> **Legacy region runbook.**
> For the current local runtime and main AGI monitoring, see
> [architecture.md](architecture.md) and [local-runtime.md](local-runtime.md).

# SASES hq97 区域部署

本文件是 hq97 的区域部署手册。服务器上只执行命令，不手工改源码或静态文件。

## 镜像

统一使用：

```text
docker_sases:hq97
```

构建（一次）：

```bash
cd /root/sases
git -c http.version=HTTP/1.1 fetch origin main
git reset --hard origin/main
docker build \
  --build-arg BASE_IMAGE=sases-base:3.12 \
  -f deploy/docker/Dockerfile \
  -t docker_sases:hq97 .
```

## 环境

复制 `deploy/env/hq97.env.example` 为实际 `.env`，不要提交密钥。

```text
SASES_VOICE_ENABLED=0
SASES_AVATAR_MODERATION=none
```

## 数据库

先备份：

```bash
python3 - <<'PY'
import sqlite3
src = sqlite3.connect("/data/users.db")
dst = sqlite3.connect("/data/backups/users-pre-hq97.db")
with dst:
    src.backup(dst)
PY
```

迁移：

```bash
python scripts/migrate_schema.py --db /data/users.db
```

旧表保留：

```text
user_avatars
user_ai_avatars
```

## 切换

```bash
IMAGE=docker_sases:hq97 bash scripts/region_deploy.sh
```

默认只绑定：

```text
127.0.0.1:8001
```

外部通过 Nginx 模板 `deploy/nginx/sases.conf` 访问。

## 验收

```bash
curl -s http://127.0.0.1:8001/health
export SASES_AGI_URL=http://127.0.0.1:8099
export SASES_AGI_TOKEN=...
python scripts/route_smoke.py
```

## 回滚

```bash
docker rm -f docker_sases_1
docker run ... docker_sases:rollback ...
```

数据库只在 schema 不兼容时恢复备份；hq97 是新增表，通常不需要恢复。
