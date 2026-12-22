# 织语 ZHIYU · 服装智能电商客服平台

> 让每一次对话，都合身。

一个可实际运行、可现场演示的服装电商智能客服平台：把选品、尺码、库存、搭配、优惠、订单物流、退换售后、人工协同、智能质检和知识溯源，串成同一条可观察的服务链路。

平台以 LangGraph StateGraph 编排顾客服务流程，内置商品、订单、售后、FAQ、通用与人工六类服务节点。**不依赖在线大模型也能完成全流程**，配置 DeepSeek 后会自动增加回复润色与质检辅助。

![织语 · 智能服务台](screenshots/chat.png)

## 亮点

- **前端**：Vue 3 + Vite 登录页与七个工作台，适配桌面、1366×768 笔记本和 390px 移动端。
- **权限**：JWT 登录、管理员/运营两种角色、前端按角色导航；后端中间件统一校验请求，操作身份取自登录态。
- **租户隔离**：多租户采用「每店独立 SQLite 业务库 + 共享 auth.db 控制面」，登录令牌的 `tid` 决定本次请求可访问的数据库；访问其他门店的数据会被后端拒绝或不可见。
- **服务闭环**：AI 服务台 → 商品卡/订单/物流 → 售后登记 → 转人工工单 → 坐席接入、回复、结单 → 质检抽检、人工复核，全流程写入 SQLite。
- **可解释**：每轮回复带 `tool_trace`、知识引用、商品依据；质检保留规则分、模型分、五个维度、问题清单和复核记录。
- **可离线演示**：没有 `DEEPSEEK_API_KEY` 时自动进入确定性规则模式，10 个后端集成测试与 17 步浏览器端到端验证均通过。
- **可落地部署**：同源 FastAPI 托管构建后的前端，提供 PowerShell 一键启动脚本、Linux/macOS 启动脚本和 Docker 多阶段构建。

## 功能地图

| 工作台 | 能做什么 |
| --- | --- |
| 智能服务台 | 三位示例顾客档案；商品推荐、尺码建议、库存/颜色查询、整套搭配、优惠券、7 天退换规则、订单与物流、售后登记、转人工；右侧显示顾客档案、工具轨迹、知识依据与工单状态 |
| 服务看板 | 在管会话、未完工单、质检均分、服务资产；最近会话、人工交接、质检脉搏、本季衣橱 |
| 人工工单 | 待接入/处理中/已结单队列；接入、回复、快捷话术、结单；人工消息同步回原会话 |
| 智能质检 | 规则 70% + 模型/启发式 30% 的 0–100 分；五个维度；待复核/已复核/已退回；人工复核意见；可手动抽检任意会话 |
| 知识中枢 | 13 篇商品/服务知识；BM25 检索；来源文档、标签、更新时间与检索引用 |
| 商品陈列 | 5 件服装；分类、搜索、排序；详情弹窗含尺码/颜色/分仓库存；可一键让造型顾问接着聊 |
| 团队与权限 | 仅管理员：本店成员、管理员/运营角色、账号启停、密码重置、成员创建、最近账号活动与审计 |

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vue 3.5、Vite 8、原生 CSS 设计系统、自绘 SVG 图标、Hash 路由；JWT 保存在 localStorage，401 自动回登录页 |
| 后端 | FastAPI、Pydantic v2、Uvicorn、LangGraph StateGraph、纯 ASGI 鉴权中间件 |
| 鉴权 | PyJWT（HS256）+ bcrypt；管理员/运营两级角色；JWT 内包含用户、租户、角色和 token version |
| AI 编排 | 1 个 router + 商品 / 订单 / 售后 / FAQ / 通用 / 人工 6 个处理节点；12 个注册工具 schema、14 个工具实现 |
| 数据 | 控制面 `auth.db`（租户/成员/审计）+ 每租户独立 SQLite（WAL）；首次启动自动建表并写入种子数据 |
| 检索 | 零外部依赖的本地 BM25 检索 + 中文分词，返回可回溯引用 |
| 可选模型 | DeepSeek Chat（回复润色/质检辅助）；不配置 key 时完整可用 |
| 测试 | pytest + FastAPI TestClient（10 项）；Vite 构建；Playwright/Chrome 17 步端到端验证与截图 |

## 快速开始

### 环境要求

- Python **3.11+**（在当前机器用 3.12.10 验证）
- Node.js **22+**（在当前机器用 24.19.0 验证，`frontend/dist` 已预先构建）
- Windows、macOS 或 Linux；推荐现代浏览器（Chrome / Edge）

### 方式 A：Windows 一键启动（推荐）

在项目根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Install
```

`-Install` 会创建 `.venv`、安装 `backend/requirements.txt` 和前端依赖；已存在 `frontend/dist` 时直接使用预构建产物。之后再次启动只需：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

其他参数：

```powershell
# 修改端口
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Port 8010

# 不用浏览器自动打开
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -NoBrowser

# 重新构建前端
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Build
```

默认访问地址：**http://127.0.0.1:8000**

若本机已有全局 Python 依赖且清楚依赖来源，也可不建虚拟环境，直接运行 `scripts\start.ps1`。

### 演示账号与登录

打开 <http://127.0.0.1:8000> 会先进入登录页；可手动输入邮箱密码，也可点击「一键体验」快速进入。两个门店的账号与密码如下（仅用于本地演示）：

| 门店（租户） | 角色 | 姓名 | 邮箱 | 密码 |
| --- | --- | --- | --- | --- |
| 杭州旗舰店 `zhiyu` | 管理员 | 闻笙 | `admin@zhiyu.demo` | `Admin@123456` |
| 杭州旗舰店 `zhiyu` | 运营 | 顾念 | `ops@zhiyu.demo` | `Ops@123456` |
| 成都体验店 `xinan` | 管理员 | 林屿 | `admin@xinan.demo` | `Admin@123456` |
| 成都体验店 `xinan` | 运营 | 程澄 | `ops@xinan.demo` | `Ops@123456` |

- **管理员**：使用全部客服、工单、质检、知识、商品工作台；可进入「团队与权限」创建/停用成员、调整角色、重置密码；可重置本店演示数据。
- **运营**：使用智能服务台、服务看板、人工工单、智能质检、知识中枢、商品陈列；不能进入团队管理，也不能重置演示数据。前端会隐藏入口，后端同时返回 403，不是只做界面隐藏。
- 人工回复、工单接入与结单、质检复核所记录的操作人，均取自当前登录账号；质检复核人直接写入数据库，不信任请求体自报。
- 登录令牌默认 720 分钟有效。账号被停用、角色调整或密码重置后，旧令牌立即失效（`token_version` 校验）；退出登录会清理浏览器令牌并记录审计事件。
- 两个门店使用**各自独立的业务数据库**。登录后只能看到本店的会话、工单、质检、知识、成员和审计；切换门店必须重新登录对应账号。

![织语 · 登录页](screenshots/login.png)

![织语 · 团队与权限](screenshots/team.png)

> 第一次启动会自动创建 `data/auth.db` 和 `data/tenants/<tenant_id>.db`，并写入种子数据。控制面只保存账号与审计信息，每个门店的会话、工单、质检、知识、商品和成员数据都在各自独立的租户库中。

### 方式 B：手动启动

```powershell
# 1. 后端依赖与虚拟环境
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 2. 前端依赖与构建（项目已带 frontend/dist，可跳过）
Set-Location frontend
npm install
npm run build
Set-Location ..

# 3. 环境变量（可选；不配置也可离线运行）
Copy-Item .env.example .env

# 4. 启动
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 <http://127.0.0.1:8000>。接口文档在 <http://127.0.0.1:8000/docs>。

### 方式 C：Docker（可选）

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

镜像内会构建前端、安装后端依赖，并用命名卷持久化 `/app/data`。**本机当前未启动 Docker daemon，因此容器路径尚未实测**；已实测的是方式 A/B 的直接运行和构建。若使用默认演示数据，首次启动由应用自动初始化，不需要额外执行种子脚本。

### 前端独立开发

先启动后端（8000），再执行：

```powershell
Set-Location frontend
npm run dev
```

Vite 开发服务器在 <http://127.0.0.1:5173>，`/api` 会代理到 8000 端口。

## 5 分钟演示脚本

每个门店的种子数据包含 3 位顾客、5 件服装、5 笔订单、13 篇知识、3 段示例会话、1 张待接入工单和 2 条质检样本。

0. **登录与权限（30 秒）**
   - 进入登录页，先用 `admin@zhiyu.demo` / `Admin@123456` 登录，默认落在「服务看板」。
   - 打开「团队与权限」，查看 2 位成员与账号活动；演示新增成员、停用账号或调整角色。
   - 用另一浏览器窗口 / 无痕窗口登录 `ops@zhiyu.demo` / `Ops@123456`，观察「团队与权限」与「重置本店演示数据」入口消失；直接访问 `#/team` 会被前端带回避，`GET /api/admin/team` 返回 403。
   - 再登录 `admin@xinan.demo`，确认只能看到成都体验店的会话、商品、成员和审计，看不到杭州旗舰店的数据。
1. **智能服务台 · 商品咨询**
   - 进入「智能服务台」，默认顾客「林小满」，点击建议语「我 165cm、52kg，通勤衬衫怎么选？」或手动输入。
   - 观察回复中的商品卡、尺码理由、右侧「本轮服务轨迹」和「知识依据」。
   - 追问「这个蓝色会不会显黑？」，验证多轮上下文和同类商品承接。
2. **智能服务台 · 订单与售后**
   - 切换到「苏禾」，输入「帮我查一下最近一笔订单到哪了」，查看订单卡和物流节点。
   - 输入「收到的大衣袖子起球，想申请换货，订单号 ZY20261217004」，观察售后政策、资格校验和售后单号。
   - 输入「我要转人工」，生成工单 TKT 编号，联系右侧人工协同卡。
3. **人工工单 · 人机协同**
   - 进入「人工工单」，选中新建工单，点击「接入会话」，输入回复并发送，观察原会话同步出现人工消息。
   - 点击「结单」，再回智能服务台重新打开该会话，可看到工单已结单状态。
   - 用运营账号操作时，工单接入人、人工消息和原会话中的客服名都会显示为当前登录成员。
4. **智能质检 · 抽检与复核**
   - 进入「智能质检」，查看 46.3 与 94.1 两条样本，或点击「手动抽检」选择任意会话。
   - 在样本详情中填写复核意见，分别尝试退回、待复核、确认通过；复核记录会带上当前登录成员。
   - 点击顶部「刷新」查看分布和均分变化。
5. **知识中枢 · 检索溯源**
   - 搜索「7 天无理由」「尺码怎么选」「真丝洗护」，查看命中文档和引用。
   - 打开一篇商品知识，查看商品库、尺码/库存与引用摘要。
6. **商品陈列 · 选品闭环**
   - 搜索「大衣」，打开详情弹窗查看分仓库存，点击「问问造型顾问」跳回对话并自动发起该商品问题。
7. **重置演示数据（管理员）**
   - 点击左下角「重置本店演示数据」，确认后只重置当前门店的业务种子，不影响另一家门店；登录审计保留。

> 所有商品图均为本地静态资源（`frontend/public/products/*.jpg`），不依赖外部图片服务。

## 架构

```text
浏览器（Vue 3 SPA + localStorage JWT）
  │  Authorization: Bearer <token>
  ▼
FastAPI（同源托管 frontend/dist，/api/*）
  │
  ├─ AuthMiddleware（纯 ASGI）：验签 → 查账号/门店 → 解析 tid → tenant_scope
  │     ├─ data/auth.db ← 租户 / 成员 / 登录与变更审计
  │     └─ data/tenants/<tid>.db ← 本店的全部业务数据
  │
  ├─ chat_service ── LangGraph StateGraph
  │     router → product / order / aftersales / faq / general / human
  │     14 个工具：商品、库存、尺码、搭配、优惠券、订单、物流、售后、
  │     工单、知识检索
  │     可选 DeepSeek：意图辅助 / 回复润色 / 质检辅助
  │
  ├─ QA（规则 70% + 模型/启发式 30%）
  ├─ tickets（人工接入、回复、结单）
  └─ 每租户 SQLite ← 商品 / 顾客 / 订单 / 售后 / 知识 / 会话 / 工单 / 质检
```

更完整的路由、状态、数据模型和质量门槛见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)；逐步演示话术见 [docs/DEMO.md](docs/DEMO.md)。

## 配置

复制 `.env.example` 为 `.env` 后按需修改：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 空 | 留空即离线模式；填写后解锁 DeepSeek 润色/辅助 |
| `MODEL_NAME` | `deepseek-chat` | DeepSeek 模型名 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI 兼容端点 |
| `LLM_ENABLED` | `true` | 有 key 时才生效；设为 `false` 可强制离线 |
| `QA_USE_LLM` | `false` | 质检是否发模型二次评分；默认关闭，结果可复现 |
| `DATA_DIR` | 项目根目录 `data/` | 控制面、租户库与 JWT 密钥的父目录；Docker 中为 `/app/data` |
| `JWT_SECRET` | 空 | 留空时首次启动生成 `data/.jwt_secret`；生产环境应显式配置强随机值 |
| `JWT_EXPIRE_MINUTES` | `720` | 登录令牌有效期（分钟） |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | `start.sh` 使用；`start.ps1` 用 `-Port` 参数 |
| `CORS_ORIGINS` | 本地 5173/3000 | 前后端分离开发时的允许来源；生产同源可留默认 |

> 默认情况下无需任何 API key：商品/库存/订单/售后/工单/质检/知识全部走本地规则与数据库。DeepSeek 是增强项，不是运行前提。

## 测试与验证

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
pytest
```

当前结果：**10 passed**。覆盖：

- 公开健康检查与受保护接口的 JWT 强制校验：无令牌 401、错误密码 401、有效令牌通过；
- 登录响应包含租户、角色、权限；账号停用、角色变更、密码重置后旧令牌失效；
- 种子数据、看板摘要与租户上下文；
- 商品检索、库存结构、知识检索与引用；
- 多轮商品对话（商品卡、工具轨迹、质检触发）；
- 售后换货登记；
- 转人工 → 待接入 → 接入 → 回复 → 结单 → 会话恢复 AI，且回复人来自登录态；
- 质检手动抽检、复核人来自登录态、计数更新；
- 管理员创建/编辑/停用成员与权限边界：运营访问 `/api/admin/team`、`/api/demo/reset` 均返回 403，管理员成功；
- 跨租户隔离：杭州与成都的会话、成员互不可见；管理员只重置本店数据。

浏览器端到端验证（Playwright + Chrome，隔离临时数据库，17/17 步通过，0 控制台错误、0 页面错误、0 失败请求）：

- 管理员手动登录、JWT 刷新后保持登录、退出登录清理令牌；
- 新增成员并使用一次性密码登录、运营角色隐藏入口、`#/team` 路由守卫、后端 403；
- 跨门店成员不可见、切换门店需重新登录；
- 工单接入/回复人、质检复核人、人工客服消息均显示当前登录成员；
- 商品搜索、弹窗、CTA → 对话、知识搜索、会话 URL 更新；
- 1440×1000、1366×768 与 390×844 布局；移动端登录、顶栏与侧栏抽屉可用，无横向溢出。

> 浏览器端到端脚本依赖本机 Chrome 与 `playwright-core`，不随运行依赖安装；运行项目本身不需要 Node 服务或浏览器自动化工具。

前端构建：

```powershell
Set-Location frontend
npm run build
```

产物输出到 `frontend/dist`，后端同源托管；不启动 Node 服务也能演示。

## 目录结构

```text
ZhiYuCS/
├─ backend/
│  ├─ app/                 FastAPI、鉴权中间件、LangGraph、工具、检索、质检、工单、种子数据
│  ├─ tests/               pytest 集成测试（含租户隔离与角色守卫）
│  ├─ requirements.txt     运行依赖（含 PyJWT / bcrypt）
│  └─ requirements-dev.txt 测试依赖
├─ frontend/
│  ├─ src/components/      图标、RichText、ScoreRing、ProductCard、ProductModal
│  ├─ src/views/           登录页 + 7 个工作台（含团队与权限）
│  ├─ src/lib/             auth 状态/API、文案/工具/Toast
│  ├─ public/products/     本地商品图片
│  └─ dist/                预构建前端（由后端直接托管）
├─ data/
│  ├─ auth.db              控制面：租户 / 成员 / 审计（首次启动自动生成）
│  ├─ tenants/<tid>.db     每租户独立业务库
│  └─ .jwt_secret          未配置 JWT_SECRET 时自动生成的签名密钥（勿提交）
├─ docs/                   架构说明、演示脚本
├─ scripts/                start.ps1 / start.sh
├─ screenshots/            页面截图
├─ Dockerfile / docker-compose.yml
├─ .env.example
└─ README.md
```

## 设计说明

- **服务编排**：以 LangGraph StateGraph 作为对话状态机，由 router 分发到商品、订单、售后、FAQ、通用和人工六个处理节点。
- **工具调用**：共实现 14 个服装电商工具、注册 12 个工具 schema；商品详情、尺码推荐、库存、搭配、优惠券、订单、物流、售后、工单和知识检索都可在对话中调用。
- **知识检索**：采用本地 BM25 + 中文分词，返回可回溯引用，不依赖外部向量服务。
- **业务数据**：控制面 `auth.db` 保存租户、成员与审计，每家门店使用独立 SQLite 业务库（WAL）；首次启动自动建表并写入种子数据。
- **模型增强**：DeepSeek 为可选项，用于回复润色和质检辅助；不配置 key 时，规则与本地数据仍可完成完整演示。
- **前端体验**：Vue 3 + Vite + 原生 CSS 设计系统，包含登录页与七个工作台；适配桌面、笔记本和移动端。
- **质检机制**：规则引擎 70% + 模型/启发式 30%，提供五个评分维度、问题清单和人工复核记录。
- **部署形态**：FastAPI 同源托管构建产物，提供 PowerShell/Bash 启动脚本与 Dockerfile。

**当前边界**：当前版本定位为可在本机运行和演示的多 Agent 客服平台，已包含可用的 JWT 登录、管理员/运营角色守卫、两门店数据隔离和账号活动审计。令牌保存在浏览器 localStorage，尚未提供刷新令牌、服务端令牌黑名单、MFA 或 OIDC/SSO；租户与成员管理采用演示级实现，权限粒度覆盖团队管理、演示数据重置和成员级写操作。每个租户使用独立 SQLite，适合单进程演示；多实例部署时可替换为集中式数据库，并补充集中鉴权、限流和密钥管理。项目尚未接入真实支付、物流、退换接口，也未包含 Redis/消息队列、对象存储、生产级监控告警和网关反向代理。

## 文档

- [架构说明](docs/ARCHITECTURE.md)
- [现场演示脚本](docs/DEMO.md)

---

**版本**：1.0.0 · 织语 ZHIYU
