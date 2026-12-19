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


## 9. 标准 `postgresql://` DSN 统一真源（`backend-patterns.md`）

- 根 `.env` 的 `DATABASE_URL` 统一使用标准 `postgresql://...`，不再写 SQLAlchemy 专有的 `postgresql+asyncpg://...`；
- 在 `app/core/config.py` 的 `Settings` 中通过 `@property def sqlalchemy_database_url` 自动转换为 `postgresql+asyncpg://...` 供 SQLAlchemy 与 Alembic 使用；
- 同一份配置同时兼容 SQLAlchemy、原生 `asyncpg`（如 `PostgresConversationStore`、`PostgresStepStore`）以及 `psql` 命令行工具。

## 10. Serverless 按请求临时 `asyncpg.Pool` 与 `infra/db` 分层底线（`backend-patterns.md`）

- 当第三方库要求传入 `asyncpg.Pool` 而非 SQLAlchemy Session 时，Serverless 下**不能创建模块级全局长连接池**（容器冻结会产生半开连接并耗尽数据库 `max_connections`）：
  - 在 `app/infra/db/session.py` 提供纯 async generator `get_pg_pool()`，内部使用 `async with asyncpg.create_pool(get_settings().database_url, min_size=1, max_size=2) as pool: yield pool`（注意：不要写成未 `await` / 未 `async with` 的 `pool = asyncpg.create_pool(...)`，静态检查可能不报错，运行时才抛 `InterfaceError`）；
  - `infra/db/session.py` 保持零 `fastapi` import，在 `app/api/deps/common.py` 用 `Depends(get_pg_pool)` 组装各 Store，借助 FastAPI 依赖缓存让单次请求内的多个 Store 共享同一个小型临时池，响应结束后自动关闭连接。

## 11. Serverless 多实例并发控制：纯 PG 零 Redis 方案（`backend-patterns.md`）

- FC 3.0 多实例水平扩容下，进程内 `asyncio.Lock` 失效；无需为了并发锁额外引入 Redis，可用 PostgreSQL 原生能力解决两类典型场景：
  - **同资源防并发重入（快速失败返回 `409 Conflict`）**：在请求主事务中执行 `SELECT pg_try_advisory_xact_lock(hashtext(:key))`；锁自动绑定事务生命周期，无论正常结束、抛异常还是 SSE 客户端提前断连，事务回滚后锁立即释放，绝无死锁或漏释放；
  - **昂贵外部资源懒创建防重与失效自愈**：在 Repository 内另开**独立短事务**执行 `SELECT ... FOR UPDATE` 行锁 + 双重检查（支持传入 `stale_id` 判定旧资源已失效并重建），创建完成后立即提交释放行锁，避免绑在外层长请求事务上导致其他并发请求长时间阻塞或读不到新 ID。

## 12. 多阶段非 root `Dockerfile` 与 `UV_PYTHON_DOWNLOADS=never`（`deploy-and-cicd.md`）

- 后端镜像采用**两阶段构建 + 非 root 用户**：`builder` 阶段安装锁文件依赖，运行阶段只拷贝 `/app/.venv` 与 `app/`（不带 `uv`、测试代码和部署 SDK），通过 `useradd --create-home --shell /usr/sbin/nologin appuser` + `USER appuser` 降权运行（`--create-home` 确保依赖库有可写 `$HOME`）；
- `builder` 阶段**必须设置 `UV_PYTHON_DOWNLOADS=never`**，强制 `uv` 使用与运行阶段一致的系统 `/usr/local/bin/python3.14`；否则若 `uv` 自动下载托管 Python 到 `/root/.local/share/uv/python`，拷贝到运行阶段后 `.venv/bin/python` 会变成悬空软链接。

## 13. 阿里云 FC 3.0 与 ACR 个人版部署规范（`deploy-and-cicd.md`）

- **默认纯公网直连数据库（最低复杂度优先）**：`deploy_serverless.py` 不默认绑定 VPC、不做公网/内网 IP 字符串替换，直接原样注入 `Settings` 字段（天然兼容 Neon、Supabase、RDS 公网、ECS 公网等任意数据库，也省去 FC 挂载 ENI 的冷启动开销；建议数据库开启 TLS 并在 DSN 中加 `?sslmode=require`）。仅在明确禁止公网暴露的企业内网数据库场景才按需配置 `vpc_config`；
- **全代码化 FC 3.0 发布脚本**：`deploy_serverless.py` 同时覆盖首次 `CreateFunction` 与后续 `UpdateFunction`，并自动幂等维护匿名 HTTP 触发器（`ensure_http_trigger`）、SLS 日志与 `InstanceLifecycleConfig(pre_stop=LifecycleHook(handler="pre-stop", timeout=10))`（自定义容器 `handler` 字段必须为非空字符串）；
- **ACR 个人版凭证与统一 RAM 账号**：ACR 个人版全局仅限 1 个 RAM 子账号且删除旧 RAM 后可能残留名额导致 `SUB_USER_LIMIT_EXCEED`，**切勿依赖 RAM 子账号调 ACR 个人版 `GET /tokens`**；坚持使用**主账号固定密码（`ACR_USERNAME` / `ACR_PASSWORD`）**执行 `docker login`，再配**一个跨项目复用的统一 RAM 子账号**（如 `github-actions-cicd`，授予 `AliyunFCFullAccess`、`AliyunLogFullAccess`，保持只占 1/2 把 AccessKey 留出轮换槽位）调用 FC / SLS API。

## 14. CI / CD 职责拆分双模式（`deploy-and-cicd.md`）

- **轻量快速交付模式（推荐个人与迭代频繁的项目）**：
  - `ci.yml`：监听 `push: [main]`（可选 `workflow_dispatch`），专注构建后端 Docker 镜像并推送 ACR（打 `:${GITHUB_SHA}` 与 `:latest` 标签，配合 GHA Buildx 缓存约 30s）；
  - `cd.yml`：仅 `workflow_dispatch`，跳过 Docker 构建，直接还原 `.env` → `alembic upgrade head` → 从 ACR 拉取指定镜像部署 FC 3.0（支持可选入参 `image_tag`，留空默认部署当前分支 commit SHA，约 40s 完成上线或快速回滚），`release.sh` 支持可选 `./deploy/release.sh [image_tag]`；
- **完整门禁模式（团队协作 / PR 合并前强校验）**：在 `ci.yml` 中跑前后端 lint/format/type-check/test，后端集成测试通过 GitHub Actions `services: postgres:17` 覆盖 `TEST_DATABASE_URL`（见第 7 条），避免触碰生产库或跨洋延迟。

## 15. SSE 断连收尾、可观测精准降噪与前端细节（`backend-patterns.md` / `frontend.md`）

- **SSE 断连取消与 Serverless 宽限窗口（detached-run 模式）**：
  - Starlette 在客户端断连时通过 `anyio` CancelScope 中断响应生成器，不能直接与 Starlette 并发轮询 `request.is_disconnected()`（会竞争 ASGI `receive()`）；
  - 可将上游流放入独立 `asyncio.Task` + `asyncio.Queue`，在 consumer `finally` 中触发取消令牌并用 `anyio.CancelScope(shield=True, deadline=...)` 给短暂宽限期，保障取消落库与 `logfire.force_flush()` 在 FC 冻结或连接池关闭前完成，超时再强杀兜底。
- **可观测双重降噪**：
  - FastAPI 侧用 `FastAPI(telemetry={"exclude": ...})` 路由白名单，只追踪核心流式/Agent 接口，其余 CRUD 与 `/healthz` 交由 SLS；
  - 对底层客户端/沙盒产生的高频无意义 `CLIENT` HTTP 子 Span，通过自定义 OpenTelemetry Head `Sampler` 按 `server.address` 后缀直接 `Decision.DROP`，并为 `Sampler` 编写纯单元测试。
- **前端工程小坑（`frontend.md`）**：
  - Vue 3 中持有含 ES 私有字段（`#field`）的第三方类实例（如 `@ai-sdk/vue` 的 `Chat`）时，必须使用 `shallowRef` 而非 `ref`，避免 Vue Proxy 破坏私有字段访问；
  - `package.json` 的 `format` / `format:check` 脚本应同时覆盖 `src/ tests/`（不只 `src/`）。
