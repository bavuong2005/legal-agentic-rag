import importlib
import json
import subprocess
import sys

import pytest

from backend.contracts import Answer, QueryRequest
from backend.retriever_custom import Retriever, rrf
from backend.service import QAService, validate_answer
from evaluation.metrics import coverage


@pytest.fixture(scope="module")
def retriever():
    return Retriever()


def test_snapshot_and_mapping(retriever):
    assert len(retriever.corpus.rows) == 2520
    first = retriever.search("không chấp hành hiệu lệnh đèn tín hiệu", 5)
    assert first == retriever.search("không chấp hành hiệu lệnh đèn tín hiệu", 5)
    for e in first:
        assert e.quote == retriever.corpus.by_id[e.chunk_id]["enriched_text"]


def test_unknown_query_is_empty(retriever):
    assert retriever.search("xyzzyunknownneveroccur", 5) == []


def test_explicit_provision_lookup(retriever):
    result = retriever.search("Điểm c khoản 7 Điều 7 Nghị định 168/2024/NĐ-CP phạt xe máy thế nào?", 5)
    assert [e.chunk_id for e in result] == ["nghidinhso-168-2024-NĐ-CP_D7_K7_c"]
    assert retriever.search("Điểm z khoản 7 Điều 7 Nghị định 168/2024/NĐ-CP", 5) == []


def test_dotenv_configuration_and_environment_precedence(tmp_path, monkeypatch):
    from backend import settings

    monkeypatch.setattr(settings, "ROOT", tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    (tmp_path / ".env").write_text(
        "GEMINI_API_KEY=configuration-test-only\nGEMINI_MODEL=file-model\n", "utf8"
    )
    assert settings.model_settings() == {"key": "configuration-test-only", "model": "file-model"}
    monkeypatch.setenv("GEMINI_MODEL", "environment-model")
    assert settings.model_settings()["model"] == "environment-model"


@pytest.mark.parametrize("question,k", [(" ", 5), ("x", 0), ("x", 16), ("a" * 2001, 5)])
def test_invalid_request(question, k):
    with pytest.raises(ValueError):
        QueryRequest(question=question, k=k)


def test_group_metric():
    groups = [[["A", "B"], ["C"]], [["D"]]]
    assert coverage(groups, ["A", "B"]) == {"coverage": 0.5, "all_evidence": 0}
    assert coverage(groups, ["C", "D"]) == {"coverage": 1, "all_evidence": 1}
    assert coverage([], []) is None
    assert coverage(groups, ["A", "A"])["coverage"] == 0


def test_rrf():
    ids, _ = rrf([["A", "B", "C"], ["B", "D", "A"]])
    assert ids[0] == "B"


def test_quote_validation(retriever):
    e = retriever.search("đèn tín hiệu", 1)[0]

    def answer(chunk, quote):
        return Answer(
            status="answered",
            claims=[{"text": "Quy định trong snapshot", "supports": [{"chunk_id": chunk, "quote": quote}]}],
        )

    assert validate_answer(answer(e.chunk_id, e.quote), [e])[1]
    assert not validate_answer(answer("unknown", e.quote), [e])[1]
    assert not validate_answer(answer(e.chunk_id, "invented quote"), [e])[1]


def test_numeric_punctuation_and_source_references(retriever):
    from backend.service import numeric_values

    assert numeric_values("04 điểm. 4,000,000 đồng") == numeric_values("4 điểm, 4.000.000 đồng.")
    e = retriever.search("điểm c khoản 7 Điều 7 Nghị định 168/2024/NĐ-CP", 1)[0]
    answer = Answer(
        status="answered",
        claims=[
            {
                "text": "Theo khoản 7 Điều 7 Nghị định 168/2024/NĐ-CP, phạt 4.000.000 đến 6.000.000 đồng.",
                "supports": [{"chunk_id": e.chunk_id, "quote": e.quote}],
            }
        ],
    )
    assert validate_answer(answer, [e])[1]
    answer.claims[0].text = "Phạt 9.000.000 đồng."
    assert not validate_answer(answer, [e])[1]


class ScriptedProvider:
    """Test double only; never used by runtime."""

    def __init__(self, calls):
        self.closed = False

    def count_tokens(self, text, deadline):
        return 100

    def complete(self, prompt, schema, deadline):
        payload = json.loads(prompt.split("\nEvidence JSON:\n", 1)[1])
        e = payload[0]
        return Answer(
            status="answered",
            claims=[
                {
                    "text": "Quy định trong snapshot",
                    "supports": [{"chunk_id": e["chunk_id"], "quote": e["quote"]}],
                }
            ],
        )

    def close(self):
        self.closed = True


def test_service_linear_and_search(retriever):
    service = QAService(retriever, ScriptedProvider)
    result = service.query(QueryRequest(question="đèn tín hiệu", mode="linear", k=2))
    assert result.status == "answered"
    assert len(result.evidence) == 1
    assert len(result.metrics["before_packing"]) == 2
    assert service.query(QueryRequest(question="đèn tín hiệu", k=1)).status == "search_results"


def test_temporal_scope(retriever):
    result = QAService(retriever).query(QueryRequest(question="Mức phạt hiện nay?", mode="linear"))
    assert result.status == "insufficient_evidence"


def test_import_has_no_connections(tmp_path):
    modules = ["backend.build_index", "backend.agent", "backend.generator", "backend.retriever_custom"]
    for name in modules:
        importlib.import_module(name)
    code = "import sys; sys.path.insert(0, sys.argv[1]); import backend.build_index, backend.agent"
    from backend.settings import ROOT

    subprocess.run([sys.executable, "-c", code, str(ROOT)], cwd=tmp_path, check=True)


def test_parser_full_head_and_bullet(tmp_path, monkeypatch):
    from backend import clean_and_split as p

    raw = tmp_path / "sample.txt"
    raw.write_text("Điều 1. Thử\n1. " + "Điều kiện " * 100 + "\na) Áp dụng với X:\n- A\n- B", "utf8")
    monkeypatch.setattr(p, "OUT_DIR", tmp_path / "out")
    rows = p.process_one("Luật số 35/2024/QH15", str(raw))
    assert len(rows) == 2
    assert len(rows[0]["clause_head_full"]) > 400
    assert "Áp dụng với X" in rows[0]["text"]


def test_ui_search():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(
        str(__import__("backend.settings", fromlist=["ROOT"]).ROOT / "frontend/app.py")
    ).run(timeout=45)
    assert not app.exception
    app.chat_input[0].set_value("Điều 1 Luật Đường bộ").run(timeout=45)
    assert not app.exception
    assert app.session_state["messages"][-1]["result"]["status"] == "search_results"
