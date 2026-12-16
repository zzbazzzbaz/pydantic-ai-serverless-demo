# 苏格拉底教学 Agent Demo：完整对话时序图与运行时设计

> **目标栈**：Vue 3 + `@ai-sdk/vue`（Vercel AI SDK v6）｜FastAPI + `pydantic-ai-slim`（`VercelAIAdapter`）｜DeepSeek 官方模型｜阿里云 Agent Sandbox（内置 `code-interpreter-v1`，无需自定义镜像）｜Logfire（OTel）｜PostgreSQL｜阿里云 FC 3.0（Serverless）

---

## 一、核心设计要点速览

| 能力模块 | 实现机制 | 适配 FC 3.0 Serverless 的关键处理 |
|---|---|---|
| **流式对话协议** | 前端 `@ai-sdk/vue` `Chat` ↔ 后端 `VercelAIAdapter(sdk_version=6)` SSE | 服务端托管历史（`manage_message_history="server"`），API 路由层返回 `StreamingResponse` |
| **苏格拉底追问** | `Agent("deepseek:deepseek-chat", instructions=..., deps_type=...)` | `Agent` 为进程级无状态单例，懒加载缓存；每次请求注入新的 `Deps` |
| **HITL 出题验证** | Pydantic AI 原生 **Deferred Tool**（`ExternalToolset` / `CallDeferred`）+ 前端 `chat.addToolOutput(...)` | **出题即结束本次 HTTP 流**，挂起状态落库 PG，FC 实例可立即释放/缩容；学生作答后触发下一次请求续跑 |
| **云端代码/Shell 沙盒** | 阿里云 Agent Sandbox（E2B 兼容 SDK，`template="code-interpreter-v1"`） | 在 PG `conversations` 表持久化 `sandbox_id`，跨多轮复用同一沙盒实例；过期则自动重建 |
| **Run 正常执行护航** | PG 会话租约锁（TTL）+ `pydantic-ai-harness` 原生 `StepPersistence`（`PostgresStepStore`）+ `CancellationToken` | 步骤快照、操作日志与工具副作用账本由 `StepPersistence` 自动落库 PG；取消/异常中断由 `pydantic-ai` 2.81+ 原生 `state='interrupted'` 自动修复，无需手写悬空工具修复 |
| **可观测性** | `logfire.configure()` + `logfire.instrument_pydantic_ai()` + `logfire.instrument_fastapi(app)` | 每次 SSE 流结束在 `finally` 中显式调用 `logfire.force_flush()`，防止 FC 冻结容器丢失 Span |

---

## 二、时序图 1：完整主流程（追问 → 云端沙盒执行 → HITL 出题挂起 → 学生作答续跑）

下面展示一次完整的教学交互闭环，跨越 **两次 HTTP SSE 请求**（因为 HITL 等待学生思考作答期间不占用 FC 实例连接）：

```mermaid
sequenceDiagram
    autonumber
    actor Student as 学生
    participant Vue as Vue 前端 (@ai-sdk/vue v6)
    participant FC as 阿里云 FC 3.0 (FastAPI + VercelAIAdapter)
    participant PG as PostgreSQL (会话/锁/SandboxID)
    participant Agent as Pydantic AI Agent (DeepSeek 官方)
    participant Sandbox as 阿里云 Agent Sandbox (code-interpreter-v1)
    participant Logfire as Logfire (OTel 可观测)

    %% ========== 第一阶段：提问 + 沙盒演示 + 苏格拉底追问 + HITL 出题 ==========
    rect rgb(239, 246, 255)
        Note over Student,Logfire: 阶段 A（Turn 1）：学生提问 → Agent 调沙盒验证代码 → 发起 HITL 随堂题并挂起
        Student->>Vue: 输入问题："TCP 滑动窗口怎么计算的？帮我写段代码演示"
        Vue->>FC: POST /api/chat (Vercel AI v6 JSON, conversation_id)
        FC->>Logfire: 开启 FastAPI & Agent OTel Span (session_id, user_id)

        FC->>PG: 1. 抢占会话租约锁 (TTL=120s, 冲突返回 409)
        PG-->>FC: 锁获取成功 (run_id)
        FC->>PG: 2. 读取 conversations.messages & sandbox_id
        PG-->>FC: 历史 ModelMessage[] + sandbox_id (可为空)
        FC->>PG: 3. 乐观落库本轮 UserPrompt

        FC->>Agent: adapter.run_stream(message_history, deps, usage_limits=25, cancel_token)
        Agent->>Logfire: 记录 LLM Request Span (Step 0)
        Agent-->>Agent: DeepSeek 决定先写并运行演示脚本

        %% 调用云端沙盒工具
        Agent->>Sandbox: Tool: write_and_run_python("tcp_window.py", code)
        Note right of Sandbox: 若无 sandbox_id 则 Sandbox.create(template="code-interpreter-v1")<br/>已有则 Sandbox.connect(sandbox_id) 并续期
        Sandbox-->>Agent: stdout / stderr / exit_code
        Agent->>PG: StepPersistence (PostgresStepStore) 自动落库 Step 1 快照与事件日志
        Agent-->>FC: SSE: tool-input-available & tool-output-available
        FC-->>Vue: 流式渲染「沙盒执行卡片」

        %% 也可以链式执行 shell
        Agent->>Sandbox: Tool: run_shell("python3 -m pytest / ls -la ...")
        Sandbox-->>Agent: stdout / exit_code
        Agent->>PG: StepPersistence (PostgresStepStore) 自动落库 Step 2 快照与事件日志

        %% 苏格拉底讲解 + HITL 出题
        Agent->>Logfire: 记录 LLM Request Span (Step 2)
        Agent-->>FC: SSE: text-delta (苏格拉底引导讲解与追问)
        FC-->>Vue: 实时打字机渲染文字

        Note over Agent,FC: Agent 决定检验学生理解，调用 HITL 外部工具 ask_understanding_quiz
        Agent-->>FC: 触发 DeferredToolRequests (暂停 Run，不执行后端函数)
        FC->>PG: on_complete: 持久化完整 messages (含挂起的 ToolCallPart) + ui_messages
        FC->>PG: 释放会话租约锁
        FC->>Logfire: finally: logfire.force_flush() (防 FC 冻结丢 Span)
        FC-->>Vue: SSE: tool-input-available (ask_understanding_quiz) + finish (HTTP 流结束)
        Vue-->>Student: 渲染交互式出题卡片 (题干 / 选项 / 理由输入框)，等待作答
    end

    %% ========== 第二阶段：学生作答 + HITL 续跑 ==========
    rect rgb(240, 253, 244)
        Note over Student,Logfire: 阶段 B（Turn 2）：学生提交答案 → 回传 ToolOutput → Agent 点评并继续追问
        Student->>Vue: 选择选项 B 并填写理解理由，点击「提交答案」
        Vue->>Vue: chat.addToolOutput({ tool: "ask_understanding_quiz", toolCallId, output })
        Vue->>FC: POST /api/chat (携带 tool-output-available 的客户端提交)
        FC->>Logfire: 开启新一轮 Span (关联同一 session_id)

        FC->>PG: 1. 抢占会话租约锁 + 加载含挂起 ToolCallPart 的历史消息
        PG-->>FC: 历史 messages
        FC->>FC: 2. VercelAIAdapter.build_run_input 提取 DeferredToolResults

        FC->>Agent: adapter.run_stream(message_history, deferred_tool_results, deps)
        Note right of Agent: Pydantic AI 将学生作答自动配对为 ToolReturnPart 喂给 DeepSeek
        Agent->>Logfire: 记录 LLM Request Span (评估学生理解)
        Agent-->>FC: SSE: text-delta (肯定正确点 / 针对误区继续苏格拉底追问)
        FC-->>Vue: 实时流式渲染点评与下一轮追问

        FC->>PG: on_complete: 持久化最新 messages + ui_messages
        FC->>PG: 释放会话租约锁
        FC->>Logfire: finally: logfire.force_flush()
        FC-->>Vue: SSE: finish
        Vue-->>Student: 展示完整点评与追问
    end
```

---

## 三、时序图 2：Run 护航流程（并发冲突 / 主动停止 / FC 异常强杀恢复）

> [!NOTE]
> **无需手写 `repair_dangling_tool_calls`**：
> 1. 取消 / 异常 / 超预算中断时，`pydantic-ai` 2.81+ 自动给未完成消息标上 `state='interrupted'`，下次运行时由框架原生 `_repair_interrupted_tail` 自动补齐（且原生区分合法挂起的 HITL `DeferredToolResults`）；
> 2. FC `SIGKILL` 强杀时，由于 `conversations.messages_json` 仅在 `on_complete` / `on_cancel` 落库，且 `StepPersistence` 只在工具结算边界拍快照，主会话历史不会被半截工具调用污染，租约过期后直接抢锁即可继续。

```mermaid
sequenceDiagram
    autonumber
    participant Vue as Vue 前端
    participant FC as FC 3.0 (FastAPI + RunManager)
    participant PG as PostgreSQL
    participant Agent as Pydantic AI Agent

    %% 场景 1：并发竞态拦截
    rect rgb(254, 242, 242)
        Note over Vue,PG: 场景 1：用户手抖连点发送（多 FC 实例并发）
        Vue->>FC: POST /api/chat (请求 #2，此时请求 #1 仍在运行)
        FC->>PG: UPDATE conversations SET active_run_id=... WHERE active_run_id IS NULL OR lease_expires_at < now()
        PG-->>FC: 影响 0 行（锁被占用且未过期）
        FC-->>Vue: HTTP 409 Conflict ("上一轮回答仍在进行中")
    end

    %% 场景 2：用户主动点击「停止生成」
    rect rgb(255, 251, 235)
        Note over Vue,Agent: 场景 2：用户点击「停止生成」（优雅取消）
        Vue->>FC: 客户端中断 SSE 或调用 POST /api/conversations/{id}/cancel
        FC->>FC: cancel_token.cancel()
        FC->>Agent: Pydantic AI 捕获 CancellationToken 中止循环 (标记 state='interrupted')
        Agent-->>FC: 触发 on_cancel(RunCancelled) 回调
        FC->>PG: 落库 cancelled.all_messages() + 释放租约锁
        FC-->>Vue: 结束流（保留已生成的半截回复，下次运行由框架自动修复中断尾）
    end

    %% 场景 3：FC 超时 / OOM 强杀后的下次恢复
    rect rgb(245, 243, 255)
        Note over Vue,PG: 场景 3：上一次 Run 被 FC SIGKILL 强杀，下一次请求自动恢复
        Vue->>FC: POST /api/chat (用户发 "继续")
        FC->>PG: 租约已过 TTL，自动覆盖抢占新锁 + 读取上一轮干净的历史 messages
        FC->>Agent: 正常 run_stream（必要时可从 StepPersistence 查上次中断前的步骤快照）
    end
```

---

## 四、时序图 3：阿里云 Agent Sandbox 生命周期管理（无需自定义镜像）

使用阿里云 Agent Sandbox 内置的 **`code-interpreter-v1`** 模板（兼容 E2B 协议与 Python SDK），按会话懒创建并复用，兼顾性能与成本：

```mermaid
sequenceDiagram
    autonumber
    participant Tool as Agent 沙盒工具 (run_python / run_shell / write_file)
    participant Mgr as SandboxManager (Backend Service)
    participant PG as PostgreSQL (conversations.sandbox_id)
    participant Aliyun as 阿里云 Agent Sandbox (E2B API)

    Tool->>Mgr: ensure_sandbox(conversation_id)
    Mgr->>PG: 查询当前会话的 sandbox_id

    alt 已有 sandbox_id
        PG-->>Mgr: 返回 sandbox_id
        Mgr->>Aliyun: Sandbox.connect(sandbox_id)
        alt 实例存活
            Aliyun-->>Mgr: 返回已连接 Sandbox 实例
            Mgr->>Aliyun: sandbox.set_timeout(600) (续期 10 分钟)
        else 实例已过期或销毁
            Aliyun-->>Mgr: NotFoundError
            Mgr->>Aliyun: Sandbox.create(template="code-interpreter-v1", timeout=600)
            Aliyun-->>Mgr: 新 sandbox_id
            Mgr->>PG: 更新 conversations.sandbox_id
        end
    else 首次使用 (sandbox_id 为空)
        PG-->>Mgr: NULL
        Mgr->>Aliyun: Sandbox.create(template="code-interpreter-v1", timeout=600)
        Aliyun-->>Mgr: 新 sandbox_id
        Mgr->>PG: 保存 conversations.sandbox_id
    end

    Mgr-->>Tool: 返回可用 Sandbox 实例
    Tool->>Aliyun: sandbox.files.write(...) / sandbox.run_code(...) / sandbox.commands.run(...)
    Aliyun-->>Tool: 返回 stdout / stderr / exit_code / results
```

---

## 五、手敲 Demo 的关键代码契约备忘

照着上面三张图开敲时，最关键的 5 个接入点：

1. **最小依赖（`pyproject.toml`）**
   ```toml
   dependencies = [
     "fastapi[standard]>=0.120.0",
     "pydantic-ai-slim[openai,ui,logfire]>=2.68.0",
     "pydantic-ai-harness>=0.68.0",
     "e2b>=2.50.0",
     "e2b-code-interpreter>=2.10.0",
     "sqlalchemy[asyncio]>=2.0.0",
     "asyncpg>=0.30.0",
     "alembic>=1.14.0",
   ]
   ```
2. **DeepSeek 官方模型初始化**
   - 直接配置环境变量 `DEEPSEEK_API_KEY`，用 `Agent("deepseek:deepseek-chat", ...)`（或显式 `OpenAIChatModel("deepseek-chat", provider=DeepSeekProvider(api_key=settings.deepseek_api_key))`）。
3. **Logfire + FC 3.0 防丢追踪**
   - 启动时（FastAPI `lifespan`）：`logfire.configure(token=settings.logfire_token)` → `logfire.instrument_pydantic_ai()` → `logfire.instrument_fastapi(app)`。
   - 每次流式响应结束的 `finally` 里务必执行：`await asyncio.to_thread(logfire.force_flush)`。
4. **阿里云 Agent Sandbox 环境变量（无需自定义镜像）**
   - 只需配置 `E2B_API_KEY`、`E2B_API_URL=https://api.<region>.sandbox.aliyuncs.com`、`E2B_DOMAIN=<region>.sandbox.aliyuncs.com`，创建时固定 `template="code-interpreter-v1"`。
5. **HITL 出题工具与前端 `addToolOutput`**
   - 后端将 `ask_understanding_quiz` 定义为外部/延迟工具（如 `ExternalToolset` 或在工具内 `raise CallDeferred`），配合 `VercelAIAdapter(..., sdk_version=6)`。
   - Vue 前端用 `shallowRef(new Chat(...))`（切记不要用 `ref()` 代理 ES 私有字段），渲染 `part.type === 'tool-ask_understanding_quiz'` 且 `part.state === 'input-available'` 为交互式题卡，提交时调用 `chat.addToolOutput({ tool: 'ask_understanding_quiz', toolCallId: part.toolCallId, output: ... })` 自动续跑对话。
6. **`pydantic-ai-harness` 原生 `StepPersistence`（替代手写增量落库）**
   - 直接挂载 `StepPersistence(store=PostgresStepStore(pool, table="step_persistence"), agent_name="socratic_tutor")` 到 `Agent(..., capabilities=[...])`。
   - `PostgresStepStore` 复用项目已有的 `asyncpg` 与 PostgreSQL 实例，首次使用时自动建表（`step_persistence_runs / events / snapshots / messages` 等），在每个工具调用边界与异常时自动落库检查点，支持审计、续跑和分叉。
   - Serverless（FC 3.0）注意：传入给 `PostgresStepStore` 的 `asyncpg` pool 建议设极小规模（如 `min_size=0, max_size=2`）并在请求或 lifespan 退出时及时关闭，避免容器冻结占住连接。
