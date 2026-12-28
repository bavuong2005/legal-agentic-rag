"""HTTP contract and parity tests. No hosted calls are needed."""

import pytest
from fastapi.testclient import TestClient

from backend.api import app
from backend.contracts import QueryRequest
from backend.generator import ProviderError
from backend.generator import provider_error_code


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as client:
        yield client


def test_search_service_parity_and_location(client):
    request = QueryRequest(question="Khoản 4 Điều 2 Luật Đường bộ", k=1)
    expected = app.state.service.query(request)
    response = client.post("/api/v1/query", json=request.model_dump())
    assert response.status_code == 200
    actual = response.json()
    assert actual["status"] == expected.status == "search_results"
    assert actual["evidence"] == [e.model_dump() for e in expected.evidence]
    evidence = actual["evidence"][0]
    for path in ("/api/v1/passages/" + evidence["chunk_id"], "/api/v1/documents/L35-2024-QH15/2"):
        assert client.get(path, params={"version": "obsolete"}).status_code == 409
        assert client.get(path, params={"version": evidence["corpus_version"]}).status_code == 200
    location = client.get("/api/v1/passages/" + evidence["chunk_id"]).json()
    detail = client.get("/api/v1/documents/{law_code}/{article_no}".format(**location)).json()
    assert (
        next(p["quote"] for p in detail["passages"] if p["chunk_id"] == evidence["chunk_id"])
        == evidence["quote"]
    )


def test_catalog_and_bounds(client):
    catalog = client.get("/api/v1/documents").json()
    assert len(catalog["documents"]) == 3
    assert sum(len(law["articles"]) for law in catalog["documents"]) == 230
    assert client.get("/api/v1/health").json()["corpus_version"] == catalog["corpus_version"]
    assert client.get("/api/v1/passages/absent").status_code == 404
    assert client.get("/api/v1/documents/missing/7").status_code == 404
    assert client.post("/api/v1/query", json={"question": " ", "k": 16}).status_code == 422
    assert client.post("/api/v1/quiz", json={"topic": " "}).status_code == 422


@pytest.mark.parametrize(
    ("code", "status"),
    [("provider_http_429", 429), ("deadline_exceeded", 504), ("provider_not_configured", 503)],
)
def test_provider_errors_are_typed(client, monkeypatch, code, status):
    def fail(*args):
        raise ProviderError(code)

    monkeypatch.setattr(app.state.service, "provider_factory", fail)
    monkeypatch.setattr("backend.api.make_quiz", fail)
    for endpoint, payload in [
        ("quiz", {"random_mode": True}),
        ("query", {"mode": "linear", "question": "Điều 1 Luật Đường bộ"}),
    ]:
        response = client.post("/api/v1/" + endpoint, json=payload)
        assert response.status_code == status
        assert response.json()["error_code"] == code
        assert response.json()["request_id"]


def test_temporal_guard_and_empty_search(client):
    response = client.post("/api/v1/query", json={"question": "Luật mới nhất?", "mode": "bounded"})
    assert response.json()["status"] == "insufficient_evidence"
    result = client.post("/api/v1/query", json={"question": "zxqnntp"}).json()
    assert result["status"] == "search_results" and not result["evidence"]


def test_all_articles_preserve_corpus_leaf_ids(client):
    ids = []
    for law in client.get("/api/v1/documents").json()["documents"]:
        for article in law["articles"]:
            path = "/api/v1/documents/{}/{}".format(law["code"], article["number"])
            ids.extend(p["chunk_id"] for p in client.get(path).json()["passages"])
    assert len(ids) == len(set(ids)) == len(app.state.library.corpus.rows)
    assert set(ids) == set(app.state.library.corpus.by_id)


def test_timeout_and_quota_keep_safe_error_codes():
    from httpx import ReadTimeout

    class Quota(Exception):
        code = 429

    assert provider_error_code(ReadTimeout("private text"), "token_count_failed") == "deadline_exceeded"
    assert provider_error_code(Quota("private text"), "token_count_failed") == "provider_http_429"
