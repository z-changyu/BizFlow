# P6 演示、验收与上线检查

## 1. 演示账号与数据

| 角色 | 邮箱 | 密码 | 视图 |
|---|---|---|---|
| 商务人员 | `sales@bizflow.dev` | `Sales123!` | 本人客户、拜访、商机、任务 |
| 商务负责人 | `manager@bizflow.dev` | `Manager123!` | 本团队及下级团队 |
| HR / 商务运营 | `hr@bizflow.dev` | `Hr123!` | 白名单聚合与人工基线 |
| 管理员 | `admin@bizflow.dev` | `Admin123!` | 全量数据、投递队列 |

合成数据：

```bash
cd apps/api
APP_ENV=demo ../../.venv/bin/python -m app.scripts.reset_demo
```

`reset_demo` 会重建本地 schema，创建角色、团队、用户、客户，并生成：
6 个客户、12 条拜访（跨 90 天、含 completed/planned/cancelled）、10 个商机
（覆盖五阶段、single/range/unknown、won/lost/on_hold）、8 个任务（含逾期与已完成）、
4 个已解析文本附件、3 条人工基线，以及一条 `P6 FIXTURE 演示` 拜访。
禁止在 `APP_ENV=production` 运行。

## 2. Docker Compose

```bash
cp .env.docker.example .env.docker
docker compose --env-file .env.docker -f infra/docker-compose.yml up --build
```

- 前端入口：`http://localhost:8080`
- API：`http://localhost:8000/api/health`
- MinIO 控制台：`http://localhost:9001`
- 默认 `APP_MODE=FIXTURE`，无 LLM Key、无外网也能演示。
- 包含：web、api、worker-parse、worker-agent、worker-notify、postgres、redis、minio、nginx。

生产前必须修改：

```dotenv
APP_ENV=production
APP_MODE=LIVE
SESSION_COOKIE_SECURE=true
SESSION_SECRET=<random>
CSRF_SECRET=<random>
POSTGRES_PASSWORD=<random>
MINIO_ROOT_PASSWORD=<random>
```

## 3. FIXTURE 无网络演示

```bash
cd apps/api
APP_MODE=FIXTURE ../../.venv/bin/python -m app.scripts.demo_fixture
```

预期：创建 demo visit、AgentRun 完成、输出 3 个字段、`llm_cost` 为空。
`ReplayProvider` 只读取 `fixtures/visit_basic_v1.json`，不会请求模型。

也可以在 Docker 中：

```bash
docker compose --env-file .env.docker \
  -f infra/docker-compose.yml \
  -f infra/docker-compose.fixture.yml up --build
```

## 4. 3—5 分钟视频脚本

1. **0:00—0:30 开场**
   - 说明问题：拜访纪要散落、重复录入、商机口径不一致。
   - 展示 `http://localhost:8080` 登录页与三类角色。
2. **0:30—1:30 商务录入**
   - `sales@bizflow.dev` 登录。
   - 打开客户/拜访，展示拜访纪要、附件与解析状态。
   - 上传一条文本或 PDF 纪要，说明解析队列。
3. **1:30—2:30 AI 建议**
   - 点击“启动 AI 分析”（FIXTURE 模式也可）。
   - 展示 SSE 进度、字段原值/建议值/证据/校验提示。
   - 强调 AI 只写 AgentRun 与 Diff，不直接写商机。
4. **2:30—3:30 人工确认**
   - 只勾选阶段，取消金额/时间，或修改金额后确认。
   - 添加跟进任务并选择负责人。
   - 展示商机版本、阶段事件、字段来源、通知。
5. **3:30—4:30 管理视图**
   - `manager@bizflow.dev` 展示拜访趋势、阶段分布、阶段停留、团队金额。
   - `hr@bizflow.dev` 展示团队聚合、小样本抑制、录入人工基线。
6. **4:30—5:00 可靠性与交付**
   - 展示 `/outbox` dead-letter 重试。
   - 说明 `pytest`、Playwright、CI、Docker Compose、FIXTURE 回放和 42 条 Gold Dataset。

视频已录制为带字幕的 3 分 30 秒屏幕演示：`docs/demo/bizflow-demo.webm`。
重新录制：

```bash
cd apps/web
PLAYWRIGHT_CHANNEL=chrome pnpm demo:video
```

录制配置在 `apps/web/playwright.demo.config.ts`，场景脚本在 `apps/web/e2e/demo-video.spec.ts`。
视频无旁白，关键步骤以屏幕字幕说明；如需旁白，按上面的脚本人工配音录制。

## 5. P6 Definition of Done

- [x] 后端 Pytest 单元/API 集成测试覆盖权限、CSRF、上传限制、幂等、并发、通知失败、Replay。
- [x] CI 运行 Ruff、Mypy、Pytest、ESLint、TypeScript、Next build。
- [x] Docker Compose 包含 web/api/三 worker/postgres/redis/minio/nginx。
- [x] 对象存储支持 MinIO/S3，本地开发仍可用文件系统。
- [x] 安全响应头、日志脱敏、生产配置校验、上传前置大小限制。
- [x] Playwright 主路径：经理看板、HR 看板/基线表单、销售拜访列表。
- [x] 演示账号、合成数据、demo 重置、Fixture 录制/回放。
- [x] FIXTURE 模式无 LLM Key、无外网可运行。
- [x] 3—5 分钟视频已录制（3 分 30 秒，带字幕，无旁白）。
- [ ] 真实业务脱敏 Gold Dataset 与人工配音视频（上线前由项目负责人完成）。
