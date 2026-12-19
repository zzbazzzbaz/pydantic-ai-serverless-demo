from collections.abc import AsyncGenerator, MutableMapping, Sequence
from contextlib import asynccontextmanager
from typing import Any

import logfire
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from opentelemetry.context import Context
from opentelemetry.sdk.trace.sampling import Decision, Sampler, SamplingResult
from opentelemetry.trace import Link, SpanKind, TraceState
from opentelemetry.util.types import Attributes

from app.api import health
from app.api.v1.router import router as v1_router
from app.core.config import get_settings
from app.core.exceptions import AppError

TRACED_ENDPOINTS: tuple[tuple[str, str], ...] = (("POST", "/chat"),)


def _should_exclude_telemetry(scope: MutableMapping[str, Any]) -> bool:
    if scope.get("type") != "http":
        return True
    method = scope.get("method", "")
    path = scope.get("path", "")
    return not any(
        method == allowed_method and path.endswith(suffix)
        for allowed_method, suffix in TRACED_ENDPOINTS
    )


class _ExcludeSandboxHttpSampler(Sampler):
    """丢弃 E2B/pyqwest 发往沙盒域名的底层 HTTP 子 Span。"""

    def __init__(self, excluded_host_suffix: str) -> None:
        self._excluded_host_suffix = excluded_host_suffix

    def should_sample(
        self,
        parent_context: Context | None,
        trace_id: int,
        name: str,
        kind: SpanKind | None = None,
        attributes: Attributes = None,
        links: Sequence[Link] | None = None,
        trace_state: TraceState | None = None,
    ) -> SamplingResult:
        if kind == SpanKind.CLIENT and attributes:
            host = attributes.get("server.address")
            if isinstance(host, str) and host.endswith(self._excluded_host_suffix):
                return SamplingResult(Decision.DROP)
        return SamplingResult(Decision.RECORD_AND_SAMPLE)

    def get_description(self) -> str:
        return f"ExcludeSandboxHttpSampler({self._excluded_host_suffix})"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    settings = get_settings()
    logfire.configure(
        token=settings.logfire_token,
        service_name="socratic_agent",
        sampling=logfire.SamplingOptions(
            head=_ExcludeSandboxHttpSampler(settings.e2b_domain),
        ),
    )
    logfire.instrument_pydantic_ai()
    yield
    logfire.force_flush()


app = FastAPI(
    lifespan=lifespan,
    telemetry={"exclude": _should_exclude_telemetry},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


app.include_router(health.router)
app.include_router(v1_router)
