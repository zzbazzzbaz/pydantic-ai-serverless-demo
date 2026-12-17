from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import logfire
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import health
from app.api.v1.router import router as v1_router
from app.core.exceptions import AppError
from app.core.config import get_settings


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


app = FastAPI(lifespan=lifespan)

logfire.instrument_fastapi(app, excluded_urls="/healthz")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


app.include_router(health.router)
app.include_router(v1_router)
