"""Application schemas and the common result returned by every adapter."""

from typing import Annotated, Any
from uuid import uuid4
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema


class ScoreOnly(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    # Enum works on endpoints that reject JSON Schema minimum/maximum.
    score: Annotated[int, Field(ge=1, le=10), WithJsonSchema({"type": "integer", "enum": list(range(1, 11))})]


class ScoreWithReason(ScoreOnly):
    justification: str


class LLMResult(BaseModel):
    request_id: str = Field(default_factory=lambda: uuid4().hex)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    configuration_id: str
    settings: dict
    context: dict
    status: str = "pending"
    http_status: int | None = None
    provider_request_id: str | None = None
    raw_request: dict | None = None
    raw_response: dict | str | list | None = None
    content: str | None = None
    parsed: Any = None
    reasoning: list = Field(default_factory=list)
    reasoning_effort_requested: str | None = None
    reasoning_effort_reported: str | None = None
    reasoning_effort_effective: str | None = None
    reasoning_summary_requested: bool = False
    reasoning_summary_sent: bool = False
    reasoning_summary_received: bool = False
    reasoning_summary_source: str | None = None
    reasoning_summary_text: str | None = None
    reasoning_tokens: int | None = None
    tool_calls: list = Field(default_factory=list)
    usage: dict = Field(default_factory=dict)
    finish_reason: str | None = None
    latency_ms: float = 0
    error: str | None = None
