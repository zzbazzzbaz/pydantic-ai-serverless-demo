# `fastapi-serverless-fullstack` Skill 打磨备忘

记录练习过程中发现的、后续可以补充或明确写入 `fastapi-serverless-fullstack` 规范的要点。

---

## 1. 数据库 Session 与 `NullPool`（`backend-patterns.md`）

- **必须明确说明为什么不能省略 `poolclass=NullPool`**：
  - `create_async_engine` **默认会启用连接池**（`AsyncAdaptedQueuePool`，默认 `pool_size=5, max_overflow=10`），**不传 `poolclass` 并不是禁用连接池**。
  - Serverless（FC 3.0）必须**显式传入 `poolclass=NullPool`** 才能真正关闭连接池：每次开事务时建立连接，事务结束关闭 Session 时立即断开物理连接，避免容器冻结产生半开僵尸连接，以及多实例并发扩容打爆数据库 `max_connections`。
- **说明 `async_sessionmaker` 与 `expire_on_commit=False`**：
  - `async_sessionmaker` 是异步 Session 工厂；`expire_on_commit=False` 用于避免提交后访问 ORM 对象属性时触发隐式同步懒加载（异步模式下会直接抛 `MissingGreenlet`）。

## 2. `app/schemas/` 的定位边界（`project-structure.md`）

- 明确 `schemas/` 不仅是 API 层的请求/响应 DTO，而是**横切基础层**：
  - API 层的入参/出参 DTO；
  - `infra/clients/` 的外部接口响应模型；
  - `services/` 与 Agent 内部跨层流转的结构化数据契约（如工具返回值、Agent `output_type`、HITL 交互结构）。
- 唯一边界约束：`schemas/` 只放纯 Pydantic 模型，不反向 import `api/`、`services/`、`infra/`、`db/`。

## 3. API 路由目录分层（`project-structure.md`）

- 将 API 基础设施（`api/deps/`、`api/errors.py`、`api/health.py`）与业务路由隔离：
  - `app/api/deps/` 按职责拆分为 2 个文件：`common.py`（基础设施依赖：`SessionDep`、`CurrentUserDep`）与 `services.py`（业务服务依赖：各 `XxxServiceDep`），`__init__.py` 保持空白；
  - 业务路由统一收口到 `app/api/v1/`，`api/v1/__init__.py` 保持空白，通过显式的 `app/api/v1/router.py` 聚合子路由并统一挂载 `/api/v1` 前缀；
  - `main.py` 仅挂载 `health.router` 与 `v1_router`。

## 4. 异常收口（`backend-patterns.md`）

- 将原 `services/exceptions.py` 与 `api/errors.py` 合并为横切基础层 `app/core/exceptions.py`，异常基类 `AppError` 及子类直接通过 Python 标准库 `http.HTTPStatus` 声明 `status_code`（不依赖 FastAPI）；
- `main.py` 通过 `@app.exception_handler(AppError)` 直接读取 `exc.status_code` 返回 `JSONResponse`，新增异常只需改 `core/exceptions.py` 一处，消除两处同步映射表的维护成本。

## 5. `core/constants.py` 建档时机（`backend-patterns.md`）

- 仅当固定值被 **2 个以上模块共享** 时再抽入 `core/constants.py`；
- 单文件内部使用的常量直接放在该文件顶部，框架自带默认值（如 `PostgresConversationStore` 默认表前缀）不重复声明。

## 6. 顶层目录合并：`db/` 收口进 `infra/db/`（`project-structure.md`）

- `db/` 本身属于基础设施层，将 `app/db/` 下沉为 `app/infra/db/`（放 `models.py` 与 `session.py`，统一承载所有数据库连接入口如 `get_session()`、`get_conversation_store()`）；
- `app/` 顶层仅保留清晰的三层依赖 `api → services → infra` 与两个横切基础层 `core` / `schemas`，不再出现空目录（`infra/clients/` 等按需再建）。

## 7. 后端测试策略：真 PG 集成测试替代大面积 FakeRepository（`backend-patterns.md`）

- 对重数据库与框架集成的 FastAPI + Pydantic AI 后端，优先采用**测试奖杯（Testing Trophy）**策略而非大面积手写 `FakeRepository`：
  - **数据库用真的**：本地使用独立的 `TEST_DATABASE_URL`（专用测试账号，仅授 `CREATEDB`，与开发库隔离），CI 中使用 GitHub Actions 原生 `services: postgres:17` 容器覆盖 `TEST_DATABASE_URL`（既跑真 PG 17 集成测试又完全不碰生产数据库且无跨洋延迟）；在 `conftest.py` 的 `session` 级 fixture 中执行「`DROP DATABASE IF EXISTS ... WITH (FORCE)` → `CREATE DATABASE` → `alembic upgrade head` → `yield` → `DROP DATABASE IF EXISTS ... WITH (FORCE)`」；
  - **外部付费/不可控服务用替身**：LLM 使用 Pydantic AI 原生 `TestModel` + `agent.override(...)`，不消耗真实 Token 且保证测试确定性；
  - **`session.py` 使用 `@lru_cache` 懒加载 `get_session_factory()`**：避免模块 `import` 时把连接锁死在 `.env` 开发库，方便测试 fixture 切换 `DATABASE_URL` 后清缓存生效。

## 8. 阿里云 FC 3.0 + Logfire 可观测刷盘（`backend-patterns.md`）

- **职责分离**：Logfire 仅用于采集 Agent 链路（`logfire.instrument_pydantic_ai()` + `dispatch_request(..., metadata={user_id, project_id, conversation_id})`），不启用 FastAPI HTTP 自动采集，普通后端请求日志交由阿里云 SLS。
- **FC 3.0 生命周期钩子实测结论（重要）**：
  - 阿里云 **FC 3.0 已移除 `PreFreeze` 回调**（`alibabacloud_fc20230330.models.InstanceLifecycleConfig` 仅保留 `initializer` 与 `pre_stop`），但请求结束后实例 CPU 仍会立即冻结，而 `PreStop` 仅在实例缩容销毁前触发（`GET /pre-stop`）；
  - 因此需要**两层兜底**：
    1. 在 SSE 流式响应结束/取消收尾的 `finally`（HTTP 最终包尚未关闭、CPU 尚未冻结前）执行带短超时的 `logfire.force_flush()`，确保单次对话结束后 Span 立即上报；
    2. 暴露 `GET /pre-stop` 并配置 FC 3.0 `instanceLifecycleConfig.preStop` 回调，在实例销毁前兜底刷出残留缓冲，迁移至普通服务器时零侵入。
