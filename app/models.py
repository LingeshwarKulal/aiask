"""Pydantic request and response contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AskRequest(BaseModel):
    """Validated request for the employee lookup endpoint."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(..., min_length=3, max_length=500)
    api_key: str

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("question must not be blank")
        return value


class Employee(BaseModel):
    """Public employee record returned by the business layer."""

    name: str
    department: str
    role: str


class AskResponse(BaseModel):
    """Successful employee lookup response."""

    status: str = "success"
    response: str
    employee: Employee


class HealthResponse(BaseModel):
    """Liveness response."""

    status: str = "ok"
    employee_db: Literal["loaded"]
    ai_provider: Literal["connected", "mock"]
    version: str = "1.0.1"
