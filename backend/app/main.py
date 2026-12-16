from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import conversations, health
from app.api.errors import register_error_handlers
from app.core.config import get_settings

app = FastAPI(title="Socratic Teaching Agent Demo")

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_error_handlers(app)
app.include_router(health.router)
app.include_router(conversations.router)
