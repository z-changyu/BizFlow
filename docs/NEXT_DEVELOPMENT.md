# WSL 开发环境与后续开发计划

> 适用范围：`BizFlow AI`（`z-changyu/BizFlow`，分支 `main` @ `ac0253c`）
> 建立时间：2026-12-09
> 唯一工作区：**WSL Ubuntu-22.04**（Windows 侧 `C:\Users\IT\bizFlow` 已降级为副本，不要再在 Windows 侧改代码）

---

## 1. WSL 环境速查

### 1.1 路径

| 用途 | 路径 |
|---|---|
| 仓库根目录 | `/root/projects/bizflow` |
| 后端 | `/root/projects/bizflow/apps/api` |
| 前端 | `/root/projects/bizflow/apps/web` |
| Worker | `/root/projects/bizflow/apps/worker` |
| Python 虚拟环境 | `/root/projects/bizflow/.venv` |
| 环境变量 | `/root/projects/bizflow/.env`（由 `.env.example` 生成） |
| 从 Windows 访问 | `\\wsl$\Ubuntu-22.04\root\projects\bizflow` |
| VS Code 打开 | 在 WSL 终端执行 `code /root/projects/bizflow`（Remote - WSL） |

### 1.2 工具链（已安装）

| 组件 | 版本 | 备注 |
|---|---|---|
| Python | 3.12.16 | 系统自带 3.10 不满足 `requires-python>=3.12`，用 deadsnakes PPA 装的 3.12 |
| Node | v22.23.5 | 官方 tarball 解压到 `/usr/local`，与 `.nvmrc`（22）一致 |
| npm / pnpm | 10.9.9 / 12.28.0 | 前端必须用 pnpm（`pnpm-lock.yaml` + `pnpm-workspace.yaml`） |
| Docker | 20.10.9 | 引擎版本较旧；**`docker compose` v2 插件已安装（v5.8.1）**，与该引擎可正常配合 |

### 1.3 本地数据库（容器运行中）

| 容器 | 镜像 | 端口 | 凭据 |
|---|---|---|---|
| `bizflow-postgres` | `postgres:16-alpine` | 5432 | 用户 `bizflow` / 密码 `bizflow_dev_pw`；库 `bizflow`（开发）与 `bizflow_test`（测试） |
| `bizflow-redis` | `redis:7` | 6379 | 无密码 |

两个容器都带 `--restart unless-stopped`，并挂载**命名卷** `bizflow-pgdata` / `bizflow-redisdata`
（数据持久化，`docker rm` 后重建不丢数据）。启动命令（**`--security-opt seccomp=unconfined` 不能省**）：

```bash
docker run -d --name bizflow-postgres --restart unless-stopped \
  --security-opt seccomp=unconfined \
  -e POSTGRES_USER=bizflow -e POSTGRES_PASSWORD=bizflow_dev_pw -e POSTGRES_DB=bizflow \
  -v bizflow-pgdata:/var/lib/postgresql/data \
  -p 5432:5432 postgres:16-alpine

docker run -d --name bizflow-redis --restart unless-stopped \
  --security-opt seccomp=unconfined \
  -v bizflow-redisdata:/data \
  -p 6379:6379 redis:7

# 首次需要建测试库
docker exec bizflow-postgres psql -U bizflow -d bizflow -c "CREATE DATABASE bizflow_test OWNER bizflow;"
```

> 命名卷与 compose 用的 `bizflow_pgdata`（下划线）互不冲突；compose 栈请用 `docker compose` 起，
> 本地开发依赖用上面的 `docker run` 起，两者不要同时占用 5432/6379。

### 1.4 常用命令

```bash
cd /root/projects/bizflow

# 后端开发服务
cd apps/api && ../../.venv/bin/uvicorn app.main:app --reload --port 8000

# 前端开发服务（/api/* 由 next.config.ts 反代到 127.0.0.1:8000）
cd /root/projects/bizflow && pnpm --filter web dev

# 三个 worker（可选）
cd apps/worker && ../../.venv/bin/arq worker.settings.ParseWorkerSettings
cd apps/worker && ../../.venv/bin/arq worker.settings.AgentWorkerSettings
cd apps/worker && ../../.venv/bin/arq worker.settings.NotifyWorkerSettings

# 数据库迁移
cd apps/api && ../../.venv/bin/alembic upgrade head

# 后端测试 / 静态检查
cd apps/api && ../../.venv/bin/pytest -q
cd apps/api && ../../.venv/bin/ruff check app tests && ../../.venv/bin/mypy app

# 前端检查
cd /root/projects/bizflow && pnpm --filter web exec tsc --noEmit && pnpm --filter web lint

# Playwright 主路径（需先起 API 与前端，且有演示数据）
cd apps/web && pnpm exec playwright install --with-deps chromium   # 首次
cd apps/web && pnpm test:e2e

# 停 / 删数据库容器
docker stop bizflow-postgres bizflow-redis
docker rm -f bizflow-postgres bizflow-redis     # 数据在命名卷里，删容器不丢数据

# 完整 compose 栈（本机必须先手工预构建镜像，原因见 §1.5 第 1 条：
# 守护进程拒绝 docker build --security-opt，compose build 也没有该参数）
cd /root/projects/bizflow
# 方案 A：换一台 Docker 较新的机器，直接一条命令
#   docker compose --env-file .env.docker -f infra/docker-compose.yml up --build -d
# 方案 B（本机）：在 seccomp=unconfined 的容器里装依赖再 commit 成 compose 期望的 tag
#   backend: python:3.12-slim 容器内 apt-get install build-essential libgl1 libglib2.0-0 \
#            libgomp1 libsm6 libxext6 libxrender1 → docker cp apps/api apps/worker fixtures 到 /app
#            → pip install -e "/app/api[parser]" -e /app/worker → docker commit 成 bizflow-backend:latest
#   web:     node:22-bookworm-slim 容器内 npm i -g pnpm@12.26.0 → 拷 manifests 后 pnpm install
#            → 拷 apps/web 源码（用 tar 排除 node_modules/.next）→ pnpm --filter web build
#            → docker commit 成 bizflow-web:latest
docker compose --env-file .env.docker -f infra/docker-compose.yml up -d
docker compose --env-file .env.docker -f infra/docker-compose.yml ps
```

### 1.5 已踩过的坑（务必先看）

1. **seccomp**：本机 Docker 20.10.9 + WSL 内核下，默认 seccomp 会让 **Debian/glibc 版镜像**失败：
   - `postgres:16`：`initdb` 报 `popen failure: Operation not permitted` →
     `program "postgres" is needed by initdb but was not found`
   - `redis:7`：`Can't initialize Background Jobs. Error message: Operation not permitted`
   - **构建期同样中招**：`python:3.12-slim` 里 `apt-get install` 报
     `dpkg-deb --control subprocess returned error exit status 2`，
     `apt-get update` 还会报 `Problem executing scripts APT::Update::Post-Invoke`
   
   **alpine（musl）版实测不需要**该参数：`postgres:16-alpine`、`redis:7-alpine` 在默认 seccomp 下
   都能正常 initdb / 启动。但 `infra/docker-compose.yml` 仍统一加了 `seccomp=unconfined`
   （换镜像或换宿主机内核时更稳），已实测加参数后两种镜像都正常。
   构建期只能靠 `docker build --security-opt seccomp=unconfined`（compose build 没有该参数）。
2. **容器未挂卷**（已解决）：现在用命名卷 `bizflow-pgdata` / `bizflow-redisdata`，
   `docker rm` 后重建数据仍在（已实测：删除容器再 `docker run` 回来，`metric_targets` 仍有数据）。
   注意 `docker volume rm` 才是真的删数据。
3. **Git 行尾/权限**：从 Windows 复制过来的工作区是 CRLF + `0777`，会让 Git 误报几百个文件被修改。
   已在 WSL 仓库设置 `core.autocrlf=input`、`core.eol=lf`、`core.filemode=false`，工作区已规范为 LF。
   **不要再从 Windows 侧反向同步**，否则会重新引入这个问题。
4. **Python 版本**：不要用系统 `python3`（3.10）建 venv，必须 `python3.12 -m venv .venv`。
5. **Docker Hub 偶发 EOF**：拉镜像失败时重试，或用镜像源 `docker.1ms.run/library/<image>` 后 `docker tag` 回原名。
   本轮 minio 两个镜像重试 5—7 次后拉取成功；`python:3.12-slim` / `node:22-bookworm-slim`
   也需要重试才能拉到。
6. **Git Bash 路径转换**：从 Windows 侧调 `wsl.exe ... bash /path/script.sh` 时，
   Git Bash 会把 `/path` 改写成 `C:/Program Files/Git/path`，需加 `MSYS_NO_PATHCONV=1`。
7. **API 错误体是信封结构**：`HTTPException` 会变成 `{"error": {"code", "message", "request_id"}}`，
   断言里要读 `body["error"]["message"]`，不是 `body["detail"]`。

---

## 2. 当前代码状态

### 2.1 未提交改动

已修改 16 个：

```
.gitignore                                          # 新增忽略 .env.docker
apps/api/app/api/routes/dashboard.py
apps/api/app/models/__init__.py
apps/api/app/models/metrics.py
apps/api/app/schemas/dashboard.py
apps/api/app/security/rbac.py
apps/api/app/services/dashboard.py
apps/api/app/services/visit_effectiveness.py
apps/api/tests/test_models.py
apps/api/tests/test_visit_effectiveness.py
apps/web/app/(app)/workbench/page.tsx
apps/web/components/ui.tsx
apps/web/components/visit-effectiveness-panel.tsx
apps/web/lib/format.ts
apps/web/lib/hooks.ts
apps/web/lib/types.ts
infra/docker-compose.yml                            # seccomp 配置
```

新增 9 个：

```
apps/api/alembic/versions/0013_metric_targets.py     # metric_targets 表
apps/api/app/services/goals.py                       # 目标/时间进度/同比
apps/api/app/services/definitions.py                 # 指标口径与数据源
apps/api/tests/test_dashboard_goals.py               # 目标相关测试
apps/web/components/data-cell.tsx                    # Missing/NumCell/YoyPill/Pager
apps/web/components/definition-footer.tsx            # 口径与数据源页脚
apps/web/components/goal-progress.tsx                # 目标进度卡片
apps/web/components/goal-target-dialog.tsx           # 目标录入/维护弹窗（P1-1）
docs/NEXT_DEVELOPMENT.md                             # 本文件
```

### 2.2 已完成的看板改造（8 项）

| # | 能力 | 后端 | 前端 |
|---|---|---|---|
| 1 | 目标 + 时间进度 + 同比 | `metric_targets` 表、`GET /dashboard/goals`、`GET/POST /dashboard/goals/targets`、新权限 `metric_target:write` | `goal-progress.tsx`（达成率、时间刻度线、进展良好/进度偏慢、无同比胶囊） |
| 2 | 缺失值三态语义 | `_rate()` 分母为 0 返回 `None`（不再假 0）；比率字段全部可空；HR CSV 空值输出空串 | `formatRate/formatPercent/formatDays/formatMoney` 统一 `—`；真实 0 用浅灰；部分缺失标「（不完整）」 |
| 3 | 口径说明 + 数据源 | `GET /dashboard/definitions`（14 条口径、5 条总则、3 个口径版本号） | `definition-footer.tsx`（工作台与 HR 视图页脚） |
| 4 | 层级下钻 + 面包屑 | `/dashboard/metrics` 新增 `team_id`/`owner_id` 过滤；`goals`、`visit-effectiveness` 同步支持 | 工作台 `ScopeBreadcrumb`、团队/人员行可点击、导出与建任务链接带范围 |
| 5 | 行动分类清单 + 明细分页 | `VisitRepeatGroup.action/action_label`、`action_summary`、新端点 `GET /dashboard/visit-effectiveness/groups`（服务端筛选+分页） | 行动清单卡片（`aria-pressed` 点击筛选）、`Pager` 组件、明细表新增「行动」列 |
| 6 | tabular-nums / sticky / aria | — | 数字列 `tabular-nums`、窄屏首列 `sticky`、条形图 `role="img"`+`aria-label`、进度条 `role="progressbar"`、表格 `caption`/`scope` |
| 7 | 目标录入/维护（P1-1） | 新端点 `GET /dashboard/goals/target-options`（指标 + 按权限范围过滤的团队/负责人） | `goal-target-dialog.tsx`（表单 + 已配置目标列表 + 范围严格匹配说明）、`goal-progress.tsx` 的「设置目标」入口 |
| 8 | 行动清单闭环到任务（P1-2） | `follow-up-tasks` 新增 `action` 参数；`progressed`/未知类别返回 400；幂等键含 action 且兼容旧键 | 行动清单内「为「X」生成任务」按钮、「已推进」不建任务说明 |

### 2.3 已验证

- `pytest -q`：**191 passed**（基线 181 + 本轮新增 10：目标选项 2、行动类别建任务 3、列表分页 3、`as_of` 可复现 1、gold 覆盖率 1）
- `ruff check app tests`：通过；`mypy app`：通过（115 个文件）
- `tsc --noEmit`：通过；`next lint`：无警告
- API 冒烟：`GET /api/health` → `{"status":"ok","service":"bizflow-api","mode":"LIVE"}`；未登录访问 `/api/dashboard/goals`、`/api/dashboard/definitions` 返回 401
- 迁移回滚：`0013` 的 `downgrade -1` / `upgrade head` 在独立库实测通过（空表与带数据两种情况），
  回滚后表被删除、重新升级后索引与 5 个约束全部复原
- compose：**完整 9 服务栈已跑通**（镜像经 `docker commit` 预构建，见 §1.4/§1.5）；
  `api`/`postgres`/`redis` healthy、三个 worker 无错误、经 nginx 登录与写目标均成功

---

## 3. 后续开发清单

### P0 — 会直接导致环境/部署失败

**P0-1. `infra/docker-compose.yml` 补 seccomp 配置 —— 已完成**

已给**全部 9 个服务**（`postgres`、`redis`、`minio`、`minio-init`、`api`、三个 worker、`web`、
`nginx`）加上：

```yaml
    security_opt:
      - seccomp=unconfined
```

实测结论（Docker 20.10.9 + WSL 内核）：
- `postgres:16`（Debian）默认 seccomp 下 `initdb` 失败；`redis:7`（Debian）默认 seccomp 下启动失败
- `postgres:16-alpine`、`redis:7-alpine`（musl）**不需要**该参数
- **api/worker 同样需要**：默认 seccomp 下 alembic 直接报 `RuntimeError: can't start new thread`
- **构建期也会中招**：`python:3.12-slim` 里 `apt-get install` 报
  `dpkg-deb --control subprocess returned error exit status 2`；
  `node:22-bookworm-slim` 里 Node 启动即 `uv_thread_create` 断言失败
- 该守护进程**拒绝 `docker build --security-opt`**（`The daemon on this platform does not
  support setting security options on build`），`docker compose build` 也没有该参数

**完整栈验收已通过**（镜像用「特权容器装依赖 + `docker commit`」预构建，命令见 §1.4）：
- 9 个服务全部 Up，`api` / `postgres` / `redis` healthy，三个 worker 0 条错误日志
- 经 nginx：`GET /api/health` → 200 `{"status":"ok","service":"bizflow-api","mode":"FIXTURE"}`；
  `/login` → 200；未登录 `/api/dashboard/goals` → 401
- 登录 `manager@bizflow.dev` 成功；`GET /api/customers?limit=2` 返回 `X-Total-Count: 6`（P1-3）
- `POST /dashboard/goals/targets` → 201，`/dashboard/goals` 随即显示达成率 13.3% /「进度偏慢」（P1-1）
- `POST /dashboard/visit-effectiveness/follow-up-tasks?action=progressed` → 400（P1-2）
- minio 桶 `bizflow` 由 `minio-init` 建好

**遗留**：`docker compose up --build` 在本机仍无法一条命令跑通（构建期 seccomp 无解），
需要先用 §1.4 的预构建命令产出 `bizflow-backend:latest` / `bizflow-web:latest`。
换一台 Docker 版本较新的机器应可直接 `up --build`，但**尚未在别的机器验证**。

**P0-2. 本地 compose 能力缺失 —— 已完成**
已安装 `docker-compose-plugin`（v5.8.1，来自清华镜像源），`docker compose version` 正常，
`docker compose config` 校验通过，可与 Docker 引擎 20.10.9 配合使用。

**P0-3. 部署侧执行 `0013` 迁移 —— 已完成（回滚已实测）**
`metric_targets` 表迁移的 `upgrade head` / `downgrade -1` 已在独立库实测通过（空表与带数据两种情况）。
部署环境仍需按 §4 执行 `alembic upgrade head`。

**P0-4. 数据持久化 —— 已完成**
本地容器改挂命名卷 `bizflow-pgdata` / `bizflow-redisdata`；已实测「删除容器再重建」数据仍在。
compose 侧本来就用 `pgdata` / `miniodata` 卷，无需改动。

### P1 — 功能补齐

**P1-1. 目标录入/维护界面 —— 已完成**
- 工作台「目标与时间进度」区块新增「设置目标」入口，仅 `sales_manager` / `admin` 可见
  （`apps/web/components/goal-progress.tsx` + 新组件 `goal-target-dialog.tsx`）
- 表单字段：指标、范围（全局/团队/个人）、团队或负责人、周期起止、目标值、备注；
  目标值必须 > 0，周期结束不得早于开始（前端校验 + 后端校验）
- 弹窗内展示已配置目标列表与历史（消费 `GET /dashboard/goals/targets`）
- 新增 `GET /dashboard/goals/target-options`（权限 `metric_target:write`）：
  返回可选指标（来自 `METRIC_DEFINITIONS`）以及**按调用者数据范围过滤后**的团队与负责人
- UI 明确说明「范围严格匹配、不做跨范围回退」，避免下钻后「暂无可比目标」被误解为数据缺失
- 默认范围跟随当前下钻：个人视图→个人、团队视图→团队、否则全局

**P1-2. 行动清单闭环到任务 —— 已完成**
- `POST /dashboard/visit-effectiveness/follow-up-tasks` 新增 `action` 查询参数，
  支持按 `routine` / `focus` / `push` / `escalate` 批量建任务
- `action=progressed` 直接返回 400（「已推进」类别不生成跟进任务），未知类别同样 400
- 幂等键改为 `visit-effectiveness:{action}:{last_visit_id}`；查重时同时匹配**旧版无 action 的键**
  与所有 action 变体，避免与历史任务重复
- 审计快照补充 `action` / `team_id` / `owner_id`
- 前端：选中行动类别后出现「为「X」生成任务」按钮；选中「已推进」时显示不建任务的说明；
  顶部全局按钮下新增说明文案

**P1-3. 明细分页推广到其余列表 —— 已完成**
- 后端：新增 `app/services/pagination.py::paginate()`，`/customers`、`/visits`、`/opportunities`、`/tasks`
  四个列表端点统一用它；总数从**同一条语句**（去掉 order_by 后包成子查询）统计，
  避免页与总数过滤条件漂移；总数走 `X-Total-Count` 响应头，**响应体仍是数组**（不破坏既有消费方）
- 前端：`lib/api.ts` 拆出 `request()`，新增 `apiFetchWithTotal()` 读响应头；
  `useCustomers`/`useVisits`/`useOpportunities`/`useTasks` 支持 `limit`/`offset` 并暴露 `total`，
  `data` 仍为数组，`useCustomerMap`/`useOpportunityMap` 等查表用法不受影响
- 四个列表页把 `limit`/`offset` 提到页面状态并复用 `Pager`；筛选变化时重置 offset
- 任务页的 tab 计数改为「取 1 条 + 读总数」的探针查询，不再为计数拉全量
- 商机 Kanban 按页分组（每页 50），并在页面说明「阶段列数量是当前页内数量」
- 新增 `tests/test_list_pagination.py`（3 个用例：总数/翻页不重叠/总数跟随筛选）

**P1-4. 下钻第三级**
现状：组织 → 个人两级已完成；个人以下是跳转链接（客户详情/拜访列表/商机看板）。
需要：个人视图内直接看该负责人的客户/商机明细（服务端按 `owner_id` 过滤），面包屑扩展到三级。

**P1-5. 同比/环比推广**
现状：只有目标卡片有周期同比（本期 vs 上一等长周期）。
需要：拜访趋势、阶段分布、任务逾期率等经营指标也提供同比/环比，并沿用「无基数显示『无同比』」的规则。

### P2 — 质量、一致性与性能

**P2-1. 缺失值语义收尾**
- `apps/api/app/api/routes/dashboard.py` 的 `visit-effectiveness/export` 仍直接写空串/原值，需与 HR 导出口径一致
- 检查是否还有把「未知」当 0 的展示（重点：金额相关、覆盖率类）
- 「部分缺失不计算占比」目前只在目标卡片体现，其余涉及占比的地方需逐个核对

**P2-2. 无障碍系统化**
看板已补 `role`/`aria-*`/`caption`/`scope`；`opportunities`（Kanban）、`admin`、客户/拜访详情页仍是零星 aria，
纯图标按钮只有 `title` 没有 `aria-label`，全仓无 `sr-only`/skip link。

**P2-3. 响应式回归**
90 天趋势用 90 个 `flex-1` 柱，窄屏会极窄且无横向滚动；表格首列 `sticky` 已加，需要在移动端实测一遍。

**P2-4. 性能（已知设计债）—— 部分完成**
- ✅ `_team_metrics` 的 N+1 已改成 4 条 group by 查询（成员 / 拜访 / 商机+金额 / 逾期），
  不再每团队 5 次 `db.scalar`；`test_manager_metrics_include_team_rows` 仍通过
- ✅ 阶段停留与窗口不再用 `now()`：`business_metrics` 新增 `as_of` 参数，
  `GET /dashboard/metrics?as_of=...` 可固定计算时刻，响应体新增 `as_of` 字段；
  窗口结束日、逾期判定、阶段停留开区间全部跟随该时刻，同一 `as_of` 的快照逐字节一致
  （新增 `test_metrics_snapshot_is_reproducible_with_as_of`）
- ❌ `visit_effectiveness` 仍是「先拉明细再在 Python 内聚合 + 切片」，大数据量下需要 SQL 聚合 + 真分页
- ❌ `hr_dashboard` 仍是逐团队 N+1（每团队最多 8 次查询），未纳入本次改造

**P2-5. 测试补齐**
- 后端：`test_dashboard_goals.py`（6 个，含 `target-options` 权限与范围过滤）、
  `test_visit_effectiveness.py`（8 个，含按 action 建任务、拒绝 progressed、旧幂等键去重）、
  `test_list_pagination.py`（3 个）、`test_dashboard_metrics.py`（7 个，含 `as_of` 可复现）、
  `test_gold_eval.py`（2 个，含覆盖率防刷）已补；`definitions`、`goals` 的边界（周期跨月、时区、范围为空）仍可补
- 前端：新 UI（目标卡片、目标录入弹窗、行动清单筛选与建任务、分页、面包屑下钻、口径页脚）
  目前只有 `tsc`/`lint` 覆盖，需要补 Playwright e2e（参考 `apps/web/e2e/smoke.spec.ts`）

**P2-6. 文档与口径同步**
`apps/api/app/services/definitions.py` 是**静态口径清单**：任何指标算法、排除规则、数据来源变更，
必须同步改这里，否则页脚会给出错误口径。`docs/` 下既有的业务文档也要同步新指标。

### 评测门槛（对齐实施指南 §11.4）—— 已完成

`apps/api/app/scripts/evaluate_gold.py` 原来把 `json_schema_pass_rate` 硬编码为 1.0、
evidence 阈值只有 0.90、且没有「非 unknown 覆盖率」下限。现已改为真正度量：

| 指标 | 阈值 | 当前值（42 条 gold） |
|---|---|---|
| JSON Schema 通过率 | ≥ 0.98 | 1.0（0 失败，改为逐条 `model_validate` 实测） |
| 普通字段准确率 | ≥ 0.90 | 1.0（6/6） |
| 关键字段准确率（高置信确定值子集） | ≥ 0.95 | 1.0（87/87） |
| Evidence 可定位率 | 1.0 | 1.0（102/102） |
| 非 unknown 字段覆盖率 | ≥ 0.60 | 0.8611（93/108） |
| unknown 判对率 | ≥ 0.60 | 1.0（15/15） |
| 无依据非空字段数 | 0 | 0 |

- 关键字段 = `customer.*` / `stage.*` / `amount.*` / `expected_close.*`；报告同时给出
  `critical_unknown_ratio`（当前 0.1471），避免靠全输出 unknown 抬高准确率
- 报告新增 `evaluation_scope: "deterministic_diff_rules"`，明确**该脚本只度量规则层**
  （喂的是录制的 `raw_output`），**不是真实模型准确率**；模型级门槛需真实 Provider 跑一次
- 原报告里硬编码为 0 的 `high_risk_unconfirmed_writes` / `duplicate_side_effects`
  已删除——它们由 `test_review_*` / `test_outbox_*` 覆盖，离线脚本无法度量

---

## 4. 验收方式

```bash
# 后端
cd /root/projects/bizflow/apps/api
../../.venv/bin/ruff check app tests
../../.venv/bin/mypy app
../../.venv/bin/pytest -q                     # 需 bizflow_test 库存在

# 前端
cd /root/projects/bizflow
pnpm --filter web exec tsc --noEmit
pnpm --filter web lint
pnpm --filter web test:e2e                   # 需先起 API + 前端 + 演示数据

# 迁移
cd /root/projects/bizflow/apps/api
../../.venv/bin/alembic upgrade head
../../.venv/bin/alembic downgrade -1          # P0-3 要求实测
../../.venv/bin/alembic upgrade head
```

演示数据重置：

```bash
cd /root/projects/bizflow/apps/api
APP_MODE=FIXTURE ../../.venv/bin/python -m app.scripts.demo_fixture
APP_ENV=demo ../../.venv/bin/python -m app.scripts.reset_demo
```

---

## 5. 风险与注意事项

1. **Windows 副本已过期**：`C:\Users\IT\bizFlow` 只是历史副本，其中还留着 Windows 版的 `.venv`（Python 3.13）
   和 `apps/web/node_modules`。不要在 Windows 侧改代码；如需清理请先确认。
2. **seccomp 是环境特性**：换机器/换 Docker 版本后该参数可能不再需要，但 compose 里保留更安全，
   需在 CI 或目标部署机上验证一次。
3. **口径即契约**：目标、同比、行动分类的阈值（7/14/30 天）都写在后端常量里
   （`app/services/visit_effectiveness.py::ACTION_DEFINITIONS`）。改动阈值会同时影响 UI 文案、
   口径页脚与导出，务必一起改。
4. **权限**：新增的 `metric_target:write` 已挂到 `sales_manager`，`admin` 通过全量映射自动获得；
   `hr_ops` 没有该权限。若组织架构调整，需要同步 `app/security/rbac.py::ROLE_PERMISSIONS` 与
   `app/scripts/seed.py` 的种子逻辑。
5. **目标写入未做范围强校验**：`upsert_target` 只校验 `scope_type` 与 id 是否配套，
   并不校验调用者是否有权为该团队/个人设目标（现有测试明确允许 `sales_manager` 写全局目标）。
   `GET /dashboard/goals/target-options` 已在**读取侧**按权限范围过滤选项，
   若后续要收紧写入侧，需同步修改 `upsert_target` 与 `test_dashboard_goals.py` 的既有断言。
6. **跟进任务幂等键已变更**：新键为 `visit-effectiveness:{action}:{last_visit_id}`，
   查重时会同时匹配旧版无 action 的键，因此历史任务不会重复；但如果将来要按 action 分别建任务
   （同一组在不同类别各建一条），需要先改掉当前的「跨 action 去重」策略。
