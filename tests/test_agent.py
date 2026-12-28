"""Control-flow tests use scripted providers only at the network boundary."""

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("google.genai")
from backend.agent import Assessment, Route
from backend.contracts import Answer, QueryRequest
from backend.service import QAService
from backend.retriever_custom import default_retriever


class GraphProvider:
    def __init__(self, clarify=False):
        self.calls = 0
        self.clarify = clarify

    def count_tokens(self, text, deadline):
        return 100

    def complete(self, prompt, schema, deadline):
        self.calls += 1
        if schema is Route:
            return Route(
                status="clarify" if self.clarify else "retrieve",
                message="Bạn dùng loại xe nào?",
                search_query="đèn tín hiệu",
            )
        if schema is Assessment:
            return Assessment(sufficient=False, rewritten_query="đèn tín hiệu xe máy")
        return Answer(status="insufficient_evidence", message="Cần thêm căn cứ")

    def close(self):
        pass


def test_bounded_retrieval_budget():
    provider = GraphProvider()
    service = QAService(default_retriever(), lambda calls: provider)
    result = service.query(QueryRequest(question="Xe máy vượt đèn đỏ?", mode="bounded"))
    assert result.status == "insufficient_evidence"
    assert result.metrics["retrieval_calls"] == 2
    assert provider.calls == 3


def test_clarification_is_terminal():
    provider = GraphProvider(clarify=True)
    result = QAService(default_retriever(), lambda calls: provider).query(
        QueryRequest(question="Vượt đèn đỏ phạt bao nhiêu?", mode="bounded")
    )
    assert result.status == "clarify"
    assert provider.calls == 1


def test_gemini_sdk_configuration(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "offline-config-test")
    monkeypatch.setenv("GEMINI_MODEL", "configuration-only")
    from backend.generator import GeminiProvider

    provider = GeminiProvider(1)
    assert provider.remaining == 1
    provider.close()
