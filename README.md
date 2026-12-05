# BizFlow AI

AI 商务拜访与商机协同管理平台。设计基线：`docs/` 下的 V1.3 开发实施指南。

## 技术栈

- 前端：Next.js 15 / React 19 / TypeScript（`apps/web`）
- 后端：FastAPI / SQLAlchemy 2 / Alembic（`apps/api`）
- 异步：ARQ + Redis，三条独立队列 `parse / agent / notify`（`apps/worker`）
- 数据库：PostgreSQL 16

## 本地环境（WSL2 Ubuntu 24.04）

```bash
# 1. 依赖
cd ~/projects/bizflow
python3 -m venv .venv
.venv/bin/pip install -e apps/api -e apps/worker

# 2. 配置
cp .env.example .env      # 按需修改 DATABASE_URL / REDIS_URL

# 3. 建表
cd apps/api && ../../.venv/bin/alembic upgrade head

# 4. 起服务
../../.venv/bin/uvicorn app.main:app --reload --port 8000
```

健康检查：

- `GET /api/health` —— 进程存活，不依赖外部组件
- `GET /api/health/ready` —— 检查 PostgreSQL + Redis，任一不可用返回 503

## Worker

```bash
cd apps/worker
../../.venv/bin/arq worker.settings.ParseWorkerSettings
../../.venv/bin/arq worker.settings.AgentWorkerSettings
../../.venv/bin/arq worker.settings.NotifyWorkerSettings
```

P0 验收（三条队列各跑一个任务）：

```bash
cd apps/worker && ../../.venv/bin/python -m worker.smoke
```

## 测试

```bash
cd apps/api && ../../.venv/bin/pytest -q
```

## P5 Gold Dataset

```bash
cd apps/api
../../.venv/bin/python -m app.scripts.build_gold_fixtures
../../.venv/bin/python -m app.scripts.evaluate_gold
```

评测输出字段准确率、Evidence 定位率、unknown 覆盖与重复副作用。评测不调用真实模型。

## 目录

```
apps/api       FastAPI（app/core、app/db、app/api）
apps/worker    ARQ WorkerSettings 与 job 函数
apps/web       Next.js（/api/* 由 rewrites 反代到 8000，浏览器只看到 3000）
packages/      前后端契约
infra/         部署相关
fixtures/      AgentRun 录制与评测集
docs/          架构、数据模型、决策记录
```
