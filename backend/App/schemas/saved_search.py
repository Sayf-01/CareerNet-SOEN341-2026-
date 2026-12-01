from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SavedSearchCreate(BaseModel):
    """Body of POST /saved-searches: the same filters as the Jobs page (JA-2)."""

    keyword: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=100)

    @field_validator("keyword", "location", "category", mode="before")
    @classmethod
    def blank_to_none(cls, value):
        # trim spaces; an empty or spaces-only filter means "no filter"
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class SavedSearchOut(BaseModel):
    """One saved search."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    keyword: str | None
    location: str | None
    category: str | None
    created_at: datetime


class SavedSearchList(BaseModel):
    """Answer of GET /saved-searches."""

    items: list[SavedSearchOut]