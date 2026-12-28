"""Bounded LangGraph workflow with explicit state and terminal results."""

import time
from typing import Literal, TypedDict
from pydantic import BaseModel
from backend.contracts import QueryRequest, QueryResult


class Route(BaseModel):
    status: Literal["retrieve", "clarify", "out_of_scope"]
    message: str = ""
    search_query: str = ""


class Assessment(BaseModel):
    sufficient: bool
    rewritten_query: str = ""


def bounded_query(service, request, provider, started, result):
    from langgraph.graph import StateGraph, START, END
    from backend.service import normalize, terminal_message

    class State(TypedDict, total=False):
        query: str
        evidence: list
        result: QueryResult
        retry: bool

    def route(state):
        import json

        decision = provider.complete(
            "Phân loại cho RoadLawQA. Phạm vi gồm Luật Đường bộ (hạ tầng, công trình, phân loại đường, "
            "định nghĩa kết cấu hạ tầng), Luật Trật tự an toàn giao thông và nghị định xử phạt. "
            "Chỉ out_of_scope khi rõ ràng ngoài các lĩnh vực này. Câu hỏi định nghĩa luật thuộc retrieve "
            "và không cần hỏi phương tiện. Nếu mức phạt phụ thuộc loại xe chưa có trong câu hỏi/"
            "history thì clarify. Dữ kiện user mới nhất ưu tiên. Ngoài giao thông thì out_of_scope. "
            "Query tìm kiếm phải giữ nguyên dữ kiện.\n"
            "Dùng cách diễn đạt pháp lý để tìm: vượt đèn đỏ tương ứng với không chấp hành "
            "hiệu lệnh của đèn tín hiệu giao thông. Luôn giữ loại phương tiện trong query.\n"
            + json.dumps(request.model_dump(), ensure_ascii=False),
            Route,
            started + 45,
        )
        if decision.status != "retrieve":
            result.status, result.text = decision.status, terminal_message(decision.status)
            return {"result": result}
        return {"query": decision.search_query.strip() or request.question}

    def retrieve(state):
        return {"evidence": service.retrieve(state["query"], request.k, result)}

    def assess(state):
        import json

        decision = provider.complete(
            "Đánh giá evidence đủ trả lời mọi vế không. Nếu thiếu, "
            "đề xuất một truy vấn mới giữ nguyên dữ kiện.\n"
            + json.dumps(
                {"question": request.question, "evidence": [e.model_dump() for e in state["evidence"]]},
                ensure_ascii=False,
            ),
            Assessment,
            started + 45,
        )
        rewritten = decision.rewritten_query.strip()
        retry = (
            not decision.sufficient
            and bool(rewritten)
            and normalize(rewritten).casefold() != normalize(state["query"]).casefold()
        )
        return {"retry": retry, "query": rewritten if retry else state["query"]}

    def retry_retrieve(state):
        found = service.retrieve(state["query"], request.k, result)
        merged = {e.chunk_id: e for e in state["evidence"] + found}
        return {"evidence": list(merged.values())}

    def finish(state):
        service.finalize(request, state["evidence"], provider, started, result)
        result.metrics["retrieval_calls"] = 2 if state.get("retry") else 1
        return {"result": result}

    graph = StateGraph(State)
    for name, node in [
        ("route", route),
        ("retrieve", retrieve),
        ("assess", assess),
        ("retry_retrieve", retry_retrieve),
        ("finish", finish),
    ]:
        graph.add_node(name, node)
    graph.add_edge(START, "route")
    graph.add_conditional_edges("route", lambda s: END if s.get("result") else "retrieve")
    graph.add_edge("retrieve", "assess")
    graph.add_conditional_edges("assess", lambda s: "retry_retrieve" if s["retry"] else "finish")
    graph.add_edge("retry_retrieve", "finish")
    graph.add_edge("finish", END)
    result = graph.compile().invoke({})["result"]
    result.metrics["total_ms"] = (time.perf_counter() - started) * 1000
    return result


def run_agent(query, chat_history=None):
    from backend.service import QAService

    history = []
    for m in chat_history or []:
        if isinstance(m, dict):
            history.append(m)
        else:
            history.append({"role": "user" if m.type == "human" else "assistant", "content": m.content})
    return QAService().query(QueryRequest(question=query, mode="bounded", history=history[-8:])).text


def run_agent_stream(query, chat_history=None):
    yield {"event": "stage_started", "stage": "bounded"}
    yield {"event": "final", "text": run_agent(query, chat_history)}
