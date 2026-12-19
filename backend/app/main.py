from collections.abc import AsyncGenerator, MutableMapping
from contextlib import asynccontextmanager
from typing import Any

import logfire
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    settings = get_settings()
    logfire.configure(
        token=settings.logfire_token,
        service_name="socratic_agent",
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
