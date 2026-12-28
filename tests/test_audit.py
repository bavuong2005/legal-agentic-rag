import json
from types import SimpleNamespace
import unicodedata

import pytest

from backend import settings
from backend.contracts import Answer, QueryRequest, QueryResult
from backend.corpus import Corpus
from backend.generator import ProviderError, evidence_payload
from backend.quiz import Quiz, generate_from_context
from backend.retriever_custom import Retriever
from backend.service import QAService, validate_answer
from backend.weaviate_backend import verify_collection
from evaluation.run import RunBudget, stage_scores


@pytest.fixture(scope="module")
def engine():
    return Retriever(tokenizer="whitespace")


def test_snapshot_requires_every_document(tmp_path):
    manifest = (settings.DATA / "corpus_manifest.json").read_bytes()
    (tmp_path / "corpus_manifest.json").write_bytes(manifest)
    (tmp_path / "processed").mkdir()
    path = next((settings.DATA / "processed").glob("*.json"))
    (tmp_path / "processed" / path.name).write_bytes(path.read_bytes())
    with pytest.raises(ValueError, match="cover"):
        Corpus(tmp_path)


def test_dataset_gold_matches_workbook(engine):
    load_workbook = pytest.importorskip("openpyxl").load_workbook

    cases = [
        json.loads(line)
        for line in (settings.ROOT / "evaluation/data/qa_legacy.jsonl").read_text("utf8").splitlines()
    ]
    book = load_workbook(
        next((settings.DATA / "benchmark").glob("groundtruth*.xlsx")), read_only=True, data_only=True
    )
    try:
        original = [
            (str(int(r[0])), *r[1:5])
            for r in book.worksheets[0].values
            if isinstance(r[0], (int, float)) and r[2]
        ]
    finally:
        book.close()
    assert [
        (c["id"], c["category"], c["question"], c["gold_answer"], c["gold_citations_raw"]) for c in cases
    ] == original
    for case in cases:
        if case["evidence_groups"]:
            assert case["corpus_version"] == engine.corpus.version
            assert all(i in engine.corpus.by_id for g in case["evidence_groups"] for s in g for i in s)


def test_unicode_lookup_and_multi_law(engine):
    question = "Khoản 4 Điều 2 Luật đường bộ"
    assert engine.search(unicodedata.normalize("NFD", question)) == engine.search(question)
    results = engine.search("Điều 2 Luật 35/2024 và Luật 36/2024")
    # A query naming both documents must not be constrained to the first statute.
    assert results != engine.search("Điều 2 Luật 35/2024")


def test_budget_survives_restart(tmp_path):
    RunBudget(tmp_path, 1).reserve()
    restored = RunBudget(tmp_path, 1)
    with pytest.raises(ProviderError, match="budget_exhausted"):
        restored.reserve()
    assert restored.spent == 1


def test_fine_for_multiple_participants_requires_user_context(engine):
    from backend.service import ambiguous_penalty

    items = [
        engine.corpus.evidence(engine.corpus.by_id["nghidinhso-168-2024-NĐ-CP_" + suffix], 1.0)
        for suffix in ("D7_K7_c", "D8_K7_c")
    ]
    request = QueryRequest(question="Hành vi này bị xử phạt thế nào?")
    assert ambiguous_penalty(request, items, engine.corpus)
    request = QueryRequest(question=request.question, history=[{"role": "user", "content": "Tôi lái ô tô."}])
    assert not ambiguous_penalty(request, items, engine.corpus)
    assert not ambiguous_penalty(QueryRequest(question="So sánh mức phạt"), items, engine.corpus)


def test_packing_score_is_separate_from_cited_ids(engine):
    evidence = engine.search("Điều 1 Luật Đường bộ", 1)
    item = evidence[0].chunk_id
    r = QueryResult(
        request_id="sample",
        corpus_version=engine.corpus.version,
        status="insufficient_evidence",
        text="",
        metrics={"before_packing": [item], "sent_ids": [], "retrieval_passes": [{"candidates": [item]}]},
    )
    scores = stage_scores([[[item]]], r)
    assert scores["coverage5"]["all_evidence"] == 1
    assert scores["coverage_sent"]["all_evidence"] == 0
    assert scores["coverage_cited"] is None
    skipped = QAService(engine).query(QueryRequest(question="Mức phạt hôm nay?", mode="linear"))
    assert skipped.status == "insufficient_evidence" and "retrieval_passes" not in skipped.metrics


def test_token_count_matches_evidence_actually_sent(engine):
    class Provider:
        counted = []

        def count_tokens(self, text, deadline):
            self.counted.append(text)
            return 5000 if len(json.loads(text)) > 1 else 30

        def complete(self, prompt, schema, deadline):
            assert prompt.endswith(self.counted[-1])
            return Answer(status="insufficient_evidence", message="Unverified model conclusion")

        def close(self):
            pass

    p = Provider()
    result = QAService(engine, lambda calls: p).query(
        QueryRequest(question="đèn tín hiệu", mode="linear", k=2)
    )
    assert len(p.counted) == 2 and len(result.metrics["sent_ids"]) == 1
    assert result.status == "insufficient_evidence" and "Unverified" not in result.text
    assert p.counted[-1] == evidence_payload(engine.search("đèn tín hiệu", 1))


def test_numbers_cannot_borrow_fine_from_article(engine):
    e = engine.search("Điểm c khoản 7 Điều 7 Nghị định 168/2024", 1)[0]
    answer = Answer(
        status="answered",
        claims=[{"text": "Phạt 7 triệu đồng.", "supports": [{"chunk_id": e.chunk_id, "quote": e.quote}]}],
    )
    assert not validate_answer(answer, [e])[1]


@pytest.mark.parametrize("revision", ["main", "develop", "v1.0", "abc123", None])
def test_reject_mutable_model_revision(revision):
    with pytest.raises(ValueError, match="commit"):
        settings.require_commit(revision)


def test_weaviate_rejects_duplicate_even_if_id_set_matches():
    row = SimpleNamespace(properties={"chunk_id": "A", "index_version": "version"})
    exact = SimpleNamespace(ids=["A"], manifest={"version": "version"})
    verify_collection(SimpleNamespace(iterator=lambda: iter([row])), exact)
    with pytest.raises(ValueError, match="Duplicate"):
        verify_collection(SimpleNamespace(iterator=lambda: iter([row, row])), exact)


def test_exact_cosine_uses_id_to_break_ties():
    import numpy as np
    from backend.dense_local import ExactDense

    # Isolate matrix scoring from model loading with a known unit query.
    dense = ExactDense.__new__(ExactDense)
    dense.ids = ["B", "A", "C"]
    dense.matrix = np.array([[1, 0], [1, 0], [0, 1]], dtype=np.float32)
    dense.model = SimpleNamespace(encode=lambda *args, **kwargs: np.array([1, 0], dtype=np.float32))
    assert dense.search("query", 3) == [("A", 1.0), ("B", 1.0), ("C", 0.0)]


def test_citation_number_cannot_support_a_currency_amount(engine):
    e = engine.corpus.evidence(engine.corpus.by_id["nghidinhso-168-2024-NĐ-CP_D7_K7_c"], 1)
    answer = Answer(
        status="answered",
        claims=[{"text": "Phạt 7 triệu đồng.", "supports": [{"chunk_id": e.chunk_id, "quote": e.quote}]}],
    )
    assert not validate_answer(answer, [e])[1]


@pytest.mark.parametrize("option", [" ", " answer A "])
def test_quiz_rejects_blank_or_duplicate_choices(option):
    response = Quiz(
        questions=[
            {
                "question": "Question?",
                "options": {"A": "Answer A", "B": option, "C": "c", "D": "d"},
                "correct_answer": "C",
                "explanation": "Explanation",
                "chunk_id": "A",
            }
        ]
    )
    provider = SimpleNamespace(complete=lambda *_: response)
    with pytest.raises(ProviderError, match="invalid_quiz"):
        generate_from_context("context", 1, {"A": "Citation"}, provider)
def test_penalty_claim_needs_clause_head_as_well_as_point():
    from backend.corpus import Corpus
    from backend.contracts import Answer, Claim, Support
    from backend.service import validate_answer

    corpus = Corpus()
    row = corpus.by_id["nghidinhso-168-2024-NĐ-CP_D7_K2_h"]
    evidence = corpus.evidence(row, 0)
    head = row["clause_head_full"]
    support = Support(chunk_id=evidence.chunk_id, quote=row["text"])
    answer = Answer(status="answered", claims=[Claim(text=head, supports=[support])])
    assert not validate_answer(answer, [evidence])[1]
    answer.claims[0].supports.append(Support(chunk_id=evidence.chunk_id, quote=head))
    assert validate_answer(answer, [evidence])[1] == [evidence]

