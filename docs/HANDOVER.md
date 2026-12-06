# BizFlow AI · 交接文档

> 更新时间：2026-12-06
> 交接范围：**P0、P1、P2、P3、P4、P5、P6、P7 已完成**
> 代码仓库：`~/projects/bizflow`（WSL 内），Windows 侧访问 `\\wsl$\Ubuntu-24.04\home\Squidward\projects\bizflow`
> 远程仓库：https://github.com/z-changyu/BizFlow

---

## 1. 一句话现状

P6 已完成：CI、Docker Compose（含 MinIO/Nginx）、安全响应头与日志脱敏、Playwright 主路径、FIXTURE 无网络演示、demo 重置脚本与交付文档全部落地。P7 新增拜访效能：拜访关联商机、目的/方式、重复拜访推动率、无进展预警、历史回填、自动跟进、CSV 和数据质量卡；管理后台补用户角色/团队、团队 CRUD 与审计页。后端 **177 个测试通过**，前端 13 个路由构建成功，Playwright 4 条主路径通过。真实 LLM 冒烟 1 次（229 tokens）和真实 OCR 冒烟通过，未写入 AgentRun；累计记录费用仍为 **¥0.0148**。**后续进入真实数据验收与运营迭代。**

---

## 2. 文档与代码在哪

| 内容 | 位置 | 说明 |
|---|---|---|
| 设计基线（必读） | `docs/BizFlow_AI_开发实施指南_V1.3.docx` | **V1.3 是唯一有效版本**；Windows 侧原始副本在 `D:\CodeSpace\BizFlow\` |
| 代码仓库 | `~/projects/bizflow` | Git 已初始化，`main` 跟踪 `origin/main` |
| 本文件 | `docs/HANDOVER.md` | |

读指南顺序建议：第 5 章（数据模型）→ 第 7 章（Agent 生命周期）→ 第 8 章（幂等与事务）→ 第 12 章（P0-P6 路线）。P2 重点读第 6 章（附件解析与证据定位）。

---

## 3. 环境

### 3.1 机器

- Windows 11 专业版（26200），15.8 GB 内存
- WSL2：`WSL 3.0.5.0`，内核 6.18.58.1
- 发行版：**Ubuntu 24.04.3 LTS**，注册名 `Ubuntu-24.04`
- 磁盘：`C:\Users\Administrator\WSL\Ubuntu-24.04\ext4.vhdx`
- `.wslconfig`：`memory=6GB / processors=6 / swap=2GB`

### 3.2 账号与连接

| 项 | 值 |
|---|---|
| Linux 用户 | `Squidward`（默认用户，`NOPASSWD` sudo） |
| 项目目录 | `/home/Squidward/projects/bizflow` |
| PostgreSQL | 角色 `bizflow` / 密码 `bizflow_dev_pw` / 库 `bizflow` |
| 测试库 | `bizflow_test`（pytest 自动建表/回滚） |
| 数据库连接 | `postgresql+asyncpg://bizflow:bizflow_dev_pw@127.0.0.1:5432/bizflow` |
| Redis | `redis://127.0.0.1:6379/0` |

### 3.3 工具链与镜像

```
Python  3.12.3     Node  v22.11.0    npm 10.9.0    pnpm 12.26.0
PostgreSQL 16.15   Redis 7.0.15      systemd running
```

- apt → 清华镜像
- pip → 清华镜像（`~/.pip/pip.conf`）
- npm / pnpm → `https://registry.npmmirror.com`（仓库内 `.npmrc`）

**网络背景**：`raw.githubusercontent.com` TLS 被阻断；GitHub HTTPS 可用但不稳定；SSH 22/443 均超时。从 WSL 推送 GitHub 时使用 Windows 代理：

```bash
HTTPS_PROXY=http://172.31.192.1:7897 HTTP_PROXY=http://172.31.192.1:7897 \
  git -c http.version=HTTP/1.1 push
```

代理地址是 WSL 默认网关，重启后可用 `ip route | awk '/default/ {print $3}'` 重新确认。

### 3.4 已安装依赖（实测）

```
fastapi 0.165.1   sqlalchemy 2.1.10   alembic 1.20.1   arq 0.28.0
asyncpg 0.32.0    pydantic 2.14.4     redis 5.3.1      uvicorn 0.55.0
argon2-cffi 25.1.0  email-validator 2.4.0
langgraph 1.2.25  langchain-core 1.9.1  httpx 0.29.0

next 15.5.29   react 19.3.1   tailwindcss 3.4.17
@tanstack/react-query 5.108.4   lucide-react 1.87.0
```

LLM 配置在仓库根 `.env` 的 `LLM_*` 段，默认指向火山方舟：

```
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
LLM_API_KEY=            # 必填
LLM_MODEL=              # 必填，Ark endpoint id 或模型 id
LLM_SUPPORTS_JSON_SCHEMA=false
LLM_SUPPORTS_JSON_OBJECT=true
# 费用估算：每百万 token 单价，两项都配置后才计算
# LLM_INPUT_PRICE_PER_MILLION=2.0
# LLM_OUTPUT_PRICE_PER_MILLION=8.0
LLM_COST_CURRENCY=CNY
```

没有 key 时用 `LLM_PROVIDER=fake` 或 `FakeProvider` 开发；Agent 测试不访问外网。费用单价必须按火山方舟当前 DeepSeek 价格自行填写，代码不内置价格。

---

## 4. 已完成并验证

### 4.1 P0

| 项 | 验证方式 | 结果 |
|---|---|---|
| 仓库骨架 | `find . -type d` | apps/api、apps/worker、apps/web、packages/contracts、infra、fixtures、docs |
| API 存活/就绪 | `GET /api/health`、`/api/health/ready` | 200，postgres/redis 均 ok |
| 结构化日志 | stdout | JSON 行，含 `request_id` / `duration_ms` |
| 统一错误信封 | 任意 4xx | `{"error":{"code","message","request_id"}}` |
| 初始迁移 | `alembic upgrade head` | 0001 建 14 张表 |
| 三队列 | `python -m worker.smoke` | parse / agent / notify 全部 `[OK]` |

### 4.2 P1

| 项 | 验证方式 | 结果 |
|---|---|---|
| 登录 / 会话 / CSRF | `tests/test_auth.py` | 14 个测试通过；Cookie 存随机 ID，DB 存 SHA-256 |
| RBAC + 数据范围 | `tests/test_rbac.py` | sales own、manager team_and_children、HR 403、admin all |
| 客户/联系人/拜访/商机/任务 CRUD | `tests/test_*_api.py` | 404/409/422、CSRF、跨团队隔离均覆盖 |
| 商机领域写入 | `tests/test_opportunity_write.py` | 金额组/日期组、版本锁、history、stage event、provenance、audit |
| 拜访软删除 | `tests/test_contacts_visits_api.py` | 列表/详情过滤、审计 `visit.delete`、看板计数排除 |
| HR 聚合视图 | `tests/test_users_dashboard_api.py` | 只返回计数，不含客户名称/单笔金额/原文 |
| 前端 | `pnpm --filter web build` | 10 个路由构建成功 |
| 浏览器闭环 | 真实 uvicorn + Next + 浏览器 | 建客户 → 联系人 → 拜访 → 商机 → 金额/阶段 → 任务；经理分配；HR 聚合 |
| 全量测试 | `pytest -q` | **84 passed** |

### 4.3 P2

| 项 | 验证方式 | 结果 |
|---|---|---|
| 附件模型与迁移 | `0004_attachments` | attachments / attachment_pages / attachment_blocks |
| 解析器 | `tests/test_parsers.py` | TXT、DOCX 段落/表格、文本 PDF、加密 PDF、损坏 PDF |
| OCR | 真实图片 + 扫描 PDF | RapidOCR 识别成功；扫描 PDF 标记 pdf_ocr |
| 上传/报告接口 | `tests/test_attachments_api.py` | 上传、列表、详情、报告、重新解析、跨团队隔离 |
| parse-worker | 真实上传 | pending → succeeded，覆盖率 100% |
| 前端 | 浏览器 | 拜访详情上传、轮询状态、展开解析报告 |
| 全量测试 | `pytest -q` | **96 passed** |

### 4.4 P3

| 项 | 验证方式 | 结果 |
|---|---|---|
| Provider | `tests/test_agent_provider.py` | JSON Schema / json_object 降级、非法 JSON、HTTP 错误、缺 key |
| LangGraph | `tests/test_agent_workflow.py` | 10 条合成样例；金额/日期/客户歧义/证据缺失/重试/失败 |
| 零业务写入 | `test_agent_workflow.py` | 每次运行后 `opportunities` / history / provenance / tasks 行数不变 |
| Evidence Locator | `test_full_run_persists_evidence_and_events` | page/paragraph/table_cell/char_range 映射到 page_id/block_id；不可解析不落库 |
| Agent API | `tests/test_agent_runs_api.py` | 启动分析、列表、详情、跨团队 404 |
| agent-worker | `tests/test_agent_worker.py` | 正常完成；Provider 配置失败落 `failed` |
| 迁移 | `0005_agent_runs` + `alembic check` | agent_runs / agent_events / extraction_evidences，无 drift |
| 全量测试 | `pytest -q` | **121 passed** |
| 真实模型 | 火山方舟 `deepseek-v4-1-flash-261017` | **已验证**：单次 AgentRun 2960 输入 / 1112 输出 tokens，¥0.0148（2/8 高峰价） |

### 4.5 P4

| 项 | 验证方式 | 结果 |
|---|---|---|
| Review API | `tests/test_review_api.py` | approve / approve_with_edits / reject / defer、新建商机、任务分配权限 |
| 全局幂等 | `test_approve_is_idempotent_and_writes_everything` | 同 key 同 hash 重放不重复写入；不同 hash 409；失败回滚后同 key 可重试 |
| 真并发幂等 | `tests/test_review_concurrency.py` | 两个独立连接同时提交同 key，只写一次，另一个返回 replay |
| 事务内权限重检 | `test_review_rechecks_*` | VISIT_READ / OPPORTUNITY_WRITE / TASK_WRITE 撤销后 403，且整体回滚 |
| 单事务写入 | `test_approve_is_idempotent_and_writes_everything` | 商机、history、stage event、provenance、tasks、outbox、audit 一次提交 |
| 字段组校验 | `test_approve_blocks_fields_with_validation_errors`、`test_approve_with_edits_rejects_invalid_groups` | 币种/锚点/证据错误阻断；修改后确认的非法金额/日期组 422 |
| 逐字段确认 | 浏览器验收 | 只勾选阶段，金额/时间不勾选则不写入 |
| 任务负责人 | 浏览器验收 + `test_review_rejects_task_assignment_without_permission` | 经理可分配给下属；无 TASK_ASSIGN 返回 403 |
| Outbox | `tests/test_outbox_worker.py`、`tests/test_outbox_api.py` | 成功投递一次、重复消费去重、失败退避、dead-letter 重试 |
| 通知 | `tests/test_review_api.py` | 列表、未读数、标记已读、跨用户隔离 |
| Token/费用 | `tests/test_agent_workflow.py`、`test_agent_run_api_returns_usage_and_cost` | 按 Run 累计 token；按单价计算费用；API 返回 usage/cost |
| 前端 | `pnpm --filter web build` | 13 个路由构建成功，新增 `/agent-runs/[id]`、`/notifications`、`/outbox` |
| 迁移 | `0006` + `0007` + `0008` + `alembic check` | 幂等/Outbox/通知/费用/幂等 TTL，无 drift |
| 全量测试 | `pytest -q` | P4 阶段 **145 passed**；当前全量 **177 passed** |

### 4.6 P5

| 项 | 验证方式 | 结果 |
|---|---|---|
| 经营指标 | `tests/test_dashboard_metrics.py` | 拜访趋势、阶段分布、阶段停留、任务逾期、团队金额聚合 |
| HR 聚合 | 同一测试 | 仅团队/人数/拜访/商机/阶段/任务率；无金额与客户敏感信息 |
| 小样本抑制 | 同一测试 | 团队拜访+商机 < 3 时抑制并计数 |
| 看板前端 | 浏览器验收 | 经理看板渲染金额/趋势/阶段/停留/团队；HR 可录入基线 |
| Fixture 录制 | `tests/test_fixture_replay.py` | 输入、LLM 调用、输出、Diff、事件、证据、版本元数据 |
| Replay | 同一测试 | 不访问外部模型；Diff 可重复；业务表零写入 |
| Gold Dataset | `fixtures/gold_v1/` + `test_gold_eval.py` | 42 条；字段准确率 100%、Evidence 定位率 100%、unknown 覆盖 100% |
| 人工基线 | `test_hr_can_record_baseline_and_business_can_read` | 交接次数、拜访到商机更新时间、HR 周报耗时；HR 写入，业务只读 |
| 迁移 | `0009` + `0010` + `alembic check` | `agent_runs.llm_calls`、`metric_baselines`，无 drift |
| 全量测试 | `pytest -q` | P5 阶段 **153 passed**；当前全量 **177 passed** |

### 4.7 P6

| 项 | 验证方式 | 结果 |
|---|---|---|
| CI | `.github/workflows/ci.yml` | Ruff、Mypy、Pytest、ESLint、TypeScript、Next build |
| 类型检查 | `mypy app`、`tsc --noEmit` | 103 个 Python 文件、前端全部通过 |
| Docker Compose | `infra/docker-compose.yml` | web/api/三 worker/postgres/redis/minio/nginx |
| MinIO | `test_storage_s3.py` | S3 适配、临时物化、删除、健康检查 |
| 安全 | `test_security.py`、`test_attachments_api.py` | 安全响应头、日志脱敏、生产配置校验、上传大小/数量限制 |
| SSE | `test_events_stream_resumes_from_last_event_id` | `Last-Event-ID` 断线续传、keep-alive、完成后关闭 |
| 附件下载 | `test_download_attachment_returns_bytes_and_audits` | 权限校验、原文件下载、`attachment.download` 审计 |
| HR 导出 | `test_hr_can_export_csv_and_audit` | CSV 白名单聚合、`hr.export` 审计 |
| 解析限制 | `test_pdf_page_limit_is_partial` | PDF 页数上限、OCR 页级超时 |
| 删除/取消 | `test_delete_api.py` | 客户级联软删、联系人/商机软删、任务取消、审计 |
| 角色/团队审计 | `test_user_admin.py` | 管理员改角色/团队，`user.role_team.update` 审计，非管理员 403 |
| 前端 SSE | `useAgentRunEvents` | AgentRun 页面订阅 SSE，保留 2 秒轮询兜底 |
| 解析内存 | `test_parse_memory.py` | `PARSE_MAX_MEMORY_MB` + `RLIMIT_AS`，Compose 设 1024MB |
| Gold | `fixtures/gold_v1/` | 42 条，覆盖多商机、客户未匹配、仅联系人、unknown 无值 |
| E2E | `apps/web/e2e/smoke.spec.ts` | 3 条：经理看板、HR 看板/CSV、销售拜访列表 |
| FIXTURE 无网络 | `test_fixture_mode_runs_without_network`、`demo_fixture.py` | 无 LLM Key、无外网可完成 AgentRun |
| 演示数据 | `seed_demo.py`、`reset_demo.py` | 6 客户、12 拜访、10 商机、8 任务、4 附件、3 基线；demo 重置 |
| 演示视频 | `docs/demo/bizflow-demo.webm` | 3 分 30 秒，带字幕，无旁白 |
| 交付文档 | `docs/P6_DEMO.md` | 视频、DoD、Docker 命令 |
| 全量测试 | `pytest -q` | **177 passed** |

### 4.8 P7 拜访效能

目标：把“拜访量”拆成覆盖、重复拜访、已确认进展和无进展预警，避免只按拜访次数评价。

| 项 | 验证方式 | 结果 |
|---|---|---|
| 数据模型 | `0012_visit_effectiveness`、`test_contacts_visits_api.py` | Visit 增加 opportunity_id/purpose/method；创建/编辑校验商机归属 |
| 指标 | `visit_effectiveness.py`、`test_visit_effectiveness.py` | 覆盖率、商机覆盖率、重复拜访组、推动率、无进展、有效拜访率、平均间隔 |
| 进展口径 | `OpportunityStageEvent` + `OpportunityHistory` | 只认已确认阶段/金额/签约时间变化；无 `source_visit_id` 时按时间窗口归因 |
| 权限 | `test_visit_effectiveness.py` | 复用 owner/team scope；HR 只返回团队聚合，隐藏人员/客户明细 |
| UI | `visit-effectiveness-panel.tsx`、`smoke.spec.ts` | KPI、漏斗、人效散点、团队表、重复拜访明细、数据质量卡 |
| 数据治理 | `backfill_visit_links.py`、`test_backfill_visit_links.py` | 仅当客户唯一商机时回填；多商机不猜 |
| 运营闭环 | `create_no_progress_tasks`、`test_visit_effectiveness.py` | 无进展组一键生成跟进任务，幂等去重 |
| 导出 | `/api/dashboard/visit-effectiveness/export` | 重复拜访明细 CSV + 审计 |
| 全量测试 | `pytest -q` | **177 passed** |

已知限制：

- 历史拜访的 `opportunity_id/purpose/method` 为空时，只对“客户唯一商机”做回填；多商机不猜，继续作为数据质量暴露。
- 一次拜访目前只关联一个主商机；多商机场景后续加 `visit_opportunities` 关联表。
- 无进展跟进任务按最近一次拜访生成，默认 3 天到期，仍需人工调整负责人和截止时间。
- 无 `source_visit_id` 的进展按时间窗口归因，严格归因依赖 Review 写入。

### 4.9 管理后台与通知

| 项 | 验证方式 | 结果 |
|---|---|---|
| 用户角色/团队 | `PATCH /api/users/{id}`、`test_user_admin.py` | 管理员修改角色/团队并写 `user.role_team.update` 审计 |
| 团队 CRUD | `teams.py`、`test_admin_api.py` | 列表/新增/更新/删除；有成员或下级团队返回 409 |
| 审计页 | `/api/audit-logs`、`/admin` | 最近 100 条动作、操作者、实体、时间 |
| 通知渠道 | `notify.py` | 站内信 + 可选 Webhook/SMTP；外部失败只记录日志，不回滚站内信 |
| 真实冒烟 | `llm_smoke.py`、`ocr_smoke.py` | LLM 229 tokens；OCR 识别 18 字中文，均通过 |

### 4.10 迁移链

```
0001  初始 14 张表
0002  opportunity_field_provenance + teams.parent_team_id 索引
0003  visits.deleted_at / deleted_by + 活跃拜访部分索引
0004  attachments / attachment_pages / attachment_blocks
0005  agent_runs / agent_events / extraction_evidences
0006  idempotency_records / outbox_events / notifications
0007  agent_runs.llm_usage / llm_cost / llm_cost_currency
0008  idempotency_records.expires_at + 索引
0009  agent_runs.llm_calls
0010  metric_baselines
0011  customers/contacts/opportunities.deleted_at + deleted_by
0012  visits.opportunity_id + purpose + method
```

### 4.11 演示账号

| 账号 | 密码 | 角色 | 团队 |
|---|---|---|---|
| `admin@bizflow.dev` | `Admin123!` | admin | 销售部 |
| `manager@bizflow.dev` | `Manager123!` | sales_manager | 销售部 |
| `sales@bizflow.dev` | `Sales123!` | sales | 华东组 |
| `sales2@bizflow.dev` | `Sales123!` | sales | 华北组 |
| `hr@bizflow.dev` | `Hr123!` | hr_ops | 销售部 |

种子命令幂等，可重复执行：

```bash
cd ~/projects/bizflow/apps/api
../../.venv/bin/python -m app.scripts.seed
```

---

## 5. 代码结构

```
bizflow/
├── apps/api/
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py              get_current_user / require_csrf / require_permission
│   │   │   └── routes/              auth, customers, contacts, visits, opportunities,
│   │   │                            tasks, users, dashboard, health, agent_runs, notifications, outbox
│   │   ├── agent/                   context、prompts、schemas、diff、graph、runner、runs
│   │   ├── core/                    config, logging, errors, middleware
│   │   ├── db/                      base.py（Base + 命名约定）、session.py
│   │   ├── domain/                  amount、close_date、opportunity、enums、errors
│   │   ├── llm/                     base、openai_compatible、fake、factory、pricing、replay
│   │   ├── models/                  identity、crm、opportunity、attachment、agent、review、audit、metrics
│   │   ├── parsers/                 base、text、docx、pdf、image、ocr
│   │   ├── schemas/                 auth、customer、contact、visit、opportunity、task、user、dashboard、attachment、agent、review、notification、outbox
│   │   ├── scripts/                 seed、seed_demo、reset_demo、demo_fixture、build_gold_fixtures、evaluate_gold
│   │   ├── security/                passwords、sessions、csrf、rbac、scope、principal
│   │   └── services/                access、audit、opportunity_write、attachments、storage、review、outbox、dashboard、fixtures
│   ├── alembic/versions/            0001 / 0002 / 0003 / 0004 / 0005 / 0006 / 0007 / 0008 / 0009 / 0010
│   └── tests/                       177 个测试
├── apps/worker/                     ARQ 三队列；parse_attachment / run_agent / deliver_outbox / cleanup_idempotency
├── apps/web/
│   ├── app/
│   │   ├── login/                   登录页
│   │   ├── (app)/                   AuthGuard + AppShell
│   │   │   ├── workbench/           销售/经理 P5 看板 + HR 聚合与基线
│   │   │   ├── customers/           列表 + [id] 详情
│   │   │   ├── visits/              拜访列表 + [id] 附件/解析/AI 分析
│   │   │   ├── agent-runs/[id]/     AI Diff 逐字段审阅
│   │   │   ├── notifications/       站内通知
│   │   │   ├── outbox/              管理员投递队列与 dead-letter 重试
│   │   │   ├── opportunities/       五阶段 Kanban
│   │   │   └── tasks/               任务列表 + 新建/编辑
│   │   ├── globals.css
│   │   └── layout.tsx
│   ├── e2e/                         Playwright 主路径
│   ├── playwright.config.ts
│   ├── components/                  ui、app-shell、auth-guard、login-form、forms/*
│   └── lib/                         api、auth、hooks、types、constants、format、datetime
├── packages/contracts/              空（P1 未引入代码生成）
├── infra/
│   ├── docker/                      backend/web Dockerfile、nginx.conf
│   ├── docker-compose.yml
│   └── docker-compose.fixture.yml
├── .github/workflows/ci.yml
├── fixtures/gold_v1/                Gold Dataset + report
└── docs/                            HANDOVER、P6_DEMO
```

**两个 Python 包**：`apps/api` 提供 `app`，`apps/worker` 提供 `worker`，共用根目录 `.venv`。安装方式 `pip install -e "apps/api[parser]" -e apps/worker`。

---

## 6. 已冻结的设计决策

| 主题 | 决策 | 理由 |
|---|---|---|
| 租户 | 单租户，不加 `tenant_id` | 中途补租户 = 全表迁移 |
| 权限 | RBAC + `team_id` / `owner_user_id`，不做 customer_grants | 无表支撑的授权概念会失控 |
| 商机阶段 | 固定 5 个 `stage_code`，DB CHECK | 阶段可配会让漏斗口径漂移 |
| 金额 | `amount_mode` 三态 + 字段组原子约束 | 见 `ck_opportunities_amount_group` |
| 签约时间 | `start/end + precision + anchor_date` 区间 | 保留“明年上半年”语义 |
| 来源原文 | `opportunity_field_provenance`，不放主表 | 多次拜访不互相覆盖 |
| 商机写入 | 只走 `OpportunityWriteService` | P4 Review 复用同一套规则 |
| Review 幂等 | `idempotency_records` UNIQUE(scope,key) + request_hash | 同 hash 重放，不同 hash 409，副作用只提交一次 |
| 通知 | Review 只写 `outbox_events`；notify-worker 消费后写 `notifications` | 通知失败不回滚业务事务 |
| Agent 生命周期 | 跑到 `persist_suggestion` 即 END，不做 resume | 人工确认是确定性业务操作 |
| 未通过校验的建议 | 只存在 `agent_runs.diff_snapshot`，不写业务表 | 表达“有金额但币种未知” |
| 后台任务 | ARQ + Redis，parse / agent / notify 三队列 | OCR 不能堵通知 |
| 会话 | HttpOnly Cookie + DB session hash + CSRF | SSE EventSource 不能带 Authorization |
| CSRF | `HMAC(session_token, CSRF_SECRET)`，写请求校验 Header + Origin | 不能只靠 SameSite |
| 前端同源 | Next `rewrites` 把 `/api/*` 反代到 8000 | 无 Nginx 时保证 Cookie/SSE 同源 |
| 拜访删除 | **软删除** `deleted_at` / `deleted_by` | 证据链不能因删除断开 |
| 附件存储 | 开发期本地 `uploads/`，DB 只存 object_key | MinIO 留 P6 |
| 解析器 | 按扩展名分流；OCR 依赖独立 parser extra | API 进程不加载 OCR |
| 解析状态 | succeeded / partial / failed；partial 不伪装成成功 | DOCX 内嵌图片只提示不 OCR |
| HR 视图 | P1 只返回聚合计数 | 白名单边界先立住，图表留 P5 |
| 前端栈 | Tailwind v3 + TanStack Query + 自定义组件 | v4 与 Next 15 PostCSS 有 ESM 兼容问题 |

---

## 7. 尚未落实的设计债

1. **P3 已落实“未校验建议不落 business 表”**：金额组 CHECK 要求 single 模式币种非空，所以“预算 80 万但没说币种”只停留在 `diff_snapshot` 等人工确认；`tests/test_agent_workflow.py` 对四张业务表做了行数断言。
2. **P4 幂等已捕获 PostgreSQL 23505**：`tests/test_review_concurrency.py` 用两个独立连接同时提交同 key，验证只写一次、另一个返回 replay。
3. **HR 明细视图存在产品矛盾**：V1.3 允许 HR 看商机编号/负责人/阶段但禁止客户名称，这样的明细没有业务意义。需要二选一（纯聚合，或允许客户名但禁联系人/金额/原文）。P1 选择了纯聚合。
4. **评测缺“覆盖率下限”**：只有准确率阈值时，全部输出 `unknown` 也能达标。需要补非 unknown 字段覆盖率 ≥ 60–70%。
5. **`opportunity_history` 用 JSONB 快照后不可按字段 SQL 查询**：按字段统计要在应用层展开，或补冗余标量列。
6. **删除没有回收站**：客户/联系人/商机已软删，任务用取消；仍缺恢复、彻底删除和保留期策略。
7. **软删拜访的附件**：P2 已确认不物理删除附件和解析文本；附件查询通过 visit 的 `deleted_at` 过滤，磁盘文件保留。后续需要补附件清理/归档策略。
8. **前端分页**：当前列表统一 `limit=200`，数据量大后需要分页或虚拟滚动。
9. **`packages/contracts` 仍为空**：前后端类型靠手写，接口变动时容易漂移，后续可接 OpenAPI → TypeScript 生成。
10. **Agent 事件逐条 commit**：`graph.py` 每个节点 `_emit` 都提交；后续节点失败时已提交事件无法随 `rollback` 撤销。后续应改为单事务事件表或补偿事件。
11. **SSE 仍每秒轮询 DB**：`Last-Event-ID` 补拉已实现，但不是数据库推送；事件逐节点 commit，失败时不能整体回滚。
12. **analyze 入队失败静默**：`enqueue_agent_run` 返回 `False` 时接口仍返回 201，run 会停在 `queued`；需要失败状态或 503。
13. **`load_principal` 重建权限**：使用用户当前角色与 `VISIT_READ` 权限，未使用 `scope_snapshot`；角色变更会影响历史 run 的权限判断。
14. **`image_bbox` locator 未实现**：DB CHECK 允许，但解析器没有保存 OCR 框；DOCX 内嵌图片仍只提示不 OCR。
15. **`idempotency_records` 已加 TTL**：`expires_at` + notify-worker 每日 03:00 清理；仍缺少按 scope 的归档策略。
16. **通知渠道仍有限**：站内信 + 可选 Webhook/SMTP 已接入，但没有企业微信/钉钉/飞书，也没有投递失败告警。
17. **Outbox 即时性依赖入队**：Review 提交后会尝试 enqueue notify 任务；Redis 不可用时只能等每分钟 cron，延迟最高约 1 分钟。
18. **已处理的 AgentRun 不能重新打开**：拒绝/暂缓后只能重新发起分析；需要补“撤销审阅”或新 Run 关联策略。
19. **费用单价需手工配置**：代码不内置火山方舟价格；未配置两项单价时只记录 token，不计算金额。
20. **缓存 token 未单独计价**：`cached_tokens` 已记录，但费用仍按普通输入 token 计算；如果 Ark 对缓存命中给折扣，需要补缓存单价。
21. **没有跨 Run 费用汇总**：P5 看板已聚合商机金额，但 LLM 费用仍只按 AgentRun 记录，未按用户/团队/时间窗聚合，也无预算告警。
22. **看板团队聚合是 N+1 查询**：每个团队分别查成员/拜访/商机/金额/逾期；团队数量大时需要改成一次 group by。
23. **阶段停留的当前阶段用 `now()`**：同一指标随时间变化，历史快照不可复现；需要把指标计算时间固定到查询参数。
24. **Gold Dataset 是模板生成**：42 条覆盖规则与字段，但不是真实业务样本；P6 需要替换/补充真实脱敏数据。
25. **Replay 依赖当前数据库上下文**：fixture 只记录 Agent 输入/输出，不包含客户、附件页、商机的完整快照；数据变化后回放 Diff 可能漂移。
26. **人工基线采集粒度不足**：`sample_size` 默认 1，没有采集周期、口径和团队字段；需要补结构化采集表单。
27. **HR 小样本阈值硬编码 3**：`SUPPRESS_MIN_EVENTS = 3`，不同业务规模需要配置化。
28. **Docker Compose 未在本机实际启动**：当前 WSL 没有 Docker；按用户要求不实际执行，只做 YAML 解析、构建路径与代码路径测试。
29. **MinIO 只做了 Fake 客户端测试**：真实 MinIO 的桶策略、网络超时、并发上传需在交付环境验证。
30. **生产 TLS/备份/告警未实现**：Compose 提供 HTTP + Nginx，生产需在外层 TLS 终止、备份 PostgreSQL/MinIO、接入告警。
31. **CI 已连续通过 GitHub Actions**：最近 P6/P7 提交均为 success；仍需补前端 E2E 到 CI。

---

## 8. P6 已完成与后续运营

### P6 已完成

目标已达成：CI、Docker Compose、安全加固、Playwright 主路径、FIXTURE 无网络演示和交付文档均已落地。

- CI：Ruff、Mypy、Pytest、ESLint、TypeScript、Next build；不跑 Docker/Playwright。
- 部署：`infra/docker-compose.yml` 包含 web、api、worker-parse、worker-agent、worker-notify、postgres、redis、minio、nginx；`infra/docker-compose.fixture.yml` 切换无网络模式。
- 存储：本地文件系统与 MinIO/S3 双模式；解析时临时物化对象。
- 安全：安全响应头、日志脱敏、生产配置校验、上传前置大小限制、CSRF/权限/幂等/并发/通知失败测试。
- 删除：客户/联系人/商机软删除 + 任务取消 + 删除审计；客户删除级联隐藏联系人、拜访、商机和任务。
- 角色/团队：管理员 `PATCH /api/users/{id}` 更新角色/团队并写 `user.role_team.update` 审计。
- SSE：服务端 `Last-Event-ID` 续传 + 15 秒 keep-alive；前端 `useAgentRunEvents` 订阅，轮询兜底。
- 附件：原文件下载与 `attachment.download` 审计；HR CSV 导出与 `hr.export` 审计。
- 解析：PDF 页数上限、OCR 页级超时、`PARSE_MAX_MEMORY_MB` + `RLIMIT_AS`、`image_bbox` 证据校验。
- Gold：42 条，覆盖多商机、客户未匹配、仅联系人、unknown 无值等边界。
- 演示数据：6 客户、12 拜访、10 商机（五阶段/单值/区间/unknown）、8 任务、4 附件、3 人工基线。
- 视频：`docs/demo/bizflow-demo.webm`，3 分 30 秒带字幕演示。

### 后续运营迭代

1. 用真实脱敏业务数据补足/替换 30—50 条 Gold Dataset，并报告样本量与失败案例。
2. 录制 3—5 分钟人工演示视频。
3. 看板团队聚合从 N+1 改为 group by；阶段停留固定计算时间。
4. 生产 HTTPS/TLS、备份恢复、告警与 LLM 预算限制。
5. 真实用户验收、回滚演练与运营指标复盘。

### P2 任务清单（已完成，保留作记录）

目标：**建立 AttachmentService、解析器分流和统一 ParseReport，不接 LLM。**

按依赖顺序：

1. **附件模型与迁移 0004**
   - `attachments`：visit_id、object_key、filename、mime_type、file_size、content_hash、parse_status、parser_type、parse_report_json
   - `attachment_pages`：PDF/图片页级文本，UNIQUE(attachment_id, page_no)
   - `attachment_blocks`：DOCX 段落/表格单元，block_no、paragraph_index、table_index、row_index、column_index
   - `extraction_evidences` 可留到 P3，但 locator 协议现在冻结
2. **AttachmentService 与存储**
   - 开发期本地受控存储（`OBJECT_STORAGE_ROOT`），DB 只存 `object_key`
   - 文件大小、类型、页数、超时、并发限制
   - 上传接口：`POST /api/visits/{id}/attachments`
3. **Parser Protocol 与分流**
   - 文本 PDF：pypdf 按页提取
   - 扫描 PDF：PyMuPDF 渲染 + RapidOCR
   - DOCX：python-docx 提取段落/表格，检测内嵌图片
   - PNG/JPG：RapidOCR
   - TXT/MD：UTF-8 读取
   - OCR 依赖放 parser 可选依赖组，不要装进 API 进程
4. **ParseReport 与状态**
   - `succeeded / partial / failed`，partial 必须让用户确认风险后才能启动 Agent
   - 报告至少含 parser_type/version、总页数、已解析页数、OCR 页数、低文本页、失败页、错误码、覆盖率
5. **parse-worker**
   - 独立队列，`run_in_executor` 或独立进程执行 OCR
   - 重试与失败回退
6. **前端**
   - 拜访详情/录入页上传附件、展示解析状态与报告
   - partial/failed 明确提示，不静默通过

**P2 验收**：准备文本 PDF、扫描 PDF、DOCX 表格、DOCX 内嵌图片、纯图片、加密/损坏文件六类材料，每种都产生可解释状态和可追溯解析报告。

---

## 9. 常用命令

```bash
# 进入环境
wsl -d Ubuntu-24.04
cd ~/projects/bizflow

# 数据库
cd apps/api
../../.venv/bin/alembic upgrade head
../../.venv/bin/python -m app.scripts.seed

# 后端
cd ~/projects/bizflow/apps/api
../../.venv/bin/uvicorn app.main:app --reload --port 8000

# 三条 worker（各一个终端）
cd apps/worker
../../.venv/bin/arq worker.settings.ParseWorkerSettings
../../.venv/bin/arq worker.settings.AgentWorkerSettings
../../.venv/bin/arq worker.settings.NotifyWorkerSettings

# OCR 依赖（首次）
sudo apt-get install -y libgl1 libglib2.0-0
.venv/bin/pip install -e 'apps/api[parser]'

# 附件存储：本地开发写入仓库根目录 uploads/，DB 只存 object_key

# 前端开发
cd ~/projects/bizflow
pnpm --filter web dev

# 前端生产构建
pnpm --filter web build
pnpm --filter web start

# 测试
cd apps/api && ../../.venv/bin/pytest -q
cd ~/projects/bizflow && pnpm --filter web build

# 健康检查
curl -s http://127.0.0.1:8000/api/health
curl -s http://127.0.0.1:8000/api/health/ready
```

Windows 侧可直接访问 `http://localhost:8000` 和 `http://localhost:3000`（WSL2 自动端口转发）。

---

## 10. 踩过的坑

1. **`wsl --install` 不可用**：GitHub TLS 被阻断，改用清华镜像 rootfs + `wsl --import`。
2. **Ubuntu base 镜像没有 `ca-certificates`**：apt 源先用 `http://`，装完证书再切 `https://`。
3. **Ubuntu base 镜像没有 `systemd-sysv`**：`/sbin/init` 不存在，`systemd=true` 不生效；装 `systemd-sysv` 才解决。
4. **CodeBuddy 安全中心黑名单**：`wsl.exe` 曾被程序黑名单拦截，需在 设置 → 安全中心 → 命令安全 → 程序黑名单 移除。
5. **代理告警**：Windows `HTTP_PROXY=127.0.0.1:...` 未镜像到 WSL，apt/pip/npm 走国内镜像直连，可无视。
6. **代码不能放 `/mnt/d`**：9P IO 慢 5–10 倍，`node_modules` 会慢到不可用。
7. **`.gitignore` 的 `models/` 会误伤 `apps/api/app/models/`**：已改为 `/models/`，只忽略根目录运行时模型。
8. **corepack 0.29.4 签名密钥过期**：`corepack enable` 报 `Cannot find matching keyid`；改用 `npm install -g pnpm --registry=https://registry.npmmirror.com`。
9. **Tailwind v4 + Next 15 PostCSS 的 ESM 错误**：`@tailwindcss/node` 里 `require()` 了 ESM 的 `magic-string`；降到 Tailwind 3.4.17 + autoprefixer。
10. **写接口必须带 CSRF**：前端 `apiFetch` 会自动加 `X-CSRF-Token`；curl 调试时需要先从 login/me 响应里拿 token。
11. **`next start` 前必须先 `next build`**：否则报找不到生产构建；开发用 `next dev`。
12. **GitHub 推送**：SSH 22/443 超时，改用 HTTPS + gh 设备码登录；推送时走 Windows 代理并加 `http.version=HTTP/1.1`。
13. **RapidOCR / OpenCV 缺 libGL**：`ImportError: libGL.so.1`；装 `libgl1 libglib2.0-0`。
14. **附件上传是 multipart**：`apiFetch` 不能给 FormData 设置 JSON Content-Type，已做 FormData 判断。
15. **parse-worker 必须单独启动**：上传只入队；worker 不跑时状态会停在 pending。
16. **agent-worker 也必须单独启动**：`analyze` 只入队；worker 不跑时 run 会停在 queued。
17. **Windows 侧不能直接跑 WSL 的 venv**：`../../.venv/bin/ruff` 会报 `Exec format error`；用 `wsl.exe -d Ubuntu-24.04 -- bash -lc '...'`。
18. **火山方舟的 `response_format` 能力因模型而异**：已实现 `json_schema → json_object → 无 response_format` 三级降级，提示词里始终内嵌完整 Schema。
19. **Review 事务内不能调用外部服务**：通知只写 Outbox；notify-worker 失败不会回滚商机更新。
20. **`Idempotency-Key` 由客户端生成**：前端按请求 payload 绑定 key；同 payload 重试复用 key，payload 变化自动换新 key。
21. **Review 失败要整体回滚**：包括 `idempotency_records`；否则同 key 会被“处理中”卡住。`test_version_conflict_rolls_back_and_allows_retry` 覆盖了这条。
22. **路由权限依赖不等于事务内权限**：ReviewService 会重新读取 `VISIT_READ` / `OPPORTUNITY_WRITE` / `TASK_WRITE` 的最新 scope；只靠 `Depends` 会在权限撤销后留下竞态。
23. **真并发幂等测试不能用单事务 fixture**：必须用 `db_engine` 开两个独立 `AsyncSession` 并真实 commit；`tests/test_review_concurrency.py` 是范例。
24. **浏览器验收用本机 Chrome**：`npx playwright install chromium` 被网络阻断时，用 `chromium.launch({ channel: "chrome" })`；关键控件加 `data-testid`，避免 PowerShell 管道破坏中文选择器。
25. **看板金额用区间中点**：range 金额按 `(min+max)/2` 聚合，不是合同额；`amount_known_count` / `amount_unknown_count` 必须一起展示。
26. **HR 接口不能复用业务指标**：`/dashboard/metrics` 需要 `OPPORTUNITY_READ`，HR 只有 `DASHBOARD_READ`，因此天然 403；不要给 HR 开业务指标权限。
27. **Gold 评测要统计总量而不是字典 key**：同一字段 key 在多个 case 中重复，按 key 去重会把 30 条误算成 5 条；`evaluate_gold` 用计数器累计。
28. **Replay 不是“重新调用模型”**：`ReplayProvider` 只返回 fixture 的 `raw_output`，不写 opportunities/history/tasks/outbox；测试对业务表做行数断言。
29. **Playwright 需要系统库**：WSL 首次运行若报 `libnspr4.so`，执行 `pnpm --filter web exec playwright install-deps chromium`；Chromium 下载慢时用 `PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright`。
30. **Docker 不在当前 WSL**：P6 的 Compose 只做了 YAML 解析；不要在没有 Docker 的环境声称容器已启动。
31. **Compose 的 `$$` 与锚点**：API command 里的 shell 变量写成 `$${SEED_DEMO}`，否则 Compose 会在宿主侧插值；`x-backend-env` 锚点合并到 `environment`。
32. **MinIO 解析要物化临时文件**：`materialized_object` 下载后必须在 `finally` 删除；不要把 MinIO 对象当本地路径传给 parser。
33. **生产配置校验会拒绝启动**：`APP_ENV=production` 时默认 `SESSION_SECRET`/`CSRF_SECRET` 或 `SESSION_COOKIE_SECURE=false` 会直接报错，这是有意的安全边界。

---

## 11. 新同学第一天做什么

```bash
wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/projects/bizflow && git log --oneline -1'
```

然后依次确认：

1. `pg_isready` 与 `redis-cli ping` 都正常（否则 `sudo systemctl start postgresql redis-server`）
2. `cd apps/api && ../../.venv/bin/pytest -q` → **177 passed**
3. `cd ~/projects/bizflow && pnpm --filter web build` → 13 个路由构建成功
4. `cd apps/api && ../../.venv/bin/python -m app.scripts.evaluate_gold` → 42 cases，100% / 100% / 100%
5. `cd apps/web && pnpm test:e2e` → 3 条主路径通过（首次需 `playwright install --with-deps chromium`）
6. `cd apps/web && pnpm demo:video` → 重新录制 3 分 30 秒演示视频
7. `cd apps/api && APP_MODE=FIXTURE ../../.venv/bin/python -m app.scripts.demo_fixture` → 无外网 AgentRun 完成
8. `docker compose --env-file .env.docker -f infra/docker-compose.yml up --build` → 打开 `http://localhost:8080`
9. 读本文件、`docs/P6_DEMO.md` + 指南 V1.3 第 5、6、7、8 章
10. 进入第 8 节“后续运营迭代”第 1 项

有任何与前文描述不符的现象，优先怀疑环境而非代码——P0—P6 的每一条都是有实测输出的。
