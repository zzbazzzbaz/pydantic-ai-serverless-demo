from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    sandbox_id: str | None
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationSummary):
    ui_messages_json: list[dict[str, Any]]
