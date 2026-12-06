# BizFlow AI

AI 商务拜访与商机协同管理平台。设计基线：`docs/` 下的 V1.3 开发实施指南。

核心能力：客户/联系人/拜访/商机/任务闭环、附件解析与 AI 字段建议、人工审阅、经营看板，以及 P7 的拜访效能分析（拜访关联商机、目的/方式、重复拜访推动率、无进展预警、数据质量）。

## 技术栈

- 前端：Next.js 15 / React 19 / TypeScript（`apps/web`）
- 后端：FastAPI / SQLAlchemy 2 / Alembic（`apps/api`）
- 异步：ARQ + Redis，三条独立队列 `parse / agent / notify`（`apps/worker`）
- 数据库：PostgreSQL 16

版本基线：Node 22（`.nvmrc`）、Python 3.12（`.python-version`）、pnpm 12.26、PostgreSQL 16、Redis 7。

## 本地环境（WSL2 Ubuntu 24.04）

```bash
# 1. 依赖
cd ~/projects/bizflow
python3 -m venv .venv
.venv/bin/pip install -e "apps/api[parser]" -e apps/worker

# 2. 配置
cp .env.example .env      # 按需修改 DATABASE_URL / REDIS_URL

# 3. 建表
cd apps/api && ../../.venv/bin/alembic upgrade head

# 4. 起服务
../../.venv/bin/uvicorn app.main:app --reload --port 8000
```

健康检查：

- `GET /api/health` —— 进程存活，不依赖外部组件
- `GET /api/health/ready` —— 检查 PostgreSQL、Redis、对象存储，任一不可用返回 503

## Docker Compose 交付环境

```bash
cp .env.docker.example .env.docker
# 默认 APP_MODE=FIXTURE，无需 LLM Key、不访问外部模型
docker compose --env-file .env.docker -f infra/docker-compose.yml up --build
```

入口 `http://localhost:8080`，MinIO 控制台 `http://localhost:9001`。包含
web、api、worker-parse、worker-agent、worker-notify、postgres、redis、minio、nginx。

需要真实模型时，在 `.env.docker` 设置 `APP_MODE=LIVE`、`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`。
生产环境必须设置 `APP_ENV=production`、`SESSION_COOKIE_SECURE=true`、随机的
`SESSION_SECRET` / `CSRF_SECRET`，否则 API 启动时拒绝配置。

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

CI 同时运行 `ruff check`、`mypy app`、前端 ESLint、`tsc --noEmit` 和 Next build；
配置见 `.github/workflows/ci.yml`。

## Playwright 主路径

```bash
# 先起 API 与前端，并确保演示数据存在
cd apps/web
pnpm exec playwright install --with-deps chromium   # 首次
pnpm test:e2e
```

Windows/macOS 可直接用本机 Chrome：

```bash
PLAYWRIGHT_CHANNEL=chrome pnpm test:e2e
```

## P6 FIXTURE 演示与重置

```bash
cd apps/api
APP_MODE=FIXTURE ../../.venv/bin/python -m app.scripts.demo_fixture
APP_ENV=demo ../../.venv/bin/python -m app.scripts.reset_demo
```

`demo_fixture` 不访问外部模型，只写 AgentRun/事件/证据，不写商机、任务或 Outbox。
`seed_demo` 会生成 6 个客户、12 条拜访、10 个商机、8 个任务、4 个附件和 3 条人工基线。
完整演示脚本与 DoD 见 `docs/P6_DEMO.md`；3 分 30 秒演示视频在 `docs/demo/bizflow-demo.webm`。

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
