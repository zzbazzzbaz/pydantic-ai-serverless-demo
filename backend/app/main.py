from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, conversations, health, projects
from app.api.errors import register_error_handlers

app = FastAPI(title="Socratic Teaching Agent Demo")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
register_error_handlers(app)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(conversations.router)
