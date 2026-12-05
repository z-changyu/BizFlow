# BizFlow AI · 交接文档

> 更新时间：2026-12-05
> 交接范围：**P0、P1 已完成；P2 尚未开始**
> 代码仓库：`~/projects/bizflow`（WSL 内），Windows 侧访问 `\\wsl$\Ubuntu-24.04\home\Squidward\projects\bizflow`
> 远程仓库：https://github.com/z-changyu/BizFlow

---

## 1. 一句话现状

P1 已完成：登录 / Cookie 会话 / CSRF、RBAC 与数据范围、客户/联系人/拜访/商机/任务 CRUD、商机领域写入层、拜访软删除、前端工作台与五阶段 Kanban 全部可用。后端 **84 个测试通过**，前端生产构建成功。**P2 附件上传与解析尚未开始。**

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

next 15.5.29   react 19.3.1   tailwindcss 3.4.17
@tanstack/react-query 5.108.4   lucide-react 1.87.0
```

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

### 4.3 迁移链

```
0001  初始 14 张表
0002  opportunity_field_provenance + teams.parent_team_id 索引
0003  visits.deleted_at / deleted_by + 活跃拜访部分索引
```

### 4.4 演示账号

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
│   │   │                            tasks, users, dashboard, health
│   │   ├── core/                    config, logging, errors, middleware
│   │   ├── db/                      base.py（Base + 命名约定）、session.py
│   │   ├── domain/                  amount、close_date、opportunity、enums、errors
│   │   ├── models/                  identity、crm、opportunity、audit
│   │   ├── schemas/                 auth、customer、contact、visit、opportunity、task、user、dashboard
│   │   ├── scripts/seed.py          幂等演示数据
│   │   ├── security/                passwords、sessions、csrf、rbac、scope、principal
│   │   └── services/                access、audit、opportunity_write
│   ├── alembic/versions/            0001 / 0002 / 0003
│   └── tests/                       84 个测试
├── apps/worker/                     ARQ 三队列（P0 占位任务）
├── apps/web/
│   ├── app/
│   │   ├── login/                   登录页
│   │   ├── (app)/                   AuthGuard + AppShell
│   │   │   ├── workbench/           销售/经理工作台 + HR 聚合视图
│   │   │   ├── customers/           列表 + [id] 详情
│   │   │   ├── visits/              拜访列表 + 记录 + 软删
│   │   │   ├── opportunities/       五阶段 Kanban
│   │   │   └── tasks/               任务列表 + 新建/编辑
│   │   ├── globals.css
│   │   └── layout.tsx
│   ├── components/                  ui、app-shell、auth-guard、login-form、forms/*
│   └── lib/                         api、auth、hooks、types、constants、format、datetime
├── packages/contracts/              空（P1 未引入代码生成）
├── infra/ fixtures/ docs/
└── pnpm-workspace.yaml / package.json / .env.example
```

**两个 Python 包**：`apps/api` 提供 `app`，`apps/worker` 提供 `worker`，共用根目录 `.venv`。安装方式 `pip install -e apps/api -e apps/worker`。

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
| Agent 生命周期 | 跑到 `persist_suggestion` 即 END，不做 resume | 人工确认是确定性业务操作 |
| 未通过校验的建议 | 只存在 `agent_runs.diff_snapshot`，不写业务表 | 表达“有金额但币种未知” |
| 后台任务 | ARQ + Redis，parse / agent / notify 三队列 | OCR 不能堵通知 |
| 会话 | HttpOnly Cookie + DB session hash + CSRF | SSE EventSource 不能带 Authorization |
| CSRF | `HMAC(session_token, CSRF_SECRET)`，写请求校验 Header + Origin | 不能只靠 SameSite |
| 前端同源 | Next `rewrites` 把 `/api/*` 反代到 8000 | 无 Nginx 时保证 Cookie/SSE 同源 |
| 拜访删除 | **软删除** `deleted_at` / `deleted_by` | 证据链不能因删除断开 |
| HR 视图 | P1 只返回聚合计数 | 白名单边界先立住，图表留 P5 |
| 前端栈 | Tailwind v3 + TanStack Query + 自定义组件 | v4 与 Next 15 PostCSS 有 ESM 兼容问题 |

---

## 7. 尚未落实的设计债

1. **P3 必须实现“未校验建议不落 business 表”**：金额组 CHECK 要求 single 模式币种非空，所以“预算 80 万但没说币种”只能停留在 `diff_snapshot` 等人工确认。
2. **P4 幂等要捕获 PostgreSQL 23505**：并发同 key 请求会在唯一约束处阻塞后抛错，必须捕获并重查 `response_snapshot`。
3. **HR 明细视图存在产品矛盾**：V1.3 允许 HR 看商机编号/负责人/阶段但禁止客户名称，这样的明细没有业务意义。需要二选一（纯聚合，或允许客户名但禁联系人/金额/原文）。P1 选择了纯聚合。
4. **评测缺“覆盖率下限”**：只有准确率阈值时，全部输出 `unknown` 也能达标。需要补非 unknown 字段覆盖率 ≥ 60–70%。
5. **`opportunity_history` 用 JSONB 快照后不可按字段 SQL 查询**：按字段统计要在应用层展开，或补冗余标量列。
6. **客户/商机删除接口未实现**：拜访已软删；客户/商机仍只能创建和更新。补删除时要决定级联软删规则。
7. **软删拜访的附件**：P2 接入附件后，软删拜访不能物理删除附件和解析文本，否则证据链断裂；需要在 P2 明确附件生命周期。
8. **前端分页**：当前列表统一 `limit=200`，数据量大后需要分页或虚拟滚动。
9. **`packages/contracts` 仍为空**：前后端类型靠手写，接口变动时容易漂移，后续可接 OpenAPI → TypeScript 生成。

---

## 8. 下一步：P2 附件上传与解析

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

---

## 11. 新同学第一天做什么

```bash
wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/projects/bizflow && git log --oneline -1'
```

然后依次确认：

1. `pg_isready` 与 `redis-cli ping` 都正常（否则 `sudo systemctl start postgresql redis-server`）
2. `cd apps/api && ../../.venv/bin/pytest -q` → **84 passed**
3. `cd ~/projects/bizflow && pnpm --filter web build` → 10 个路由构建成功
4. 起后端和前端，浏览器打开 `http://localhost:3000`，用 `sales@bizflow.dev / Sales123!` 登录
5. 读本文件 + 指南 V1.3 第 5、6、7、8 章
6. 从第 8 节 P2 任务清单第 1 项开始

有任何与前文描述不符的现象，优先怀疑环境而非代码——P0/P1 的每一条都是有实测输出的。
