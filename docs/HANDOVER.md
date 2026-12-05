# BizFlow AI · 交接文档

> 撰写时间：2026-12-05
> 交接范围：P0 完成，P1 尚未开始
> 代码仓库：`~/projects/bizflow`（WSL 内），Windows 侧访问 `\\wsl$\Ubuntu-24.04\home\Squidward\projects\bizflow`

---

## 1. 一句话现状

P0 工程骨架已完成并验证：FastAPI 可启动、健康检查连通 PostgreSQL 与 Redis、首版 Alembic migration 已建 14 张表、三条 ARQ 队列各自能消费任务、单元测试通过。**前端依赖尚未安装，P1 业务功能尚未开始。**

---

## 2. 文档与代码在哪

| 内容 | 位置 | 说明 |
|---|---|---|
| 设计基线（必读） | `D:\CodeSpace\BizFlow\BizFlow_AI_开发实施指南_V1.3.docx` | WSL 内为 `/mnt/d/CodeSpace/BizFlow/...`。**V1.3 是唯一有效版本，V1.0/V1.2 作废** |
| 代码仓库 | `~/projects/bizflow` | git 已初始化，首个 commit `65b850e` |
| 本文件 | `docs/HANDOVER.md` | |

读指南的顺序建议：第 5 章（数据模型）→ 第 7 章（Agent 生命周期）→ 第 8 章（幂等与事务）→ 第 12 章（P0-P6 路线）。其余章节在对应阶段再读。

---

## 3. 环境

### 3.1 机器

- Windows 11 专业版（26200），15.8 GB 内存
- WSL2：`WSL 3.0.5.0`，内核 6.18.58.1
- 发行版：**Ubuntu 24.04.3 LTS**，注册名 `Ubuntu-24.04`
- 磁盘：`C:\Users\Administrator\WSL\Ubuntu-24.04\ext4.vhdx`（约 2.1 GB，动态增长）
- `.wslconfig`：`memory=6GB / processors=6 / swap=2GB`

### 3.2 账号

| 项 | 值 |
|---|---|
| Linux 用户 | `Squidward`（默认用户，`NOPASSWD` sudo） |
| 项目目录 | `/home/Squidward/projects/bizflow` |
| PostgreSQL | 角色 `bizflow` / 密码 `bizflow_dev_pw` / 库 `bizflow` |
| 数据库连接 | `postgresql+asyncpg://bizflow:bizflow_dev_pw@127.0.0.1:5432/bizflow` |
| Redis | `redis://127.0.0.1:6379/0` |

`bizflow` 是**项目名 / 数据库角色名**，与 Linux 登录用户无关，不要混淆。

### 3.3 工具链与镜像

```
Python  3.12.3     Node  v22.11.0    npm 10.9.0    pnpm  未安装
PostgreSQL 16.15   Redis 7.0.15      systemd  running
```

apt → `https://mirrors.tuna.tsinghua.edu.cn/ubuntu`（`/etc/apt/sources.list.d/ubuntu.sources`）
pip → `https://pypi.tuna.tsinghua.edu.cn/simple`（`/home/Squidward/.pip/pip.conf`）
npm → `https://registry.npmmirror.com`（仓库内 `.npmrc` 也写了一份）

**网络背景**：`raw.githubusercontent.com` 的 TLS 被阻断（TCP 通、握手被重置），所以 `wsl --install` 用不了，发行版是用清华镜像的 rootfs `wsl --import` 导入的。装任何东西优先走国内镜像。

### 3.4 已安装的 Python 依赖（实测版本，比指南写作时新）

```
fastapi 0.165.1   sqlalchemy 2.1.10   alembic 1.20.1   arq 0.28.0
asyncpg 0.32.0    pydantic 2.14.4     redis 5.3.1      uvicorn 0.55.0
```

⚠️ 指南附录 D 写的「ARQ v0.16 有重大重写」已过期，实际锁定 `arq 0.28`，`Worker(..., burst=True)` 接口实测可用。

---

## 4. 已完成并验证

| 项 | 验证方式 | 结果 |
|---|---|---|
| 仓库骨架 | `find . -type d` | apps/api、apps/worker、apps/web、packages/contracts、infra、fixtures、docs |
| API 存活检查 | `GET /api/health` | `{"status":"ok","service":"bizflow-api","mode":"LIVE"}` |
| API 就绪检查 | `GET /api/health/ready` | `{"status":"ok","checks":{"postgres":"ok","redis":"ok"}}` HTTP 200 |
| 结构化日志 | 观察 stdout | JSON 行，含 `request_id` / `duration_ms` / `status_code` |
| 统一错误信封 | `GET /api/does-not-exist` | `{"error":{"code":"not_found","message":...,"request_id":...}}` |
| 数据库迁移 | `alembic upgrade head` | `Running upgrade -> 0001` |
| 建表结果 | 查 `information_schema` | 14 张业务表 + `alembic_version` |
| 单元测试 | `pytest -q` | `2 passed` |
| 三队列 smoke | `python -m worker.smoke` | parse / agent / notify 全部 `[OK]` |
| Git | `git log --oneline` | `65b850e`，35 个文件 |

14 张表：`users` `user_sessions` `roles` `permissions` `role_permissions` `teams` `customers` `contacts` `visits` `opportunities` `opportunity_stage_events` `opportunity_history` `followup_tasks` `audit_logs`

---

## 5. 代码结构

```
bizflow/
├── apps/api/                      FastAPI 服务（安装为 Python 包 `app`）
│   ├── app/core/config.py         pydantic-settings，自动读取仓库根目录 .env
│   ├── app/core/logging.py        JSON 格式化器 + request_id ContextVar
│   ├── app/core/errors.py         统一错误信封（400/401/403/404/409/422/500）
│   ├── app/core/middleware.py     X-Request-ID 注入、请求耗时日志
│   ├── app/db/session.py          async engine + get_session 依赖
│   ├── app/api/routes/health.py   存活 / 就绪
│   ├── app/main.py                create_app + lifespan
│   ├── alembic/versions/0001_initial.py   首版迁移（手写，非 autogenerate）
│   └── tests/test_health.py
├── apps/worker/                   ARQ Worker（安装为 Python 包 `worker`）
│   ├── worker/settings.py         三个 WorkerSettings（queue 名、并发、超时）
│   ├── worker/jobs.py             parse_ping / agent_ping / notify_ping 占位任务
│   └── worker/smoke.py            P0 验收脚本
├── apps/web/                      Next.js 15（仅脚手架，未装依赖）
│   └── next.config.ts             /api/* 反代到 127.0.0.1:8000 ← 关键
├── packages/contracts/            前后端契约（空）
├── infra/ fixtures/ docs/         （空 / 本文件）
├── .env.example  .env  .npmrc  pnpm-workspace.yaml  package.json  README.md
```

**两个 Python 包的设计**：`apps/api` 提供包 `app`，`apps/worker` 提供包 `worker`，共用同一个 `.venv`。Worker 直接 `from app.core.config import settings` 读同一份配置。安装方式是 `pip install -e apps/api -e apps/worker`。

---

## 6. 已冻结的设计决策（改动前必须记录理由）

来自指南 V1.3 冻结表，加上本次落地时额外确定的部分：

| 主题 | 决策 | 理由 |
|---|---|---|
| 租户 | 单租户，**不加 `tenant_id`**，删除"工作空间切换" | 中途补租户 = 全表迁移 + 所有查询改写 |
| 权限 | RBAC + `team_id` / `owner_user_id`，**不做 customer_grants** | 无表支撑的授权概念会在实现时临时加表 |
| 商机阶段 | 固定 5 个 `stage_code`，DB 层 CHECK 约束，不允许增删改 | 阶段可配会让漏斗口径漂移 |
| 金额 | `amount_mode`（unknown/single/range）三态 + 字段组原子约束 | 见 migration 中 `ck_opportunities_amount_group` |
| 签约时间 | `start/end + precision + anchor_date` 区间，禁止单点 | "明年上半年"必须保留区间语义 |
| 金额/日期来源原文 | 存 `opportunity_field_provenance`，**不放主表** | 多次拜访会互相覆盖，历史不可复现 |
| Agent 生命周期 | LangGraph 跑到 `persist_suggestion` 即 END；**不做 graph resume** | 人工确认是确定性业务操作，不需要 Checkpointer |
| 未通过校验的建议 | **永不写入 `opportunities`**，只存在 `agent_runs.diff_snapshot` | 解决"有金额但币种未知"无法表达的问题 |
| 后台任务 | ARQ + Redis，parse / agent / notify 三队列独立进程 | OCR 是 CPU 密集，不能堵住通知投递 |
| OCR 执行方式 | 必须 `run_in_executor` 或独立进程，**不能直接跑在 asyncio 事件循环里** | 否则整个 worker 卡死 |
| 前端开发期同源 | Next.js `rewrites` 把 `/api/*` 反代到 8000 | 无 Nginx 时保证 Cookie/SSE 同源 |
| 会话 | HttpOnly Cookie + 数据库存 session hash + CSRF Token | SSE 的 EventSource 不能带 Authorization 头 |

---

## 7. 尚未落实的设计债（下一阶段必须处理）

这些是设计评审中确认、但按阶段划分留给后续的问题，**不要忘记**：

1. **P3 必须实现"未校验建议不落 business 表"**。金额组 CHECK 要求 single 模式币种非空，所以"预算 80 万但没说币种"只能停留在 `diff_snapshot` 等人工确认。
2. **P1 的 `PATCH /api/opportunities/{id}` 必须复用 Review 的同一套 domain service**（字段组校验 + version 乐观锁 + provenance + audit），否则手工改金额会绕过全部保护。
3. **P4 幂等实现要捕获 PostgreSQL 23505**：并发同 key 请求会在唯一约束处阻塞后抛错，必须捕获并重查 `response_snapshot`，否则直接 500。
4. **HR 明细视图存在产品矛盾**：V1.3 允许 HR 看"商机编号/负责人/阶段"但禁止客户名称，这样的明细没有业务意义。需要二选一（纯聚合，或允许客户名但禁联系人/金额/原文）。
5. **评测缺"覆盖率下限"**：只有准确率阈值时，全部输出 `unknown` 也能"达标"。需要补一条非 unknown 字段覆盖率 ≥ 60–70%。
6. **`opportunity_history` 用 JSONB 快照后不可按字段 SQL 查询**，按字段统计要在应用层展开，或补冗余标量列。

---

## 8. 下一步：P1 任务清单

目标：**不接任何 LLM，完成业务系统并验证数据隔离。**

按依赖顺序：

1. **SQLAlchemy ORM 模型**（`app/models/`），与 `0001` 迁移一一对应；`env.py` 的 `target_metadata` 改为 `Base.metadata`
2. **登录 / 会话 / CSRF**
   - `POST /api/auth/login` `GET /api/auth/me` `POST /api/auth/logout`
   - 密码用 `argon2` 或 `bcrypt` 哈希；Cookie 存不透明随机 ID，DB 只存 SHA-256
   - 状态变更请求校验 `X-CSRF-Token` + `Origin`
3. **RBAC + 数据范围**（`app/security/`）
   - 角色：`sales` / `sales_manager` / `hr_ops` / `admin`
   - 范围：`own` / `team` / `team_and_children` / `all`
   - 所有查询自动附加范围过滤，**权限在服务端判断，前端隐藏按钮不算控制**
4. **CRUD 接口与页面**：customers / contacts / visits / opportunities / followup_tasks
   - 分页、筛选、排序、乐观锁（`version`）
   - 商机阶段变更必须写 `opportunity_stage_events` + `opportunity_history`
5. **审计**：角色/团队变更、商机敏感字段更新、拜访删除、导出 → `audit_logs`
6. **前端**：`pnpm install` → 登录页、客户列表、拜访录入、商机 Kanban（五阶段）、任务列表

**P1 验收**：用 `sales` / `sales_manager` / `hr_ops` 三个账号登录，验证互相看不到越权数据；不调用任何 LLM 即可完成"建客户 → 建拜访 → 建商机 → 分配任务"。

---

## 9. 常用命令

```bash
# 进入环境
wsl -d Ubuntu-24.04
cd ~/projects/bizflow

# 起后端
cd apps/api && ../../.venv/bin/uvicorn app.main:app --reload --port 8000

# 起三条 worker（各一个终端）
cd apps/worker && ../../.venv/bin/arq worker.settings.ParseWorkerSettings
cd apps/worker && ../../.venv/bin/arq worker.settings.AgentWorkerSettings
cd apps/worker && ../../.venv/bin/arq worker.settings.NotifyWorkerSettings

# 测试 / 迁移 / 队列自检
cd apps/api && ../../.venv/bin/pytest -q
cd apps/api && ../../.venv/bin/alembic upgrade head
cd apps/worker && ../../.venv/bin/python -m worker.smoke

# 健康检查
curl -s http://127.0.0.1:8000/api/health
curl -s http://127.0.0.1:8000/api/health/ready
```

Windows 侧能直接访问的地址：`http://localhost:8000/api/health`（WSL2 自动端口转发）。

---

## 10. 踩过的坑（避免重复踩）

1. **`wsl --install` 不可用**：GitHub 的 TLS 被阻断。改用清华镜像 rootfs + `wsl --import`。
2. **Ubuntu base 镜像没有 `ca-certificates`**：apt 源必须先用 `http://`，装完证书再切 `https://`。
3. **Ubuntu base 镜像没有 `systemd-sysv`**：`/sbin/init` 不存在，`systemd=true` 不生效，`systemctl` 全线报 "System has not been booted with systemd"。装 `systemd-sysv` 才解决。
4. **旧发行版磁盘损坏**：`ubuntu-22.04` 报 `WSL_E_DISK_CORRUPTED`，已注销并删除备份，当前只有 `Ubuntu-24.04`。
5. **CodeBuddy 安全中心黑名单**：`wsl.exe` 曾被程序黑名单拦截，普通审批无效，必须在 设置 → 安全中心 → 命令安全 → 程序黑名单 里移除。
6. **启动时的橙色告警**「检测到 localhost 代理配置，但未镜像到 WSL」：来自 Windows 侧 `HTTP_PROXY=127.0.0.1:7897`。apt/pip/npm 都走国内镜像直连，**可以无视**。
7. **代码绝不能放 `/mnt/d`**：跨文件系统（9P）IO 慢 5–10 倍，`node_modules` 安装会慢到不可用。破坏性操作（rm -rf）在 9P 上也更危险。

---

## 11. 新同学第一天做什么

```bash
wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/projects/bizflow && git log --oneline -1'
```

然后依次确认：

1. `pg_isready` 与 `redis-cli ping` 都正常（否则 `sudo systemctl start postgresql redis-server`）
2. `cd apps/api && ../../.venv/bin/pytest -q` → 2 passed
3. `cd apps/worker && ../../.venv/bin/python -m worker.smoke` → ALL QUEUES OK
4. 起 uvicorn，`curl http://127.0.0.1:8000/api/health/ready` → postgres/redis 都 ok
5. 读 `docs/HANDOVER.md`（本文件）+ 指南 V1.3 第 5、7、8 章
6. 从第 8 节 P1 任务清单第 1 项开始

有任何与前文描述不符的现象，优先怀疑环境而非代码——P0 的每一条都是有实测输出的。
