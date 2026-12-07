# 深圳容器 Tar 发布流程

深圳 `10.0.0.3` 的 `/app` 不是 git 仓库，禁止假设 `git pull` 可用。

## 1. 发布物

从 release tag 生成：

```bash
git archive --format=tar.gz \
  -o sases-shenzhen-v1.0.6.tar.gz \
  v1.0.6-server-20261207

sha256sum sases-shenzhen-v1.0.6.tar.gz
```

本次：

```text
sha256 c16554abfa693ce0f5846f86dfddb8a4b1b21902d3f122f91044519ba758aa30
```

## 2. 备份

```bash
TS=20261207-2210
docker cp docker_sases_1:/data/users.db /root/shenzhen-users-pre-$TS.db
docker cp docker_sases_1:/app/.env /root/shenzhen-env-pre-$TS.bak
docker inspect docker_sases_1 > /root/shenzhen-inspect-pre-$TS.json
docker commit docker_sases_1 sases-shenzhen:pre-$TS
```

## 3. 部署

```bash
scp sases-shenzhen-v1.0.6.tar.gz root@10.0.0.3:/tmp/
ssh root@10.0.0.3
docker cp /tmp/sases-shenzhen-v1.0.6.tar.gz docker_sases_1:/tmp/
docker exec docker_sases_1 sh -lc \
  'tar -xzf /tmp/sases-shenzhen-v1.0.6.tar.gz -C /app'
docker restart docker_sases_1
```

不要覆盖：

```text
/app/.env
/data
/app/data
/app/uploads
```

## 4. 验证

```bash
curl -s http://127.0.0.1:8001/health
curl -s http://127.0.0.1:8001/version
curl -s http://127.0.0.1:8001/agi/agents
curl -s http://127.0.0.1:8001/agents/list
```

本次结果：

```text
health 200 / ok true
node_id node-A
tables 158
commit 551ffdd
```

## 5. 回滚

```bash
docker stop docker_sases_1
docker cp /root/shenzhen-users-pre-<TS>.db docker_sases_1:/data/users.db
docker cp /root/shenzhen-env-pre-<TS>.bak docker_sases_1:/app/.env
# 用旧镜像或旧 tar 覆盖 /app
docker start docker_sases_1
```

## 6. 规则

```text
深圳不安装 git
每次从 tag 生成 tar
校验 sha256
备份 DB/.env
只覆盖 /app 代码
不覆盖 /data
```
