# 织语 · 架构说明

本文说明「为什么这样搭」以及「数据怎样流」，便于继续开发和现场讲解。

## 1. 目标与约束

本项目的目标，是把服装电商客服所需的能力整合成**本机可跑、全程可演示、结果可复盘**的版本：

- 零外部服务即可完整演示：SQLite + 本地检索 + 规则引擎；
- 大模型是增强项：配置 DeepSeek 后可润色与辅助判断，但不会成为运行前提；
- 登录、角色和租户边界由后端强制，不依赖前端隐藏入口：JWT 中间件解析租户，运营/管理员在团队管理与重置演示数据上权限不同；
- 每个 AI 回答都能落到工具调用、数据库事实或知识引用上；
- 人工介入、质检复核和商品浏览都在同一套数据里，不是孤立的 mock 页面。

## 2. 总体结构

```text
┌──────────────────────────── Vue 3 + Vite SPA ────────────────────────────┐
│  登录页  智能服务台  服务看板  人工工单  智能质检  知识中枢  商品陈列      │
│  团队与权限                                                              │
│  Hash 路由，无 Vue Router；组件只通过 /api 访问后端；同源托管              │
│  localStorage 保存 JWT；fetch 自动带 Authorization；401 → 登录页          │
└──────────────────────────────────┬───────────────────────────────────────┘
                                   │ fetch JSON + Bearer token
┌──────────────────────────── FastAPI ────────────────────────────────────┐
│  main.py：REST /api、SPA fallback、CORS、生命周期初始化                   │
│  AuthMiddleware（纯 ASGI）：验签 → 查账号/门店 → 绑定租户上下文           │
│                                                                         │
│  auth.py：租户 / 成员 / 登录 / 角色守卫 / 团队管理 / 审计                 │
│  db.py：get_conn() 按当前租户打开独立 SQLite                             │
│                                                                         │
│  chat_service.py                                                        │
│    ├── LangGraph StateGraph：router → 6 个业务节点                       │
│    ├── tools.py：商品 / 订单 / 售后 / 工单 / 知识 等工具                 │
│    ├── rag.py：BM25 检索与引用                                          │
│    ├── qa.py：规则 + 模型/启发式评分、样本与复核                         │
│    └── tickets.py：人工工单生命周期                                      │
│                                                                         │
│  catalog.py / orders.py / seed_data.py / llm.py / bootstrap.py            │
└──────────────────────────────────┬───────────────────────────────────────┘
                                   │
          data/auth.db（控制面）  +  data/tenants/<tid>.db（每租户业务库）
```

同源部署意味着：`npm run build` 后，FastAPI 直接返回 `frontend/dist`，浏览器只访问一个端口。Vite 开发模式下用 `/api` 代理连接后端。

`bootstrap.py` 在进程启动时初始化控制面、写入两个演示门店和四个账号，然后为每个租户建库并灌入种子数据。如果检测到旧版 `data/zhiyu.db`，会用 SQLite 在线备份 API 复制为 `data/tenants/zhiyu.db`，保留旧文件。

## 3. 登录、角色与租户上下文

### 3.1 登录与令牌

`POST /api/auth/login` 接收 `{email, password}`：

1. 按邮箱（大小写不敏感）查 `users`，用 bcrypt 校验密码；
2. 校验账号与门店均为 `active`；失败统一返回「邮箱或密码不正确」，避免枚举账号；
3. 签发 HS256 JWT，Claims 包含 `sub`（成员 ID）、`tid`（门店/租户 ID）、`role`、`name`、`email`、`ver`（token version）、`iss`、`aud`、`iat`、`exp`、`jti`；
4. 写 `login_success` 审计并更新 `last_login_at`，返回 `access_token`、`expires_in`、`user`、`tenant`、`permissions`。

签名密钥优先取 `JWT_SECRET`；为空时首次启动随机生成 `data/.jwt_secret`，因此不要把该文件提交到版本库。默认有效期 720 分钟（`JWT_EXPIRE_MINUTES`）。

`GET /api/auth/me` 返回当前成员、门店和权限；`POST /api/auth/logout` 写退出审计。当前实现没有刷新令牌和服务端令牌黑名单：退出登录由前端清理 localStorage；令牌在有效期内仍是无状态 JWT。账号被停用、角色变更或密码重置会递增 `token_version`，旧令牌在下一次请求时立即失效（`session_revoked`）。

### 3.2 请求鉴权链

- 公开路径：`/api/health`、`/api/auth/login`，以及所有 `OPTIONS` 预检请求；非 `/api` 路径（静态页面与前端构建产物）不经过鉴权。
- 其他 `/api/*` 请求必须带 `Authorization: Bearer <token>`；`AuthMiddleware` 是纯 ASGI 中间件，在业务路由之前执行：
  1. 验签、校验 `iss/aud/exp`；
  2. 按 `sub + tid` 从 `auth.db` 读取账号与门店，校验状态、角色与 `token_version`；
  3. 把当前成员放到 `scope["state"]["auth_user"]`，把 `tid` 写入 `tenant_id`；
  4. 在 `tenant_scope(tid)` 中调用下游应用，`db.py` 的 `get_conn()` 自动打开该租户的独立库。
- 未登录或令牌失效返回 401，附带 `WWW-Authenticate: Bearer`；业务接口的 `require_admin` 对运营返回 403。
- 鉴权中间件注册在 CORS 之前，使 CORS 成为最外层；这样 401/403 响应同样带 `Access-Control-Allow-Origin`，Vite 独立开发端口能正常显示错误。

### 3.3 角色与操作身份

| 能力 | 管理员 `admin` | 运营 `operator` |
| --- | --- | --- |
| 智能服务台 / 看板 / 工单 / 质检 / 知识 / 商品 | 可用 | 可用 |
| 人工接入、回复、结单；质检复核 | 可用 | 可用 |
| 团队与权限：新增、编辑、停用成员，重置密码 | 可用 | 无权限（403） |
| 重置本店演示数据 | 可用 | 无权限（403） |

- 权限清单：管理员 `team:manage`、`demo:reset`、`service:operate`；运营只有 `service:operate`。
- 成员变更保护：不能停用或降级自己；不能移除最后一位启用中的管理员；密码至少 8 位、同时包含字母与数字；不能创建重复邮箱（全局唯一）。
- 工单接入人、人工客服显示名、质检复核人、演示数据重置记录全部取当前登录成员；聊天、工单、质检请求体不再接受 `operator/assignee/reviewer` 自报身份。
- 账号活动写入 `auth_events`，事件类型包括 `login_success`、`login_failed`、`logout`、`member_created`、`member_updated`、`demo_reset`；管理员在「团队与权限」查看最近 20 条。

### 3.4 租户隔离

- 控制面 `data/auth.db` 只存租户、成员、密码哈希、token version 和审计；业务表在 `data/tenants/<tid>.db`，两店互不可见。
- 租户 ID 只从已验证 JWT 的 `tid` 取得，接口参数不接受调用方指定租户；成员管理、团队概览和重置接口都在当前租户内操作。
- 种子租户：`zhiyu`（杭州旗舰店）、`xinan`（成都体验店）。每个租户都有 3 位顾客、5 件服装、5 笔订单、13 篇知识、3 段会话、1 张工单和 2 条质检样本。
- 管理员重置演示数据只影响当前租户库，不清空 `auth.db` 和登录审计。
- 这是单进程、每租户单 SQLite 文件的演示级隔离；它复用既有业务模块的全局连接函数，避免在 14 个工具和所有查询中手工传 `tenant_id`。生产多实例应改为 PostgreSQL 按租户 schema/行级安全 + 中心化身份服务。

## 4. 会话链路

### 4.1 请求入口

`POST /api/chat/send` 由 `chat_service.send_message` 处理。请求先经过第 3 节的鉴权中间件，业务层只操作当前租户库：

1. 校验/创建会话；没有 `session_id` 时自动新建；
2. 写入买家消息，并复制到进行中的工单；
3. 读取顾客档案、商品库、最近历史；
4. 调用 `graph.run_agent(...)`；
5. 写入 AI 消息 + `meta`（agent、intent、tool_trace、citations、商品/订单/售后/工单等）；
6. 必要时创建工单、同步 AI 回复到工单、将会话状态切为 `human`；
7. 按规则触发自动质检，并写回消息 `meta`；
8. 返回给前端。

当前是同步请求-响应，没有 SSE 流式返回；前端用「正在输入」状态提供反馈。后续可在不改动 Agent 节点的情况下将最终文本改为流式输出。

### 4.2 LangGraph 节点

`graph.py` 中的 `StateGraph` 包含：

- `router`：识别 `product` / `order` / `aftersales` / `faq` / `general` / `human`；
- `product`：商品推荐、比较、尺码、库存颜色、搭配、优惠券、知识追问；
- `order`：订单列表、订单详情、物流节点；有售后单时带出进度；
- `aftersales`：政策判断、资格校验、登记售后、重复申请拦截、超过窗口或质量争议时转人工；
- `faq`：7 天退换、洗护、发票、优惠叠加等服务政策；
- `general`：兜底说明与澄清；
- `human`：创建/复用人工工单，返回高共情、可执行的交接话术。

路由优先使用本地规则与上下文（如当前会话的人工状态、主动转人工关键词），配置了模型时可用模型辅助。每个分支都返回 `agent`、`intent`、`meta`，前端据此渲染。

### 4.3 工具层

`tools.py` 有 **14 个工具实现**：

| 工具 | 用途 |
| --- | --- |
| `search_products` | 字段加权商品检索（名称/卖点/颜色/面料等） |
| `get_product` | 精确商品查询（内部/详情用） |
| `check_stock` | 按颜色或尺码查库存，返回分仓明细 |
| `size_recommendation` | 按身高体重、版型偏好给出尺码 |
| `recommend_outfit` | 按场景给出整套搭配与总价 |
| `list_orders` | 顾客订单列表 |
| `get_order` | 精确订单查询（内部） |
| `track_logistics` | 订单物流轨迹 |
| `check_return_policy` | 售后资格与政策依据 |
| `create_return` | 创建待审核/待质检售后单 |
| `get_return_status` | 售后进度 |
| `lookup_coupon` | 优惠券查询 |
| `retrieve_knowledge` | 知识检索 + 引用 |
| `create_ticket` | 创建/复用人工工单 |

其中 12 个在 `TOOL_SCHEMAS` 中注册给 Agent；所有工具都从 SQLite 读取事实，返回结构化 `ok/summary/result`，不会直接生成无依据的库存、价格或物流信息。`tool_trace` 会随消息保存，前端服务台右侧可展开查看。

### 4.4 可选 DeepSeek

`llm.py` 使用 OpenAI 兼容的 Chat Completions 接口。启用条件：

```text
DEEPSEEK_API_KEY 非空 且 LLM_ENABLED=true
```

用途：

- 路由辅助（无法由规则明确分类时）；
- 回复润色（增加自然度，但调用前后都保留事实约束与降级）；
- 质检模型分（`QA_USE_LLM=true` 时）；默认关闭以保证结果可复现。

任何模型异常都会降级为本地草稿，不阻断主流程。

## 5. 数据模型

### 5.1 控制面 `auth.db`

| 表 | 用途 |
| --- | --- |
| `tenants` | 门店/租户 ID、名称、城市、门店类型、状态 |
| `users` | 成员邮箱、姓名、角色、bcrypt 密码哈希、启用状态、`token_version`、最近登录 |
| `auth_events` | 登录成功/失败、退出、成员新增/变更、演示重置等审计 |

账号被停用/改角色/重置密码时递增 `token_version`；不能停用或降级自己，也不能让门店失去最后一位启用中的管理员。

### 5.2 租户业务库 `data/tenants/<tid>.db`

每个租户各有 11 张业务表（另有 `sqlite_sequence`）：

| 表 | 用途 |
| --- | --- |
| `products` | 商品、卖点、尺码颜色、分仓库存 JSON |
| `customers` | 顾客档案（身高/体重/偏好/版型/会员） |
| `orders` | 订单、状态、物流轨迹、明细 JSON |
| `return_cases` | 售后单与状态 |
| `coupons` | 优惠券 |
| `knowledge_docs` | 知识文档（商品/服务） |
| `conversations` | 会话状态、意图、摘要、工单标记 |
| `messages` | 消息、角色、工具与质检 meta JSON |
| `tickets` | 人工工单、优先级、坐席、状态 |
| `ticket_messages` | 工单消息流水 |
| `qa_samples` | 质检样本、分项分、问题、复核状态 |

种子数据（`seed_data.py`）：每个租户 3 位顾客、5 件服装、5 笔订单、13 篇知识、3 段示例会话、1 张待接入工单、2 条质检样本。重置通过 `POST /api/demo/reset`（管理员），只重新灌入**当前租户**的种子数据，不删除表结构，也不影响控制面、审计和另一家门店。

## 6. 工单与人工协同

```text
AI 触发转人工 / 顾客主动转人工
        │
        ▼
create_ticket(待接入) ──▶ 工单队列
        │
        ▼
坐席接入(处理中) ──▶ 回复 / 快捷话术
        │                   │
        │                   └─▶ 原会话同步显示人工消息
        ▼
结单(已结单) ──▶ 会话恢复 AI，保留最近工单历史
```

- 工单会带上最近一段会话上下文和订单号（如果有）；
- 会话状态 `human` 时，顾客新消息继续写入工单，不重新交给 AI；
- 关闭工单后，`get_session` 保留最近工单但标记为 `closed`，服务台会显示「已结单」而不是「人工处理中」；
- 接入人、结单人、人工客服显示名取当前登录成员；`POST /api/chat/sessions/{id}/reply` 与工单回复共用同一段回复落库逻辑，消息元数据写入 `meta.type=human`，`meta.agent` 为 `人工客服 <姓名>`。

## 7. 智能质检

### 7.1 评分

`qa.score_conversation` 生成一条样本：

```text
total = 0.7 × rule_score + 0.3 × model_or_heuristic_score
```

- 规则分：准确性、合规性（不越权承诺/不泄露隐私等）、完整性、共情力、解决力等证据；
- 模型/启发式分：在未启用模型或调用失败时走本地启发式，保证稳定可演示；
- 分档：
  - `≥ 95` 优秀
  - `≥ 88` 通过
  - `≥ 76` 待复核
  - `< 76` 不合格
- 样本记录五个维度分值、问题清单、摘要、规则/模型分与权重，便于解释「为什么是这个分数」。

### 7.2 触发与复核

- 会话产生人工转接时自动质检；普通 AI 会话按消息数节奏抽样（当前为对话消息数每达到 4 的倍数）；
- 可对任意会话手动抽检；
- 人工把样本改为「已复核」或「已退回」，并填写复核意见；复核人取自当前登录成员并写入 `reviewed_by`，不采信请求体自报；
- 质检页的均分、分布与状态计数实时从数据库计算。

自动质检属于演示级抽样策略；生产可替换为按风险、金额、情绪或随机比例触发。

## 8. 知识检索

`rag.py` 是本地依赖零的检索实现：

- 中文按双字/单字切分，带停用词过滤；服务与商品文档同库；
- 仅使用 `knowledge_docs` 的内容，分数由词项命中与字段权重统计；
- 返回 `title`、`doc_id`、`category`、`score`、`snippet`；
- 对话中把 citations 一并保存在消息 meta，前端「知识依据」和知识中枢均能回溯。
- 商品知识包含尺码/颜色/库存事实；服务知识包含退换、洗护、发票、优惠券、发货等政策。

这不等同于语义向量检索：同义改写、长尾口语的召回弱于 BGE-M3/Milvus。项目刻意保留「引用可解释、零外部依赖」的边界；升级方案见文末。

## 9. 接口速览

| 分组 | 代表接口 |
| --- | --- |
| 公开 | `GET /api/health`、`POST /api/auth/login` |
| 当前账号 | `GET /api/auth/me`、`POST /api/auth/logout` |
| 系统 | `GET /api/system/status`、`GET /api/dashboard/summary` |
| 团队（管理员） | `GET /api/admin/team`、`POST /api/admin/team`、`PATCH /api/admin/team/{member_id}` |
| 顾客/商品 | `GET /api/customers`、`GET /api/customers/{id}`、`GET /api/products`、`GET /api/products/{id}` |
| 订单/售后 | `GET /api/orders`、`GET /api/returns`、`GET /api/coupons` |
| 知识 | `GET /api/knowledge`、`GET /api/knowledge/search?q=`、`GET /api/knowledge/{doc_id}` |
| 会话 | `GET/POST /api/chat/sessions`、`GET /api/chat/sessions/{id}`、`POST /api/chat/send`、`POST /api/chat/sessions/{id}/reply`、`POST /api/chat/sessions/{id}/reset` |
| 工单 | `GET /api/tickets`、`POST /api/tickets/{id}/accept`、`/reply`、`/close`、`GET /api/tickets/counts` |
| 质检 | `GET /api/qa/samples`、`GET /api/qa/samples/{id}`、`POST /api/qa/score`、`POST /api/qa/samples/{id}/review`、`GET /api/qa/counts` |
| 演示（管理员） | `POST /api/demo/reset` |

除「公开」组外，所有 `/api/*` 接口都需要 `Authorization: Bearer <token>`；鉴权失败返回 401，运营访问管理员接口返回 403。完整 OpenAPI 见运行后的 `/docs`（示例调用时仍需在 Swagger 中填写 Bearer token）。

## 10. 启动与部署

- 本机：`scripts/start.ps1`（Windows）/ `scripts/start.sh`（Linux/macOS）；
- 前端构建：`frontend/dist` 可由 Node 预构建，后端直接托管；
- 容器：`Dockerfile` 多阶段构建 + `docker-compose.yml`，通过命名卷保存 `/app/data`（包含 auth.db、tenants/ 和 .jwt_secret）；
- 配置：根目录 `.env` 由 `config.py` 读取，进程真实环境变量优先于 `.env`；`DATA_DIR` 决定控制面/租户数据位置，`JWT_SECRET` 未配置时自动生成 `data/.jwt_secret`。

**生产化注意**：当前已有演示级 JWT 登录、管理员/运营角色守卫、按租户分库和审计，但仍缺少生产身份与运维能力。若公开部署，至少需要：

1. 反向代理 + HTTPS，设置安全响应头，限制公网访问 `/docs`；
2. 接入 OIDC/企业 SSO，使用刷新令牌/令牌轮换/黑名单与 MFA；把 localStorage 令牌改为 HttpOnly/Secure Cookie 并配 CSRF 防护；
3. PostgreSQL 按租户 schema 或行级安全替换每租户 SQLite，使用连接池与备份；建立租户开通、停用、数据导出/删除流程；
4. 密钥管理（KMS / 环境平台 Secret），禁止提交 `.env` 与 `data/.jwt_secret`；配置独立的强 `JWT_SECRET`；
5. 结构化日志、指标、错误追踪和告警，网关限流与审计留痕；
6. 把鉴权/RBAC/租户隔离纳入持续回归测试，并为模型调用设置超时与预算。

## 11. 后续路线

- 身份与租户：OIDC/SSO、刷新令牌与令牌轮换/黑名单、MFA、租户自助开通/计费、更细的角色权限（如质检主管/坐席/只读）与操作级授权；
- 检索升级：BGE-M3 或云嵌入 + 向量库 + 现有 BM25 混合召回；
- 流式输出：SSE/WebSocket 传递 token 与工具事件；
- 订单/售后：接入真实电商订单中心与逆向物流；
- 质检：更多风险策略、噪音样本、抽样配置与坐席申诉；
- 客服运营：话术库、快捷回复管理、会话转接队列与 SLA；
- 多 Agent 协作：把商品、订单、售后工具暴露为受控的内部协议（如 MCP），便于横向集成。

## 12. 已知限制

- 商品/订单/知识是演示数据，不接真实交易系统；
- 中文检索采用字符 n-gram + BM25，不是语义向量检索；
- 同步响应而非流式响应；
- 登录鉴权是演示级：JWT 保存在 localStorage，无刷新令牌/服务端令牌黑名单/MFA/SSO；除账号、角色、密码变更使 `token_version` 失效外，退出登录不会使已签发令牌立即失效。演示账号密码公开，仅用于本地演示；
- 只有管理员/运营两级角色，没有更细的坐席、质检主管、只读等角色与对象级授权；
- 租户隔离按「每租户一个 SQLite 文件」实现，适合单进程；不适合多实例与高并发；
- 质检分是启发式/规则组合，不应直接作为真实绩效唯一依据；
- Docker 配置已提供，但当前开发环境 Docker daemon 不可用，未做容器内实测。

这些限制在 README 中也明确标注，避免把演示版能力误当作生产级承诺。
