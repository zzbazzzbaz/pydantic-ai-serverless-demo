import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from alibabacloud_fc20230330 import models as fc_models
from alibabacloud_fc20230330.client import Client
from alibabacloud_tea_openapi import models as open_api_models
from Tea.exceptions import TeaException

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import Settings  # noqa: E402

REGION = "cn-beijing"
FUNCTION_NAME = "socratic-demo-api"
TRIGGER_NAME = "defaultTrigger"
SLS_PROJECT = "socratic-demo-logs-bj"
SLS_LOGSTORE = "socratic-demo-api"
VPC_ID = "vpc-2zedleuqmtnwt8vg2og0z"
VSWITCH_ID = "vsw-2zehmsd78wr3bx9l0dr68"
SECURITY_GROUP_ID = "sg-2ze82pzqtwb50oymefe0"
DB_PUBLIC_HOST = "60.205.146.122"
DB_PRIVATE_HOST = "172.24.133.227"
PORT = 8000
CPU = 1.0
MEMORY_MB = 1024
DISK_MB = 512
TIMEOUT_SECONDS = 300
INSTANCE_CONCURRENCY = 20
PRE_STOP_TIMEOUT_SECONDS = 10
HEALTH_PATH = "/healthz"
UPDATE_TIMEOUT_SECONDS = 600
HEALTH_RETRIES = 12
POLL_INTERVAL_SECONDS = 5


def create_client() -> Client:
    return Client(
        open_api_models.Config(
            access_key_id=os.environ["ALIBABA_CLOUD_ACCESS_KEY_ID"],
            access_key_secret=os.environ["ALIBABA_CLOUD_ACCESS_KEY_SECRET"],
            endpoint=f"fcv3.{REGION}.aliyuncs.com",
        )
    )


def container_env() -> dict[str, str]:
    values = Settings().model_dump(mode="json")  # type: ignore[call-arg]
    env = {
        key.upper(): value if isinstance(value, str) else json.dumps(value)
        for key, value in values.items()
    }
    db_url = env.get("DATABASE_URL", "")
    if f"@{DB_PUBLIC_HOST}:" in db_url:
        env["DATABASE_URL"] = db_url.replace(f"@{DB_PUBLIC_HOST}:", f"@{DB_PRIVATE_HOST}:", 1)
    return env


def _is_not_found(err: TeaException, expected_code: str) -> bool:
    if err.code == expected_code:
        return True
    return isinstance(err.data, dict) and err.data.get("statusCode") == 404


def get_function_if_exists(client: Client) -> fc_models.Function | None:
    try:
        return client.get_function(FUNCTION_NAME, fc_models.GetFunctionRequest()).body
    except TeaException as err:
        if _is_not_found(err, "FunctionNotFound"):
            return None
        raise


def _log_config() -> fc_models.LogConfig:
    return fc_models.LogConfig(
        project=SLS_PROJECT,
        logstore=SLS_LOGSTORE,
        enable_request_metrics=True,
        enable_instance_metrics=True,
        log_begin_rule="DefaultRegex",
    )


def _vpc_config() -> fc_models.VPCConfig:
    return fc_models.VPCConfig(
        vpc_id=VPC_ID,
        v_switch_ids=[VSWITCH_ID],
        security_group_id=SECURITY_GROUP_ID,
    )


def _lifecycle_config() -> fc_models.InstanceLifecycleConfig:
    return fc_models.InstanceLifecycleConfig(
        pre_stop=fc_models.LifecycleHook(
            handler="pre-stop",
            timeout=PRE_STOP_TIMEOUT_SECONDS,
        )
    )


def create_function(client: Client, image: str, env: dict[str, str]) -> None:
    body = fc_models.CreateFunctionInput(
        function_name=FUNCTION_NAME,
        description="Pydantic AI Socratic Tutor Serverless Demo API",
        runtime="custom-container",
        cpu=CPU,
        memory_size=MEMORY_MB,
        disk_size=DISK_MB,
        timeout=TIMEOUT_SECONDS,
        instance_concurrency=INSTANCE_CONCURRENCY,
        internet_access=True,
        custom_container_config=fc_models.CustomContainerConfig(image=image, port=PORT),
        instance_lifecycle_config=_lifecycle_config(),
        log_config=_log_config(),
        vpc_config=_vpc_config(),
        environment_variables=env,
    )
    client.create_function(fc_models.CreateFunctionRequest(body=body))


def update_function(client: Client, image: str, env: dict[str, str]) -> None:
    body = fc_models.UpdateFunctionInput(
        cpu=CPU,
        memory_size=MEMORY_MB,
        disk_size=DISK_MB,
        timeout=TIMEOUT_SECONDS,
        instance_concurrency=INSTANCE_CONCURRENCY,
        internet_access=True,
        custom_container_config=fc_models.CustomContainerConfig(image=image, port=PORT),
        instance_lifecycle_config=_lifecycle_config(),
        log_config=_log_config(),
        vpc_config=_vpc_config(),
        environment_variables=env,
    )
    client.update_function(FUNCTION_NAME, fc_models.UpdateFunctionRequest(body=body))


def wait_until_ready(client: Client) -> None:
    deadline = time.monotonic() + UPDATE_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        function = client.get_function(FUNCTION_NAME, fc_models.GetFunctionRequest()).body
        if function.last_update_status == "Failed" or function.state == "Failed":
            reason = function.last_update_status_reason or function.state_reason
            raise RuntimeError(f"function update failed: {reason}")
        if function.state in ("Active", None) and function.last_update_status in (
            "Successful",
            None,
        ):
            return
        time.sleep(POLL_INTERVAL_SECONDS)
    raise TimeoutError(f"{FUNCTION_NAME} not ready after {UPDATE_TIMEOUT_SECONDS}s")


def ensure_http_trigger(client: Client) -> str:
    trigger_config = json.dumps(
        {
            "authType": "anonymous",
            "methods": ["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS", "PATCH"],
        }
    )
    try:
        client.get_trigger(FUNCTION_NAME, TRIGGER_NAME)
        exists = True
    except TeaException as err:
        if not _is_not_found(err, "TriggerNotFound"):
            raise
        exists = False

    if exists:
        trigger = client.update_trigger(
            FUNCTION_NAME,
            TRIGGER_NAME,
            fc_models.UpdateTriggerRequest(
                body=fc_models.UpdateTriggerInput(
                    qualifier="LATEST",
                    trigger_config=trigger_config,
                )
            ),
        ).body
    else:
        trigger = client.create_trigger(
            FUNCTION_NAME,
            fc_models.CreateTriggerRequest(
                body=fc_models.CreateTriggerInput(
                    trigger_name=TRIGGER_NAME,
                    trigger_type="http",
                    qualifier="LATEST",
                    trigger_config=trigger_config,
                )
            ),
        ).body

    if not trigger.http_trigger or not trigger.http_trigger.url_internet:
        raise RuntimeError(f"missing internet url on trigger {TRIGGER_NAME}")
    return trigger.http_trigger.url_internet.rstrip("/")


def is_healthy(url: str) -> bool:
    for _ in range(HEALTH_RETRIES):
        try:
            with urllib.request.urlopen(f"{url}{HEALTH_PATH}", timeout=15) as response:
                if response.status == 200:
                    return True
        except urllib.error.URLError, TimeoutError:
            pass
        time.sleep(POLL_INTERVAL_SECONDS)
    return False


def deploy(image: str) -> None:
    client = create_client()
    env = container_env()
    previous = get_function_if_exists(client)
    previous_image: str | None = None
    previous_env: dict[str, str] = {}

    if previous and previous.custom_container_config and previous.custom_container_config.image:
        previous_image = previous.custom_container_config.image
        previous_env = dict(previous.environment_variables or {})
        print(f"current image: {previous_image}")

    try:
        if previous is None:
            print(f"creating {FUNCTION_NAME} with {image}")
            create_function(client, image, env)
        else:
            print(f"updating {FUNCTION_NAME} to {image}")
            update_function(client, image, env)

        wait_until_ready(client)
        fc_url = ensure_http_trigger(client)
        if not is_healthy(fc_url):
            raise RuntimeError("health check failed")
    except Exception as error:
        print(f"deploy failed: {error}", file=sys.stderr)
        if previous_image and previous_image != image:
            print(f"rolling back to {previous_image}", file=sys.stderr)
            update_function(client, previous_image, previous_env)
            wait_until_ready(client)
        sys.exit(1)

    print(f"FC_PUBLIC_URL={fc_url}")
    print(f"deployed {image}")


if __name__ == "__main__":
    deploy(sys.argv[1])


# 执行流程摘要：
# 1. 复用 backend 的 Settings 读取根 .env，并将 FC 的 DATABASE_URL 替换为 ECS VPC 内网地址
# 2. 检查 FC 函数 socratic-demo-api 是否存在；若存在则记录当前镜像与环境变量作为回滚基线
# 3. 调用 CreateFunction/UpdateFunction 更新容器函数，绑定 PreStop、SLS 日志与 VPC 配置
# 4. 轮询 GetFunction 直至 Active 且更新 Successful，随后创建或更新匿名 HTTP 触发器 defaultTrigger
# 5. 通过触发器公网地址请求 /healthz 做健康检查并输出 FC_PUBLIC_URL
# 6. 任一步失败且存在上一版镜像时自动回滚到上一版镜像与环境变量（绝不执行 alembic downgrade）
