from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)


class ConversationSummary(BaseModel):
    id: str
    project_id: str
    title: str
    updated_at: datetime


class ConversationDetail(ConversationSummary):
    ui_messages: list[dict[str, Any]]
