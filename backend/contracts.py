"""Shared validated request and evidence contracts."""

from typing import Literal
from pydantic import BaseModel, Field, field_validator


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    k: int = Field(default=5, ge=1, le=15)
    mode: Literal["search", "linear", "bounded"] = "search"
    history: list[Message] = Field(default_factory=list, max_length=8)

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value):
        return value.strip() if isinstance(value, str) else value


class Evidence(BaseModel):
    chunk_id: str
    provision_id: str
    corpus_version: str
    citation: str
    official_url: str
    quote: str
    score: float
    stage_ranks: dict[str, int] = Field(default_factory=dict)


class Support(BaseModel):
    chunk_id: str
    quote: str = Field(min_length=1)


class Claim(BaseModel):
    text: str = Field(min_length=1)
    supports: list[Support] = Field(min_length=1)


class Answer(BaseModel):
    status: Literal["answered", "clarify", "insufficient_evidence", "out_of_scope"]
    claims: list[Claim] = Field(default_factory=list)
    message: str = ""


class QueryResult(BaseModel):
    request_id: str
    status: Literal[
        "search_results", "answered", "clarify", "insufficient_evidence", "out_of_scope", "unavailable"
    ]
    text: str
    corpus_version: str
    claims: list[Claim] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    metrics: dict = Field(default_factory=dict)
    error_code: str | None = None
