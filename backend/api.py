"""HTTP boundary for the research workspace, served on the same origin as its assets."""

from contextlib import asynccontextmanager
import re
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from backend.contracts import QueryRequest, QueryResult
from backend.generator import ProviderError
from backend.quiz import Question, make_quiz
from backend.service import QAService
from backend.settings import ROOT


class Article(BaseModel):
    number: str
    title: str
    chapter: str
    section: str


class Document(BaseModel):
    code: str
    name: str
    official_url: str
    effective_from: str | None
    review_status: str
    articles: list[Article]


class Catalog(BaseModel):
    corpus_version: str
    documents: list[Document]


class Passage(BaseModel):
    chunk_id: str
    citation: str
    header: str
    text: str
    clause_head: str
    quote: str


class ArticleDetail(BaseModel):
    article: Article
    law_code: str
    passages: list[Passage]


class Location(BaseModel):
    law_code: str
    article_no: str


class QuizRequest(BaseModel):
    topic: str = Field(default="", max_length=2000)
    num_questions: int = Field(default=3, ge=1, le=20)
    random_mode: bool = False

    @model_validator(mode="after")
    def require_topic_or_random(self):
        if not self.random_mode and not self.topic.strip():
            raise ValueError("Cần chủ đề hoặc chế độ ngẫu nhiên.")
        return self


class CitedQuestion(Question):
    citation: str
    corpus_version: str


class Failure(BaseModel):
    error_code: str
    request_id: str


def error_status(code):
    if code == "provider_http_429":
        return 429
    if code in {"deadline_exceeded", "provider_http_408", "provider_http_504"}:
        return 504
    return 503


class Library:
    """Small, read-only projections of the snapshot already loaded by the retriever."""

    def __init__(self, corpus):
        self.corpus = corpus
        self.by_article = {}
        documents = {}
        for row in corpus.rows:
            key = row["law_code"], row["article_no"]
            code, number = key
            if code not in documents:
                meta = corpus.documents[row["source_file"]]
                documents[code] = Document(code=code, name=row["law"], articles=[], **meta)
            if key not in self.by_article:
                article = Article(
                    number=number,
                    title=row["article_title"],
                    chapter=row["chapter"] or "",
                    section=row["section"] or "",
                )
                documents[code].articles.append(article)
                self.by_article[key] = (article, [])
            self.by_article[key][1].append(row)
        for doc in documents.values():
            doc.articles.sort(key=lambda a: int(a.number))
        self.catalog = Catalog(corpus_version=corpus.version, documents=list(documents.values()))

    def article(self, code, number):
        if (code, number) not in self.by_article:
            raise HTTPException(404, "Không tìm thấy điều trong snapshot.")
        article, rows = self.by_article[code, number]

        def order(row):
            # Vietnamese legal point order places đ immediately after d.
            point = row["point"] or ""
            window = re.search(r"_w(\d+)$", row["id"])
            return (
                int(row["clause_no"] or 0),
                point.replace("đ", "d~"),
                int(row["bullet_idx"] or 0),
                int(window[1]) if window else 0,
            )

        return ArticleDetail(
            article=article,
            law_code=code,
            passages=[
                Passage(
                    chunk_id=r["id"],
                    citation=r["display_citation"],
                    header=r["header"],
                    text=r["text"],
                    clause_head=r.get("clause_head_full") or r.get("clause_head") or "",
                    quote=r["enriched_text"],
                )
                for r in sorted(rows, key=order)
            ],
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    service = QAService()
    app.state.service = service
    app.state.library = Library(service.retriever.corpus)
    try:
        yield
    finally:
        dense = getattr(service.retriever, "dense", None)
        if hasattr(dense, "close"):
            dense.close()
        from backend.retriever_custom import default_retriever

        default_retriever.cache_clear()


app = FastAPI(title="RoadLawQA Workspace", version="1.0", lifespan=lifespan)


@app.get("/api/v1/health")
def health():
    return {"status": "ready", "corpus_version": app.state.library.catalog.corpus_version}


@app.get("/api/v1/documents", response_model=Catalog)
def documents():
    return app.state.library.catalog


def check_snapshot(version):
    if version is not None and version != app.state.library.catalog.corpus_version:
        raise HTTPException(409, "Căn cứ thuộc một phiên dữ liệu khác.")


@app.get("/api/v1/documents/{law_code}/{article_no}", response_model=ArticleDetail)
def article(law_code: str, article_no: str, version: str | None = None):
    check_snapshot(version)
    return app.state.library.article(law_code, article_no)


@app.get("/api/v1/passages/{chunk_id}", response_model=Location)
def locate(chunk_id: str, version: str | None = None):
    check_snapshot(version)
    row = app.state.library.corpus.by_id.get(chunk_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy căn cứ trong snapshot.")
    return Location(law_code=row["law_code"], article_no=row["article_no"])


@app.post(
    "/api/v1/query",
    response_model=QueryResult,
    responses={code: {"model": QueryResult} for code in (429, 503, 504)},
)
def query(request: QueryRequest):
    result = app.state.service.query(request)
    if result.status == "unavailable":
        return JSONResponse(result.model_dump(mode="json"), status_code=error_status(result.error_code))
    return result


@app.post(
    "/api/v1/quiz",
    response_model=list[CitedQuestion],
    responses={code: {"model": Failure} for code in (429, 503, 504)},
)
def quiz(request: QuizRequest):
    try:
        items = make_quiz(request.topic.strip(), request.num_questions, request.random_mode)
        return [
            CitedQuestion(**item, corpus_version=app.state.library.catalog.corpus_version) for item in items
        ]
    except (ProviderError, ImportError, RuntimeError) as exc:
        code = (
            str(exc)
            if isinstance(exc, ProviderError)
            else ("missing_dependency" if isinstance(exc, ImportError) else "dependency_failed")
        )
        failure = Failure(error_code=code, request_id=str(uuid.uuid4()))
        return JSONResponse(failure.model_dump(), status_code=error_status(code))


# Register after the API routes. UI navigation uses a hash, including on static hosting.
web_dist = ROOT / "web" / "dist"
if web_dist.is_dir():
    app.mount("/", StaticFiles(directory=web_dist, html=True), name="workspace")
