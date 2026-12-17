# BizFlow AI 项目详解

> AI 商务拜访与商机协同管理平台
> 文档基于仓库实际代码与实测结果撰写，数据截至提交 `f90d5e9`。

---

## 目录

1. [项目是什么](#1-项目是什么)
2. [目的与意义](#2-目的与意义)
3. [技术选型与理由](#3-技术选型与理由)
4. [系统架构](#4-系统架构)
5. [数据模型](#5-数据模型)
6. [核心实现：Agent 生命周期](#6-核心实现agent-生命周期)
7. [核心实现：Review 与事务可靠性](#7-核心实现review-与事务可靠性)
8. [核心实现：附件解析与证据定位](#8-核心实现附件解析与证据定位)
9. [核心实现：权限与数据范围](#9-核心实现权限与数据范围)
10. [核心实现：经营看板](#10-核心实现经营看板)
11. [工程实践](#11-工程实践)
12. [实施过程回顾](#12-实施过程回顾)
13. [项目规模与现状](#13-项目规模与现状)
14. [已知限制与后续方向](#14-已知限制与后续方向)

---

## 1. 项目是什么

BizFlow AI 是一个面向企业商务团队的**拜访信息结构化与商机协同平台**。

商务人员完成客户拜访后，把纪要、会议材料或文字记录提交到系统。系统从材料中提取客户需求、预算、预计采购时间、商机阶段和下一步行动，与历史客户/商机匹配，生成**带原文证据的字段级建议**。商务人员逐字段确认后，系统更新商机、创建跟进任务、通知相关人员。HR 与商务运营基于同一份业务数据查看管理看板。

一句话概括其定位：**把拜访信息在业务发生时结构化，经人工确认后驱动商机更新、任务分发和统一统计。**

### 核心业务闭环

```
商务人员记录拜访 + 上传附件
        ↓
附件解析（PDF / DOCX / OCR / TXT）
        ↓
Agent 提取字段 + 匹配客户商机 + 生成带证据的 Diff
        ↓
人工逐字段审阅（确认 / 修改后确认 / 拒绝 / 暂缓）
        ↓
单事务写入：商机 + 阶段事件 + 字段溯源 + 任务 + Outbox + 审计
        ↓
通知投递 + 经营看板 / 拜访效能分析
```

### 与通用 AI 工具的边界

项目明确不声称比通用编码 Agent 更擅长写分析代码或生成图表。它解决的是**数据流转问题**，不是单纯的数据分析问题：

- 拜访信息只在源头录入一次
- 后续结构化整理、商机更新、任务分配、通知、统计由系统完成
- 减少的是重复收集、重复录入、文件传递、口径核对和人工催办

---

## 2. 目的与意义

### 2.1 解决的实际问题

| 痛点 | 现状 | BizFlow 的做法 |
|---|---|---|
| 重复录入 | 拜访纪要写一遍，CRM 再录一遍 | 一次提交，AI 提取，人工确认 |
| 信息丢失 | 关键信息埋在纪要和附件里 | 结构化到字段，并保留原文证据 |
| 口径不一 | 同一指标各人算法不同 | 口径定义集中在服务端，前端页脚可查 |
| 数据不可信 | AI 直接改库，出错无法追溯 | AI 只提建议，写入必须人工确认 |
| 跟进靠催 | 谁该做什么靠口头提醒 | 自动生成任务 + 逾期扫描 + Outbox 通知 |
| 管理看不见 | 拜访做了多少、有没有推动商机 | 拜访效能看板，含无进展预警 |

### 2.2 核心设计原则

**原则一：AI 提建议，人做决定。**

这是整个系统最重要的架构决策。Agent 走完 LangGraph 就结束（`persist_suggestion` 后 END），业务数据一行都不写。写入由 Review API + Business Service 在单个数据库事务里完成。模型永远没有业务数据库的写权限。

**原则二：证据必须可定位。**

每个非空字段都要带 `attachment_id` + `locator_type` + `locator`（PDF 用页号、DOCX 用段落索引或表格行列）。服务端会核对页/段落/单元格**是否真实存在于本次拜访的附件里**，模型编造的定位直接判为校验错误。

**原则三：权限不靠快照，靠重查。**

Worker 没有 HTTP 会话，所以 `agent_runs` 存了发起人和权限快照。但执行时**用发起人当前的角色重建 Principal**，不是信任快照。Review 时再查一遍权限，防止权限撤销后的竞态。

**原则四：确定性优先。**

置信度不采信模型自报值，由应用层按「证据是否可定位、解析质量、实体匹配歧义、字段规范化是否确定」计算。金额没币种、相对时间没锚点一律阻断。

### 2.3 意义

- **对业务**：把「拜访 → 商机」这段最容易断链的流程固化下来，让管理看板的数据来自真实业务动作而非事后填报。
- **对工程**：给出了一种「AI 参与业务系统但不失控」的参考实现——AI 产出建议、证据、置信度，人保留最终决定权，写入路径完全确定性、可审计、可幂等。
- **对合规**：字段级溯源（`opportunity_field_provenance`）记录每次值的来源拜访、AgentRun、附件、证据、原文和确认人，满足审计要求。

---

## 3. 技术选型与理由

### 3.1 技术栈总览

| 层次 | 选型 | 版本 |
|---|---|---|
| 前端 | Next.js / React / TypeScript | 15.1 / 19.0 / 5.7 |
| 前端状态 | TanStack Query | 5.x |
| 样式 | Tailwind CSS | 3.4 |
| 后端 | FastAPI / SQLAlchemy 2 / Alembic | 0.115 / 2.0 / 1.13 |
| Agent 编排 | LangGraph | 1.0 |
| 异步任务 | ARQ + Redis | 0.26 / 7 |
| 数据库 | PostgreSQL | 16 |
| 对象存储 | 本地目录 / MinIO（S3 兼容） | — |
| LLM 接入 | OpenAI 兼容 HTTP 接口（httpx） | — |
| 解析 | pypdf / python-docx / PyMuPDF / RapidOCR | — |
| 测试 | pytest / Playwright | 8.x / 1.65 |
| 质量 | ruff / mypy / ESLint / tsc | — |
| 部署 | Docker Compose + Nginx | — |

版本基线：Node 22、Python 3.12、pnpm 12.26、PostgreSQL 16、Redis 7。

### 3.2 关键选型理由

**为什么 FastAPI 而不是 Django/Flask**

- Agent 链路是异步 IO 密集（LLM 调用、附件解析），`async/await` 原生支持
- Pydantic v2 提供严格的数据校验，字段组（金额组、日期组）的跨字段约束可以直接写在 schema 里
- 自动生成 OpenAPI 文档，前后端契约可对齐

**为什么 SQLAlchemy 2 + Alembic**

- 异步 ORM，与 FastAPI 的 async 路径一致
- Alembic 提供可回滚的迁移历史（当前 13 个迁移）
- 复杂的数据范围过滤（owner/team/subtree）用 SQL 表达式表达比 ORM 链式调用更清晰

**为什么 LangGraph 而不是手写状态机**

- Agent 的节点、状态、条件边有现成抽象
- 状态在节点间传递有明确类型（`AgentState` TypedDict）
- 后续如果要加 interrupt/resume 或人工介入节点，扩展成本低

**为什么 ARQ 而不是 Celery**

- 纯 asyncio，与 FastAPI 同一事件循环模型，不需要额外的进程间序列化
- 配置简单，三条独立队列（parse / agent / notify）各起一个进程，天然隔离
- OCR 是 CPU 密集，通知投递是 IO 密集，分队列避免互相阻塞

**为什么 PostgreSQL**

- JSONB：AgentRun 的输入输出快照、Diff、事件 payload 都是半结构化数据
- 事务与行锁：Review 的幂等靠唯一约束 + `SELECT ... FOR UPDATE`
- 递归 CTE：团队子树数据范围查询（`team_subtree_ids`）

**为什么不直接用厂商 SDK**

指南明确要求「业务代码只依赖内部 LLMProvider Protocol，不同厂商对 JSON Schema、JSON Mode、Function Calling 的支持差异由 Adapter 层处理」。项目用 httpx 直接调 OpenAI 兼容的 `/chat/completions`，不引入任何厂商 SDK。好处是换供应商只改配置。

**为什么 Next.js**

- App Router 提供服务端渲染与路由约定
- `/api/*` 通过 rewrites 反代到 FastAPI，浏览器只看到 3000 端口，避免跨域与 Cookie 丢失
- SSE（EventSource）同源自动携带 Cookie，鉴权简单

### 3.3 有意的技术取舍

| 取舍 | 选择 | 放弃 | 原因 |
|---|---|---|---|
| Agent 生命周期 | 跑到建议生成即结束 | Postgres Checkpointer + interrupt/resume | MVP 阶段降低复杂度；人工确认由 Review 服务确定性完成 |
| 租户模型 | 单租户 | 多租户（`tenant_id`） | MVP 不需要，删除工作空间切换 |
| 商机阶段 | 固定五个 `stage_code` | 用户自定义阶段 | 阶段历史与看板口径需要稳定枚举 |
| 评测 | Gold Dataset 测规则层 | 每次 CI 调真实模型 | 离线可复现、零成本、不依赖外部服务 |
| 部署 | Docker Compose | Kubernetes | 交付环境规模不需要编排 |

---

## 4. 系统架构

### 4.1 整体分层

```
┌─────────────────────────────────────────────────────────┐
│  浏览器（Next.js 15，端口 3000）                          │
│  工作台 / 客户 / 拜访 / 商机 / 任务 / 看板 / AgentRun 审阅 │
└───────────────┬─────────────────────────────────────────┘
                │ /api/* rewrites 反代（Cookie 同源）
┌───────────────▼─────────────────────────────────────────┐
│  FastAPI（端口 8000）                                     │
│  ├─ api/routes      76 个端点，15 个路由模块              │
│  ├─ services        业务服务（Review / 看板 / 目标 / 分页）│
│  ├─ domain          领域规则（金额组 / 日期组 / 阶段机）   │
│  ├─ security        认证 / CSRF / RBAC / 数据范围         │
│  ├─ agent           LangGraph 图 + 工具 + Diff 规则       │
│  ├─ llm             Provider 抽象与适配器                 │
│  └─ parsers         PDF / DOCX / OCR / TXT 分流解析       │
└───────┬───────────────────────────┬─────────────────────┘
        │                           │
┌───────▼──────────┐      ┌─────────▼──────────┐
│ PostgreSQL 16    │      │ Redis 7            │
│ 27 张表          │      │ ARQ 三队列          │
└──────────────────┘      └─────────┬──────────┘
                                    │
        ┌───────────────────────────┼──────────────────────┐
        │                           │                      │
┌───────▼────────┐        ┌─────────▼────────┐   ┌─────────▼────────┐
│ parse-worker   │        │ agent-worker     │   │ notify-worker    │
│ 附件解析/OCR    │        │ LangGraph 推理    │   │ Outbox 投递/扫描  │
│ max_jobs=1     │        │ max_jobs=2       │   │ max_jobs=5       │
│ timeout=900s   │        │ timeout=600s     │   │ timeout=120s     │
└────────────────┘        └──────────────────┘   └──────────────────┘
```

### 4.2 三条队列的隔离设计

队列分离是刻意的：OCR 是 CPU 密集型，如果和通知投递共用队列，一次大文件 OCR 会阻塞所有通知。

| 队列 | 任务 | 并发 | 超时 | 重试 |
|---|---|---|---|---|
| `parse` | `parse_attachment` | 1 | 900s | 2 |
| `agent` | `run_agent` | 2 | 600s | 3 |
| `notify` | `deliver_outbox`、`cleanup_idempotency` | 5 | 120s | 5 |

### 4.3 前端与后端的通信

- **REST**：`/api/*` 由 Next.js rewrites 反代到 `localhost:8000`，浏览器只访问 3000
- **SSE**：`GET /api/agent-runs/{id}/events`，同源 EventSource 自动携带 Cookie，断线用 `Last-Event-ID` 补拉
- **分页**：总数走 `X-Total-Count` 响应头，响应体仍是数组（不破坏既有消费方）
- **认证**：HttpOnly Cookie 会话 + CSRF Token（写操作校验 Origin + Token）

### 4.4 健康检查

- `GET /api/health` — 进程存活，不依赖外部组件
- `GET /api/health/ready` — 检查 PostgreSQL、Redis、对象存储，任一不可用返回 503

---

## 5. 数据模型

### 5.1 核心表（27 张）

**业务主数据**
- `customers`、`contacts`、`visits`、`opportunities`、`followup_tasks`
- `teams`、`users`、`roles`、`permissions`、`role_permissions`、`user_sessions`

**商机变更与溯源**
- `opportunity_history` — 确认前后的业务字段组快照
- `opportunity_stage_events` — 阶段变化专用记录
- `opportunity_field_provenance` — 本次字段值的来源（拜访、AgentRun、附件、证据、原文、日期锚点、确认人）

**附件与证据**
- `attachments`、`attachment_pages`（PDF 页文本）、`attachment_blocks`（DOCX 段落/表格单元）

**Agent**
- `agent_runs` — 运行快照、发起人、权限范围、版本号、LLM 用量与费用
- `agent_events` — 执行事件（SSE 与调试）
- `extraction_evidences` — 字段级证据与定位

**可靠性**
- `idempotency_records`、`outbox_events`、`notifications`、`audit_logs`

**看板**
- `metric_targets`（目标值）、`metric_baselines`（人工基线）

### 5.2 关键设计：只存当前值 + 独立历史

`opportunities` 只保存当前值。历史拆成三张表：

- `opportunity_history` 保存字段组快照
- `opportunity_stage_events` 专门保存阶段变化
- `opportunity_field_provenance` 保存来源链路

**多次拜访不会覆盖前一次来源记录**——这是审计的基础。

### 5.3 金额与日期的字段组设计

金额不是单个数字，而是一个**字段组**：

```
amount_mode        unknown | single | range
amount_value       single 模式的值
amount_min_value   range 模式的下限
amount_max_value   range 模式的上限
amount_currency    币种（CNY 等）
amount_is_estimate 是否估算
```

约束：single/range 必须有币种和估算标记；unknown 模式下所有金额字段必须为空。Review 以整组提交，不能只改一半。

日期同理：

```
expected_close_start / end / precision
precision: exact_day | month | quarter | half_year | year | unknown
anchor_date: 相对时间（"明年上半年"）的锚点
```

相对时间没有锚点日期时直接阻断——因为"明年"依赖记录时的当前日期，脱离锚点就不可复现。

---

## 6. 核心实现：Agent 生命周期

### 6.1 LangGraph 节点

| 节点 | 输入 | 产出 |
|---|---|---|
| `load_visit_context` | visit_id + 发起人 | 拜访/客户/联系人/商机/附件快照；**重新校验当前权限** |
| `plan_tool_calls` | 上下文 | 多轮只读工具查询结果（默认关闭） |
| `extract_visit_fields` | 纪要 + 附件文本 | 结构化提取，Pydantic 校验失败最多定向修复 2 次 |
| `resolve_customer` | 提取出的客户名 | 客户候选列表（scope 过滤 + 名称归一化排序） |
| `resolve_opportunity` | customer_id + 商机线索 | 目标商机或建议新建 |
| `validate_fields` | 提取结果 | 金额组/日期组规范化、证据校验、置信度 → Diff |
| `persist_suggestion` | Diff | 写 Evidence、置 `completed` + `review_status=pending` → **END** |

### 6.2 状态分离

| 字段 | 取值 | 语义 |
|---|---|---|
| `agent_runs.status` | queued / running / completed / failed | AI 工作流执行状态 |
| `agent_runs.review_status` | pending / approved / approved_with_edits / rejected / deferred | 建议的人工审核状态 |

`completed` + `pending` 表示「AI 已给建议，业务事实尚未更新」。

### 6.3 LLM Provider 抽象

```python
class LLMProvider(Protocol):
    usage: list[LLMUsage]
    call_log: list[dict[str, Any]]
    supports_tool_calling: bool

    async def generate_structured(
        self, messages, json_schema, model=None
    ) -> dict[str, Any]: ...

    async def generate_text(
        self, messages, model=None
    ) -> str: ...

    async def generate_with_tools(
        self, messages, tools, model=None
    ) -> ToolTurn: ...
```

三种实现：

| Provider | 用途 | 特点 |
|---|---|---|
| `OpenAICompatibleProvider` | 生产 | httpx 直调 `/chat/completions`；JSON Schema 不支持时自动降级 |
| `FakeProvider` | 测试 | 脚本化响应与工具轮次 |
| `ReplayProvider` | 离线回放 | 读录制 fixture，**不访问网络** |

职责分工明确：**JSON Schema Structured Output 用于字段提取，Tool Calling 用于受控只读查询**，两者分开。

### 6.4 受控只读工具层

按指南 §7.4/§7.5 实现，四个服务端注册工具：

| 工具 | 作用 |
|---|---|
| `search_customers` | 按名称模糊查询可见客户 |
| `list_customer_opportunities` | 查询指定客户的商机 |
| `list_customer_contacts` | 查询指定客户的联系人 |
| `list_customer_visits` | 查询客户最近拜访记录 |

安全边界：

- 只有注册表里的工具能被调用，模型无法提供 SQL、连接串或表名
- 全部只读（仅 `select`），按 principal 做 owner/team 范围过滤
- 参数校验 + limit 上限 20
- 未注册工具与非法参数返回错误结果，**不抛异常**（不中断主流程）

启用条件是双重的：`LLM_SUPPORTS_TOOL_CALLING=true` **且** Provider 支持。关闭时图结构与事件序列完全不变。

限流：`AGENT_MAX_TOOL_ROUNDS=3`（最多 3 轮）、`AGENT_MAX_TOOL_CALLS_PER_ROUND=4`。

### 6.5 证据校验

`evidence_errors()` 核对：

1. 证据是否存在、附件是否属于本次拜访
2. 定位类型与定位参数是否完整
3. 证据原文是否非空
4. **页/段落/表格单元是否真实存在于上下文中**

第 4 条是关键——模型编造的页号会被判为「证据页不存在」。

**上下文截断安全**：超长附件按行累加构建，超限即停，并把被截断的 page/paragraph/table_cell 从可引用集合剔除。模型看不到的段落不能被引用为证据。

### 6.6 置信度策略

不采信模型自报的 confidence。应用层计算：

```
base 分（按字段类型固定）
  - 0.3  存在校验错误
  - 0.2  实体匹配歧义（多候选）
  - 0.1  解析质量弱（partial 解析）
  - 0.05 全 OCR 页
  - 0.1  上下文被截断
```

结果 clamp 到 [0, 0.99]，记录 `confidence_policy_version`。它是**启发式审核优先级**，不是校准概率。

### 6.7 实体匹配归一化

模型常抽取带后缀或全角的变体（"星海科技（华东）" vs "星海科技"）。`normalize_entity_name()` 处理：

- NFKC 归一化（全角转半角）
- 去括号内容、地区后缀（华东/北京等）
- 去公司后缀（有限责任公司/集团/公司）
- 去标点与空白
- 转小写

匹配打分：1.0 精确、0.8 包含、0 不相关。候选按分数排序。

### 6.8 成本与可观测

- `llm_calls` 记录每次调用的 messages / schema / 输出
- `llm_usage` 记录 token（含 `cached_tokens`）
- `llm_cost` 按配置单价计算，**代码不内置价格**
- 缓存 token 支持单独计价（`LLM_CACHED_INPUT_PRICE_PER_MILLION`）
- `GET /api/agent-runs/usage` 跨 run 聚合用量与费用

---

## 7. 核心实现：Review 与事务可靠性

### 7.1 四种决策

| 决策 | 约束 |
|---|---|
| `approve` | 只能用建议值；**不允许存在校验错误字段**；不接受手工任务 |
| `approve_with_edits` | 至少一个字段或任务 |
| `reject` / `defer` | 禁止带任何字段修改或任务；禁止指定商机 |

### 7.2 幂等设计

```
POST /api/agent-runs/{id}/review
Idempotency-Key: <client-generated-uuid>
```

流程：

1. `SELECT ... FOR UPDATE` 查 `(scope, key)` 记录
2. 存在 → 校验 `request_hash`：一致则重放快照（`replayed=true`），不一致返回 409
3. 不存在 → 插入 `status=processing` 记录；并发冲突捕获 `IntegrityError` 后回退到重放
4. 执行业务写入 → 保存 `response_snapshot`，置 `status=completed`
5. 全部在**同一个事务**里

### 7.3 事务内做的事

```
BEGIN
  校验 AgentRun 状态（completed + pending）
  重新校验当前权限（VISIT_READ / OPPORTUNITY_WRITE / TASK_WRITE）
  校验数据范围（Team / Owner）
  校验 base_opportunity_version（乐观锁）
  校验金额组 / 日期组整组约束
  更新 opportunities，version + 1
  写 opportunity_history / stage_events / field_provenance
  写 followup_tasks
  写 outbox_events / audit_logs
  更新 agent_runs.review_status
  保存 idempotency_records.response_snapshot
COMMIT
```

**权限在事务内重查**：用户如果在 Agent 运行后被移出团队，不能凭旧快照继续写入。

### 7.4 事件可靠性

Outbox 模式：业务写入时在同事务里写 `outbox_events`，notify-worker 异步投递。投递失败进死信，可重试。

---

## 8. 核心实现：附件解析与证据定位

### 8.1 分流解析

| 类型 | 解析器 | 产物 |
|---|---|---|
| PDF | pypdf 提取文本；文本不足时 PyMuPDF 渲染 + RapidOCR | `attachment_pages` |
| DOCX | python-docx | `attachment_blocks`（段落 + 表格单元） |
| 图片 | RapidOCR | `attachment_pages` |
| TXT/MD | 直接读取 | `attachment_pages` |

### 8.2 统一 Evidence Locator

```
locator_type: page | paragraph | table_cell | char_range | image_bbox
locator:      {"page_no": N}
              {"paragraph_index": N}
              {"table_index": T, "row_index": R, "column_index": C}
```

### 8.3 三态解析状态

| 状态 | 语义 | 能否启动 Agent |
|---|---|---|
| `succeeded` | 全部解析成功 | 可以 |
| `partial` | 部分页失败 | 用户确认风险后可以 |
| `failed` | 解析失败 | 禁止 |

`partial` 不能伪装成 `succeeded`。解析报告记录 parser 版本、总页数、已解析页数、OCR 页数、低文本页、失败页、错误码和覆盖率。

---

## 9. 核心实现：权限与数据范围

### 9.1 RBAC + 数据范围

```
权限键（16 个）  ×  范围（own / team / team_and_children / all）
```

| 角色 | 范围 |
|---|---|
| `sales` | own |
| `sales_manager` | team_and_children |
| `hr_ops` | dashboard:read（all） |
| `admin` | all |

### 9.2 范围过滤实现

`build_scope_filter()` 生成 SQL 谓词：

- `OWN` → `owner_user_id = :user`
- `TEAM` → `team_id = :team OR owner_user_id = :user`
- `TEAM_AND_CHILDREN` → `team_id IN (递归子树) OR owner_user_id = :user`
- `ALL` → 无过滤

### 9.3 Agent 的权限处理

Worker 没有会话，所以：

1. `create_agent_run` 存 `created_by_user_id` + `scope_snapshot`
2. `load_principal` **用当前角色重建 Principal**（校验 VISIT_READ / OPPORTUNITY_READ / CONTACT_READ / CUSTOMER_READ）
3. 所有查询走 scope 过滤
4. Review 时再查一遍权限

### 9.4 HR 的数据边界

HR 只能看团队聚合，看不到人员与客户明细：

| 端点 | HR |
|---|---|
| `/dashboard/hr` | ✅ 团队聚合 |
| `/dashboard/visit-effectiveness` | ✅ `people`/`repeat_groups`/`segments` 置空，`teams` 小样本抑制 |
| `/dashboard/definitions` | ✅ 静态口径 |
| `/dashboard/metrics` | ❌ 含金额 |
| `/dashboard/visit-effectiveness/export` | ❌ CSV 含客户名 |

小样本抑制：团队拜访数 + 重复组数 < 3 时不返回该团队。

### 9.5 认证与 CSRF

- HttpOnly Cookie 会话，`SameSite=lax`，TTL 7 天
- 写操作校验 Origin + CSRF Token
- 生产环境强制 `SESSION_COOKIE_SECURE=true`，且 secret 不能是默认值，否则**启动时拒绝配置**

---

## 10. 核心实现：经营看板

### 10.1 指标口径集中管理

`services/definitions.py` 提供 14 条口径、5 条总则、3 个口径版本号，通过 `GET /api/dashboard/definitions` 暴露，前端页脚展示。口径不散落在代码注释或文档里。

### 10.2 缺失值语义

**比率分母为 0 时返回 `None` 而非假 0。** 前端统一显示「—」，真实 0 用浅灰。这个约定贯穿后端 schema 与前端格式化函数（`formatRate` / `formatPercent` / `formatDays` / `formatMoney`）。

### 10.3 金额精度

range 金额取中点时除以 2，会让 PostgreSQL 把 scale 推到 18 位。修法是在 SQL 表达式上直接 `func.round(..., 2)`，一次覆盖所有聚合点，Python 侧再用 `money()` 兜底。

### 10.4 目标体系

`metric_targets` 表存储目标值，支持按团队/个人维度设置。`GET /dashboard/goals` 返回达成率与时间进度。

### 10.5 拜访效能分析

核心指标：

- 拜访关联商机率
- 重复拜访推动率
- 无进展预警（超 14 天无阶段/金额/日期变化）
- 拜访间隔天数
- 数据质量（缺商机关联、缺金额等）

行动分类（`action`）：`no_progress` / `progressed` / `no_opportunity` / `stale` 等，支持服务端筛选 + 分页，并可一键生成跟进任务（幂等键含 action）。

### 10.6 可复现性

`as_of` 参数固定快照时间点，相同参数两次请求返回逐字节一致的结果。这让指标可以复算和审计。

---

## 11. 工程实践

### 11.1 测试

| 层次 | 数量 | 说明 |
|---|---|---|
| 后端单元/集成 | 242 个 | pytest，覆盖 Agent、Review、权限、看板、解析、迁移 |
| 前端 E2E | Playwright | 主路径 |
| 评测 | Gold Dataset | 42 条，测规则层 |

**测试设计要点**：

- Agent 测试断言「业务表零写入」——跑完 Agent 后 `opportunities` / `opportunity_history` / `followup_tasks` / `provenance` 计数不变
- 每个字段组校验有独立用例（缺币种、区间反序、unknown 带值、日期反序、非法枚举）
- 权限测试覆盖跨组访问（客户详情、建商机、改商机均 404）
- 用 savepoint 事务隔离，每个测试独立回滚

### 11.2 质量门禁

```bash
ruff check app tests alembic ../worker   # lint
mypy app                                 # 类型检查（117 文件）
pytest -q                                # 242 passed
pnpm --filter web exec tsc --noEmit      # 前端类型
pnpm --filter web lint                   # 前端 lint
```

CI（GitHub Actions）在 PostgreSQL 16 + Redis 7 服务容器上跑全量。

### 11.3 Fixture 与离线能力

- `record_agent_run_fixture` 录制 AgentRun 的输入、LLM 调用、输出、Diff、事件、证据
- `replay_fixture` 用 `ReplayProvider` 回放，**不访问网络、不写业务表**
- `APP_MODE=FIXTURE` 下无需 LLM Key 即可完整演示
- 录制内容必须脱敏，禁止真实客户纪要、电话邮箱、API Key 和附件原件

### 11.4 Gold Dataset 评测

`evaluate_gold.py` 把录制的 `raw_output` 喂给 `build_diff`，测量**规则层**：

| 指标 | 阈值 |
|---|---|
| JSON Schema 通过率 | ≥ 0.98 |
| 普通字段准确率 | ≥ 0.90 |
| 关键字段准确率（确定值子集） | ≥ 0.95 |
| 证据定位率 | 1.0 |
| 确定值覆盖率 | ≥ 0.60 |
| unknown 准确率 | ≥ 0.60 |

两个防作弊阈值：`determined_field_coverage` 防止全答 unknown，`no_evidence_confident_fields` 防止无证据却给确定值。

报告里 `evaluation_scope: "deterministic_diff_rules"` 明确声明这是规则层评测，不含模型准确率。

### 11.5 部署

Docker Compose 包含 9 个服务：web、api、worker-parse、worker-agent、worker-notify、postgres、redis、minio、nginx。

实测踩坑：Docker 20.10.x + WSL 内核下，默认 seccomp 会让 Debian 版镜像的 `initdb` 和线程派发失败。全部服务加 `security_opt: seccomp=unconfined` 后解决。

---

## 12. 实施过程回顾

项目按 P0—P7 分阶段交付，每个阶段有独立验收。

### 12.1 阶段划分

| 阶段 | 内容 |
|---|---|
| P0 | 基础设施：数据库、迁移、认证、CI |
| P1 | 确定性业务流：客户/联系人/拜访/商机/任务 CRUD + RBAC |
| P2 | 附件解析与证据定位 |
| P3 | LLM Provider 与 Agent 生命周期 |
| P4 | Review 幂等、事务、字段组原子性 |
| P5 | 经营看板、Fixture/Replay、Gold 评测 |
| P6 | CI、Docker 部署、安全交付、演示 |
| P7 | 拜访效能分析、运营闭环、管理后台 |

### 12.2 开发顺序的约束

指南明确：**P1 没有验收前不要开始写 Agent Prompt；P2 的附件解析没有通过真实文件测试前不要进入模型提取；P4 没有全局幂等和事务测试前不要接通真实业务更新。**

这个顺序保证了「先把确定性业务数据流做对，再引入不确定性」。

### 12.3 本轮优化（2026-12-17）

在已有实现上做了四轮加固，共 5 个提交：

**1. 补齐受控只读工具层**（`7895e3f`）

发现指南 §7.4/§7.5 要求的 Tool Calling 完全没有实现——`LLM_SUPPORTS_TOOL_CALLING` 配置存在但无人使用，Provider 协议也没有工具方法。新增 4 个只读工具、协议扩展、图节点接入。新增 19 个测试。

**2. 全面加固**（`46a5956`）

修掉 4 个真实缺陷：

| 问题 | 影响 |
|---|---|
| 上下文硬截断但 pages/blocks 仍全量 | 模型可为没读过的段落编造证据且通过校验 |
| 失败后事件残留 | 重试序列带着上一轮失败痕迹 |
| 入队失败静默返回 201 | run 永久停在 queued，前端无限转圈 |
| 只校验 VISIT_READ | HR 等角色边界未堵 |

改进 3 项能力：名称归一化匹配、置信度多维、缓存 token 计价、费用聚合端点、撤销审阅、SSE 退避。新增 16 个测试。

**3. 看板目标体系与分页**（`2b665ab`）

同步了工作区里之前那轮未提交的改动：目标体系、口径说明、列表分页、行动清单下钻、compose 修复。

**4. HR 权限修正**（`ba820c7`）

实测发现 HR 访问拜访效能返回 403，与交接文档矛盾。排查后确认服务层**早已实现** `hr_ops` 脱敏分支，只是路由声明的权限键挡住了。新增 `require_any_permission`，放行聚合视图，保持 CSV 导出与金额指标仍为 403。新增 5 个测试。

**5. 三项修复**（`f90d5e9`）

| 问题 | 根因 | 修法 |
|---|---|---|
| 金额 18 位小数 | range 中点除以 2 使 PG scale=18 | SQL 层 `func.round(..., 2)` + Python 兜底 |
| provider 审计失真 | 按 API 进程写 provider，worker 才决定实际执行者 | runner 按实际 Provider 回写 |
| 写操作静默忽略字段 | schema 未设 `extra="forbid"` | 10 个写操作 schema 统一禁止多余字段 |

新增 11 个测试。

### 12.4 测试驱动的发现过程

这轮优化中，多数问题不是读代码发现的，而是**实际跑起来测**发现的：

- HR 403：读代码时以为权限设计如此，实测才发现与文档矛盾
- 金额 18 位小数：实测响应才看到
- provider 失真：让 API 跑 LIVE、worker 跑 FIXTURE 才暴露
- schema 静默忽略：实测发现传 `stage_code` 返回 201 且字段被丢弃

这也印证了项目自身的设计原则——**证据必须可验证**，对代码同样适用。

---

## 13. 项目规模与现状

### 13.1 代码规模

| 部分 | 行数 |
|---|---|
| 后端（`apps/api/app` + `apps/worker`） | 15,176 |
| 后端测试（`apps/api/tests`，43 个文件） | 7,593 |
| 前端（`apps/web`，不含 node_modules） | 10,509 |

### 13.2 功能规模

| 指标 | 数量 |
|---|---|
| API 端点 | 76 |
| 路由模块 | 15 |
| 数据表 | 27 |
| Alembic 迁移 | 13 |
| 后端测试 | 242 |
| 前端页面 | 13 |
| Git 提交 | 30 |

### 13.3 验证状态

| 检查 | 结果 |
|---|---|
| `ruff check` | 通过 |
| `mypy app` | 通过（117 文件） |
| `pytest` | 242 passed |
| `tsc --noEmit` | 通过 |
| `next lint` | 无警告 |
| 迁移升降级 | 实测通过 |

---

## 14. 已知限制与后续方向

### 14.1 已记录的已知限制

| 限制 | 说明 |
|---|---|
| 一次拜访只关联一个商机 | 客户同时谈多条产品线时，另一条线的金额/阶段会被丢弃 |
| `image_bbox` 定位未实现 | schema 支持但无解析器 |
| 无跨 run 费用预算告警 | 只有聚合，没有上限熔断 |
| Gold 评测只覆盖规则层 | 42 条为模板生成，非真实脱敏样本；测不到模型准确率 |
| 已处理的 AgentRun 不能重新打开 | 只有 rejected/deferred 可撤销审阅 |

### 14.2 后续方向

**准确性**

1. 真实 Gold Dataset：用真实脱敏纪要跑真实 Provider，建立模型准确率基线
2. 关键字段二次聚焦提取：金额组、日期组单独确认
3. 匹配策略升级：别名表或 embedding 召回

**能力**

4. 一次拜访多商机（需新增关联表 + 迁移 + 前端改动）
5. `image_bbox` 证据定位
6. 同比环比指标推广

**工程**

7. 费用预算告警与熔断
8. SSE 换 `LISTEN/NOTIFY` 或 Redis pub/sub（当前是 DB 轮询）

### 14.3 尚未修复的设计债

- 事件逐节点 commit（节点失败时已提交事件无法回滚）——本轮已改为失败时清理本轮事件，但仍是逐节点提交
- 评测集样本来源

---

## 附录：关键文件索引

| 路径 | 作用 |
|---|---|
| `apps/api/app/agent/graph.py` | LangGraph 图与节点 |
| `apps/api/app/agent/tools.py` | 受控只读工具注册表 |
| `apps/api/app/agent/diff.py` | 字段组校验、证据校验、置信度 |
| `apps/api/app/agent/context.py` | 上下文加载与截断安全 |
| `apps/api/app/agent/matching.py` | 实体名称归一化 |
| `apps/api/app/agent/runner.py` | 执行入口、provider 回写、失败清理 |
| `apps/api/app/services/review.py` | Review 幂等与事务写入 |
| `apps/api/app/services/opportunity_write.py` | 商机写入、历史、溯源 |
| `apps/api/app/services/dashboard.py` | 经营看板聚合 |
| `apps/api/app/services/visit_effectiveness.py` | 拜访效能分析 |
| `apps/api/app/security/scope.py` | 数据范围 SQL 谓词 |
| `apps/api/app/llm/` | Provider 抽象与三种实现 |
| `apps/api/app/parsers/` | PDF / DOCX / OCR / TXT 解析 |
| `apps/worker/worker/settings.py` | 三队列 WorkerSettings |
| `docs/BizFlow_AI_开发实施指南_V1.3.docx` | 设计基线 |
| `docs/HANDOVER.md` | 交接文档 |
| `docs/NEXT_DEVELOPMENT.md` | 后续开发清单 |
