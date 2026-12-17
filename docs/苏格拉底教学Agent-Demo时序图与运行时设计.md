# 苏格拉底教学 Agent Demo：完整对话时序图与运行时设计

> **目标栈**：Vue 3 + `@ai-sdk/vue`（Vercel AI SDK v6）｜FastAPI + `pydantic-ai-slim`（`VercelAIAdapter`）+ `pydantic-ai-harness[coder]`｜DeepSeek 官方模型｜阿里云 Agent Sandbox（内置 `code-interpreter-v1`，无需自定义镜像）｜Logfire（OTel）｜PostgreSQL｜阿里云 FC 3.0（Serverless）

---

## 一、领域模型与核心设计要点（全面采用框架原生能力）

### 1.1 业务层级与数据库分工

```text
User (开放注册/登录, JWT)
  └── Project (1 个项目绑定 1 个独立云端沙盒 projects.sandbox_id)
        ├── Conversation #1 (PostgresConversationStore, scope = str(project.id))
        ├── Conversation #2 (共享同一个 project.sandbox_id)
        └── ...
```

- **业务表（Alembic + SQLAlchemy 管理，仅 2 张）**：
  - `users`：`id (UUID PK)`、`username (UNIQUE)`、`password_hash`、`created_at`
  - `projects`：`id (UUID PK)`、`user_id (FK → users.id, INDEX)`、`name`、`sandbox_id (NULLABLE)`、`created_at`、`updated_at (INDEX)`
- **Agent 运行态表（框架自动管理，零自建表）**：
  - `PostgresConversationStore`：管理每个项目下的多会话（`scope = str(project.id)`）、只追加消息树、`revision` 乐观锁、`deferred_tool_requests` 挂起状态；
  - `PostgresStepStore`（`StepPersistence`）：管理每次 Run 的步骤快照、事件日志与工具副作用账本。

### 1.2 核心能力速览

| 能力模块 | 框架原生实现机制 | 适配 FC 3.0 Serverless 的关键处理 |
|---|---|---|
| **用户认证与项目隔离** | 开放注册/登录（`scrypt` 哈希 + JWT Bearer）+ `projects` 归属校验 | 每个会话接口先校验 `project.user_id == current_user.id`，再在 `scope=str(project.id)` 下操作 `ConversationStore` |
| **流式对话协议** | 前端 `@ai-sdk/vue` `Chat` ↔ 后端 `VercelAIAdapter(sdk_version=6)` SSE | 服务端托管历史（`manage_message_history="server"` + `conversation_store`），API 路由层返回 `StreamingResponse` |
| **对话历史与并发控制** | `pydantic-ai-harness` 原生 **`PostgresConversationStore`**（只追加日志 + `revision` 乐观锁） | 单一事实源（`ModelMessage` 只增不删，上下文压缩不丢前端旧消息）；前端历史通过 `VercelAIAdapter.dump_messages(..., sdk_version=6)` 实时转换，工具显隐用 `ui_visibility` 控制 |
| **苏格拉底追问** | `Agent("deepseek:deepseek-chat", instructions=..., deps_type=...)` | `Agent` 为进程级无状态单例，懒加载缓存；每次请求注入新的 `Deps` |
| **HITL 出题验证** | Pydantic AI 原生 **Deferred Tool**（`ExternalToolset` / `CallDeferred`）+ 前端 `chat.addToolOutput(...)` | **出题即结束本次 HTTP 流**，挂起状态由 `PostgresConversationStore` 落库，FC 实例可立即释放/缩容；学生作答后触发下一次请求续跑（不用会阻塞进程的 `AskUser`） |
| **按项目隔离的云端沙盒** | `pydantic-ai-harness` 原生 **`E2BSandbox(template="code-interpreter-v1")`** + **`Coder`** | `projects.sandbox_id` 持久化项目唯一沙盒 ID；该项目下所有会话通过 `workspace` 共享并复用同一阿里云 Agent Sandbox 实例 |
| **Run 检查点与中断自愈** | `pydantic-ai-harness` 原生 **`StepPersistence(PostgresStepStore)`** + `CancellationToken` | 步骤快照、操作日志与工具副作用账本由 `StepPersistence` 在工具结算边界自动落库；取消/异常中断由 `pydantic-ai` 2.81+ 原生 `state='interrupted'` 自动修复 |
| **可观测性** | `logfire.configure()` + `logfire.instrument_pydantic_ai()` + `logfire.instrument_fastapi(app)` | 每次 SSE 流结束在 `finally` 中显式调用 `logfire.force_flush()`，防止 FC 冻结容器丢失 Span |

---

## 二、时序图 1：完整主流程（鉴权 → 项目共享沙盒 → HITL 出题挂起 → 作答续跑）

下面展示一次完整的教学交互闭环，跨越 **两次 HTTP SSE 请求**（因为 HITL 等待学生思考作答期间不占用 FC 实例连接）：

```mermaid
sequenceDiagram
    autonumber
    actor Student as 学生
    participant Vue as Vue 前端 (@ai-sdk/vue v6)
    participant FC as 阿里云 FC 3.0 (FastAPI + VercelAIAdapter)
    participant PG as PostgreSQL (业务表 + ConversationStore/StepStore)
    participant Agent as Pydantic AI Agent (DeepSeek + Coder + E2BSandbox)
    participant Sandbox as 阿里云 Agent Sandbox (按项目隔离)
    participant Logfire as Logfire (OTel 可观测)

    %% ========== 第一阶段：提问 + 沙盒演示 + 苏格拉底追问 + HITL 出题 ==========
    rect rgb(239, 246, 255)
        Note over Student,Logfire: 阶段 A（Turn 1）：鉴权并定位项目沙盒 → Coder 运行代码 → 发起 HITL 随堂题并挂起
        Student->>Vue: 在项目 P 的会话 C1 输入："TCP 滑动窗口怎么计算的？帮我写段代码演示"
        Vue->>FC: POST /api/v1/projects/{project_id}/conversations/{conv_id}/chat (Bearer JWT)
        FC->>Logfire: 开启 FastAPI & Agent OTel Span (user_id, project_id, conversation_id)

        FC->>PG: 1. 校验 JWT 与 project.user_id == current_user.id，读取 project.sandbox_id
        FC->>PG: 2. PostgresConversationStore.load(conv_id, scope=str(project_id))
        PG-->>FC: Conversation (历史 ModelMessage[] + revision)

        FC->>Agent: adapter.run_stream(conversation_store, conversation_id, workspace=project.sandbox_id, cancel_token, usage_limits=25)
        Agent->>Logfire: 记录 LLM Request Span (Step 0)
        Agent-->>Agent: DeepSeek 决定先写并运行演示脚本

        %% 通过原生 Coder + E2BSandbox 执行代码与命令
        Agent->>Sandbox: Coder 工具写文件并执行 Python / Shell (E2BSandbox 自动创建或重连项目沙盒)
        Note right of Sandbox: 首次按 template="code-interpreter-v1" 创建并回写 projects.sandbox_id<br/>同项目下会话 C1/C2 均复用此沙盒，文件与环境互通
        Sandbox-->>Agent: stdout / stderr / exit_code
        Agent->>PG: StepPersistence (PostgresStepStore) 自动落库 Step 快照与事件日志
        Agent-->>FC: SSE: tool-input-available & tool-output-available
        FC-->>Vue: 流式渲染「沙盒执行卡片」

        %% 苏格拉底讲解 + HITL 出题
        Agent->>Logfire: 记录 LLM Request Span (Step 1)
        Agent-->>FC: SSE: text-delta (苏格拉底引导讲解与追问)
        FC-->>Vue: 实时打字机渲染文字

        Note over Agent,FC: Agent 决定检验学生理解，调用 HITL 外部工具 ask_understanding_quiz
        Agent-->>FC: 触发 DeferredToolRequests (暂停 Run，不执行后端函数)
        FC->>PG: PostgresConversationStore.save (追加本轮消息 + 挂起的 DeferredToolRequests, scope=str(project_id))
        FC->>Logfire: finally: logfire.force_flush() (防 FC 冻结丢 Span)
        FC-->>Vue: SSE: tool-input-available (ask_understanding_quiz) + finish (HTTP 流结束)
        Vue-->>Student: 渲染交互式出题卡片 (题干 / 选项 / 理由输入框)，等待作答
    end

    %% ========== 第二阶段：学生作答 + HITL 续跑 ==========
    rect rgb(240, 253, 244)
        Note over Student,Logfire: 阶段 B（Turn 2）：学生提交答案 → 回传 ToolOutput → Agent 点评并继续追问
        Student->>Vue: 选择选项 B 并填写理解理由，点击「提交答案」
        Vue->>Vue: chat.addToolOutput({ tool: "ask_understanding_quiz", toolCallId, output })
        Vue->>FC: POST /api/v1/projects/{project_id}/conversations/{conv_id}/chat (Bearer JWT)
        FC->>Logfire: 开启新一轮 Span (关联同一 conversation_id)

        FC->>PG: 校验项目归属 + PostgresConversationStore.load(conv_id, scope=str(project_id))
        PG-->>FC: 含挂起 DeferredToolRequests 的 Conversation
        FC->>FC: VercelAIAdapter.build_run_input 提取 DeferredToolResults

        FC->>Agent: adapter.run_stream(conversation_store, conversation_id, deferred_tool_results, workspace=project.sandbox_id)
        Note right of Agent: Pydantic AI 将学生作答自动配对为 ToolReturnPart 喂给 DeepSeek
        Agent->>Logfire: 记录 LLM Request Span (评估学生理解)
        Agent-->>FC: SSE: text-delta (肯定正确点 / 针对误区继续苏格拉底追问)
        FC-->>Vue: 实时流式渲染点评与下一轮追问

        FC->>PG: PostgresConversationStore.save (追加点评与追问)
        FC->>Logfire: finally: logfire.force_flush()
        FC-->>Vue: SSE: finish
        Vue-->>Student: 展示完整点评与追问
    end
```

---

## 三、时序图 2：Run 护航流程（并发冲突 / 主动停止 / FC 异常强杀恢复）

> [!NOTE]
> **全部依赖框架原生机制，零自定义修复代码**：
> 1. **并发写冲突**：`PostgresConversationStore` 通过 `revision` 乐观锁自动抛出 `ConversationConflict`（路由层映射为 HTTP 409），配合前端发送期间禁用按钮防抖；
> 2. **取消 / 异常中断**：`pydantic-ai` 2.81+ 自动给未完成消息标上 `state='interrupted'`，下次运行时由框架内置 `_repair_interrupted_tail` 自动补齐（且原生区分合法挂起的 HITL `DeferredToolResults`）；
> 3. **FC `SIGKILL` 强杀**：由于 `PostgresConversationStore` 仅在 Run 结束/取消时追加落库，且 `StepPersistence` 只在工具结算边界拍快照，主会话日志天然不会被半截工具调用污染，下次请求直接无缝继续。

```mermaid
sequenceDiagram
    autonumber
    participant Vue as Vue 前端
    participant FC as FC 3.0 (FastAPI + VercelAIAdapter)
    participant PG as PostgreSQL (ConversationStore / StepStore)
    participant Agent as Pydantic AI Agent

    %% 场景 1：并发写冲突
    rect rgb(254, 242, 242)
        Note over Vue,PG: 场景 1：多端/多实例并发写同一会话（乐观锁兜底）
        Vue->>FC: POST /api/v1/projects/{project_id}/conversations/{conv_id}/chat (请求 #2)
        FC->>PG: PostgresConversationStore.save 校验 revision
        PG-->>FC: revision 已被请求 #1 更新 -> 抛出 ConversationConflict
        FC-->>Vue: HTTP 409 Conflict ("会话已更新，请刷新后重试")
    end

    %% 场景 2：用户主动点击「停止生成」
    rect rgb(255, 251, 235)
        Note over Vue,Agent: 场景 2：用户点击「停止生成」（优雅取消）
        Vue->>FC: 客户端中断 SSE 或触发取消
        FC->>FC: cancel_token.cancel()
        FC->>Agent: Pydantic AI 捕获 CancellationToken 中止循环 (标记 state='interrupted')
        Agent-->>FC: 触发 on_cancel 回调
        FC->>PG: PostgresConversationStore.save 追加已生成的半截消息
        FC-->>Vue: 结束流（下次运行由框架自动修复中断尾）
    end

    %% 场景 3：FC 超时 / OOM 强杀后的下次恢复
    rect rgb(245, 243, 255)
        Note over Vue,PG: 场景 3：上一次 Run 被 FC SIGKILL 强杀，下一次请求自动恢复
        Vue->>FC: POST /api/v1/projects/{project_id}/conversations/{conv_id}/chat (用户发 "继续")
        FC->>PG: PostgresConversationStore.load 读取上一轮干净的追加日志
        FC->>Agent: 正常 run_stream（如需审计上次中途步骤，可查 StepPersistence 快照）
    end
```

---

## 四、时序图 3：按项目隔离的阿里云 Agent Sandbox（原生 `E2BSandbox` + `Coder`）

同一项目下的所有会话（C1、C2…）共享同一个 `projects.sandbox_id`，不同项目之间沙盒完全隔离：

```mermaid
sequenceDiagram
    autonumber
    participant FC as FastAPI Chat Service
    participant PG as PostgreSQL (projects.sandbox_id)
    participant E2B as E2BSandbox + Coder (Harness 内置)
    participant Aliyun as 阿里云 Agent Sandbox (E2B API)

    FC->>PG: 查询当前 project.sandbox_id
    alt 项目已有 sandbox_id
        FC->>E2B: run_stream(..., workspace=WorkspaceRef(project.sandbox_id))
        E2B->>Aliyun: 自动重连该项目沙盒并续期（若已过期则按 template 重建并更新 projects.sandbox_id）
    else 项目首次触发沙盒
        FC->>E2B: run_stream(..., workspace="new")
        E2B->>Aliyun: 按 template="code-interpreter-v1" 创建新沙盒
        Aliyun-->>E2B: 返回新 sandbox_id
        FC->>PG: 更新 projects.sandbox_id = 新 sandbox_id
    end

    Note over E2B,Aliyun: 该项目下新建会话 C2 时，同样读取 projects.sandbox_id，直接共享 C1 写过的文件与运行环境
```

---

## 五、手敲 Demo 的关键代码契约备忘

1. **最小依赖（`pyproject.toml`）**
   ```toml
   dependencies = [
     "fastapi[standard]>=0.120.0",
     "sqlalchemy[asyncio]>=2.0.0",
     "asyncpg>=0.30.0",
     "alembic>=1.14.0",
     "pydantic-settings>=2.10.0",
     "httpx>=0.28.0",
     "pyjwt>=2.10.0",
     "pydantic-ai-slim[openai,ui,logfire]>=2.68.0",
     "pydantic-ai-harness[coder]>=0.81.0",
     "e2b>=2.50.0",
   ]
   ```
2. **DeepSeek 官方模型初始化**
   - 配置 `DEEPSEEK_API_KEY`，使用 `OpenAIChatModel("deepseek-chat", provider=DeepSeekProvider(api_key=settings.deepseek_api_key))`。
3. **Logfire + FC 3.0 防丢追踪**
   - 启动时（FastAPI `lifespan`）：`logfire.configure(token=settings.logfire_token)` → `logfire.instrument_pydantic_ai()` → `logfire.instrument_fastapi(app)`。
   - 每次流式响应结束的 `finally` 里务必执行：`await asyncio.to_thread(logfire.force_flush)`。
4. **阿里云 Agent Sandbox（原生 `E2BSandbox` + `Coder`）**
   - 环境变量：`E2B_API_KEY`、`E2B_API_URL=https://api.<region>.sandbox.aliyuncs.com`、`E2B_DOMAIN=<region>.sandbox.aliyuncs.com`。
   - 在 `Agent(..., capabilities=[E2BSandbox(template="code-interpreter-v1", sandbox_timeout=600), Coder()])` 即可获得完整沙盒与代码执行工具；项目下多会话共享 `projects.sandbox_id`。
5. **会话历史与步骤快照（原生 `PostgresConversationStore` + `StepPersistence`）**
   - `PostgresConversationStore` 按 `scope = str(project.id)` 隔离各项目会话，支持传单连接（`connection=conn`）或小连接池（`pool=pool`）；历史回放用 `VercelAIAdapter.dump_messages(conversation.messages, sdk_version=6)` 实时转换为前端 `UIMessage[]`，工具显隐用 `ui_visibility`（`'public'` / `'redacted'` / `'private'`）控制。
   - `StepPersistence(store=PostgresStepStore(pool, table="step_persistence"), agent_name="socratic_tutor")` 挂到 `Agent(..., capabilities=[...])` 自动落库步骤快照与事件日志。
   - ⚠️ `pydantic-ai-harness==0.81.0` 实测注意：`step_persistence/__init__.py` 与 `conversation_store/__init__.py` 顶层会导入 `_mongo.py`（依赖 `pymongo`），若不装 `pymongo`，直接从子模块 `_postgres` / `_capability` 导入。
6. **HITL 出题工具与前端 `addToolOutput`**
   - 后端将 `ask_understanding_quiz` 定义为外部/延迟工具（`ExternalToolset` 或在工具内 `raise CallDeferred`），配合 `VercelAIAdapter(..., sdk_version=6)`。
   - Vue 前端用 `shallowRef(new Chat(...))`（切记不要用 `ref()` 代理 ES 私有字段），渲染 `part.type === 'tool-ask_understanding_quiz'` 为交互式题卡，提交时调用 `chat.addToolOutput({ tool: 'ask_understanding_quiz', toolCallId: part.toolCallId, output: ... })` 自动续跑对话。
