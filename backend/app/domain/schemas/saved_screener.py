from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SavedScreenerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    market: str = "ALL"
    condition_json: dict[str, Any]
    sort_json: dict[str, Any] | None = None
    is_favorite: bool = False


class SavedScreenerUpdate(SavedScreenerCreate):
    pass


class SavedScreenerRead(SavedScreenerCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    is_template: bool
    created_at: datetime
    updated_at: datetime
    last_run_at: datetime | None
    result_count: int
