"""Pydantic schemas for the natural language AI business assistant."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class AssistantAskRequest(BaseModel):
    """Natural language question payload from the business user."""

    question: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="İşletme hakkında Türkçe doğal dil sorusu",
    )


class AssistantMetricCard(BaseModel):
    """Highlighted numeric KPI card rendered inside an assistant chat bubble."""

    label: str
    value: str
    tone: Literal["neutral", "accent", "success", "warning", "danger"] = "neutral"


class AssistantAskResponse(BaseModel):
    """Structured response from the AI business assistant."""

    business_id: int
    question: str
    intent: str
    intent_label: str
    confidence: float = Field(ge=0.0, le=1.0)
    is_fallback: bool
    answer: str
    highlights: list[AssistantMetricCard] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)
    suggestions: list[str] = Field(default_factory=list)
    extracted_params: dict[str, Any] = Field(default_factory=dict)
    answered_at: datetime


class AssistantSuggestionsResponse(BaseModel):
    """Predefined quick-ask sample questions for the chat UI."""

    suggestions: list[str] = Field(default_factory=list)
