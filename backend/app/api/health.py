import asyncio

import logfire
from fastapi import APIRouter

router = APIRouter()


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/pre-stop")
async def pre_stop() -> dict[str, str]:
    await asyncio.to_thread(logfire.force_flush)
    return {"status": "ok"}
