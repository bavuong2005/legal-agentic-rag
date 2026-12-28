"""Compatibility helpers for read-only retrieval."""

from pydantic import BaseModel
from backend.retriever_custom import retrieve


class RetrieveLawInput(BaseModel):
    query: str


class ClarificationInput(BaseModel):
    missing_info: str
    question_to_ask: str


def retrieve_law_tool(query, **kwargs):
    if isinstance(query, RetrieveLawInput):
        query = query.query
    context, sources = retrieve(query, k=kwargs.get("k", 5))
    return context + "\n" + "\n".join(sources)


def clarification_tool(missing_info, question_to_ask, **kwargs):
    return question_to_ask
