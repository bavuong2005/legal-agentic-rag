"""Deterministic lexical retrieval with optional exact dense fusion."""

from functools import lru_cache
import random
import re
import unicodedata
from backend.corpus import Corpus


def tokenize(text, tokenizer="pyvi"):
    text = unicodedata.normalize("NFC", text).lower()
    if tokenizer == "pyvi":
        from pyvi import ViTokenizer

        text = ViTokenizer.tokenize(text)
    return re.findall(r"\w+", text)


def tune_alpha(query, base_alpha=0.55):
    if re.search(r"(điều|khoản|chương|mục)\s+[\divxlc]+", query, re.I):
        return 0.30
    if re.search(r"\d+\s*(triệu|đồng|km/h|ngày|tháng|năm)", query, re.I):
        return 0.40
    return 0.75


def rrf(rankings):
    scores = {}
    for ranking in rankings:
        for rank, item in enumerate(dict.fromkeys(ranking), 1):
            scores[item] = scores.get(item, 0) + 1 / (60 + rank)
    return sorted(scores, key=lambda item: (-scores[item], item)), scores


class Retriever:
    def __init__(self, corpus=None, tokenizer="pyvi", method="bm25", dense=None, reranker=None):
        from rank_bm25 import BM25Okapi

        self.corpus = corpus or Corpus()
        self.tokenizer = tokenizer
        self.method, self.dense, self.reranker = method, dense, reranker
        fields = ("law_code", "article_no", "article_title", "clause_no", "point", "clause_head", "text")
        self.bm25 = BM25Okapi(
            [tokenize(" ".join(str(r.get(f) or "") for f in fields), tokenizer) for r in self.corpus.rows]
        )

    def search(self, question, k=5, *, trace=None):
        if not 1 <= k <= 30:
            raise ValueError("k must be between 1 and 30")
        question = unicodedata.normalize("NFC", question)
        scores = self.bm25.get_scores(tokenize(question, self.tokenizer))
        lexical_scores = {r["id"]: float(score) for r, score in zip(self.corpus.rows, scores)}
        lexical = sorted(
            [(r["id"], float(score)) for r, score in zip(self.corpus.rows, scores) if score > 0],
            key=lambda pair: (-pair[1], pair[0]),
        )[:20]
        articles = re.findall(r"\bđiều\s+(\d+)\b", question, re.I)
        article = articles[0] if len(set(articles)) == 1 else None
        clauses = re.findall(r"\bkhoản\s+(\d+)\b", question, re.I)
        clause = clauses[0] if len(set(clauses)) == 1 else None
        points = re.findall(r"\bđiểm\s+([a-zđ])\b", question, re.I)
        point = points[0].lower() if len(set(points)) == 1 else None
        laws = [
            code
            for pattern, code in (
                (r"\b35/2024\b|\bluật đường bộ\b", "L35-2024-QH15"),
                (r"\b36/2024\b|\bluật trật tự\b", "L36-2024-QH15"),
                (r"\b168/2024\b", "ND168-2024"),
            )
            if re.search(pattern, question, re.I)
        ]
        matches = None
        if article and len(laws) == 1:
            matches = [
                r["id"]
                for r in self.corpus.rows
                if r["article_no"] == article
                and r["law_code"] == laws[0]
                and (clause is None or r["clause_no"] == clause)
                and (point is None or (r.get("point") or "").lower() == point)
            ]
            lexical = sorted(
                [(item, lexical_scores.get(item, 0.0)) for item in matches],
                key=lambda pair: (-pair[1], pair[0]),
            )[:20]
        ranked = [item for item, _ in lexical]
        merged = dict(lexical)
        dense = []
        if self.method != "bm25":
            if self.dense is None:
                raise ValueError("Dense backend is required")
            dense = self.dense.search(question, 20)
            if self.method == "dense":
                ranked, merged = [i for i, _ in dense], dict(dense)
            elif self.method == "rrf":
                ranked, merged = rrf([ranked, [i for i, _ in dense]])
            elif self.method == "hybrid-alpha":
                alpha = tune_alpha(question)
                maximum = max(merged.values(), default=0) or 1
                merged = {i: (1 - alpha) * s / maximum for i, s in lexical}
                for item, score in dense:
                    merged[item] = merged.get(item, 0) + alpha * score
                ranked = sorted(merged, key=lambda i: (-merged[i], i))
            else:
                raise ValueError("Unknown retriever")
        if matches is not None:
            allowed = set(matches)
            ranked = [item for item in ranked if item in allowed]
        candidates = ranked[:20]
        if trace is not None:
            trace.update(lexical=[i for i, _ in lexical], dense=[i for i, _ in dense], candidates=candidates)
        if self.reranker and candidates:
            values = self.reranker.predict(
                [[question, self.corpus.by_id[i]["enriched_text"]] for i in candidates]
            )
            merged = dict(zip(candidates, map(float, values)))
            candidates = sorted(candidates, key=lambda i: (-merged[i], i))
        if trace is not None:
            trace["reranked"] = candidates
        return [
            self.corpus.evidence(self.corpus.by_id[i], merged[i], {"final": n})
            for n, i in enumerate(candidates[:k], 1)
        ]


@lru_cache(maxsize=1)
def default_retriever():
    import os

    engine = Retriever(method=os.getenv("RETRIEVER", "bm25"))
    if engine.method != "bm25":
        from backend.dense_local import ExactDense
        from backend.settings import ARTIFACTS

        version = os.environ["INDEX_VERSION"]
        if not version.isalnum():
            raise ValueError("Invalid index version")
        engine.dense = ExactDense(engine.corpus, ARTIFACTS / "indexes" / version)
        if os.getenv("DENSE_BACKEND", "exact") == "weaviate":
            from backend.weaviate_backend import WeaviateDense

            engine.dense = WeaviateDense(engine.dense, engine.corpus)
    if os.getenv("RERANK", "off") == "on":
        from sentence_transformers import CrossEncoder
        from backend.settings import require_commit

        revision = require_commit(os.environ.get("RERANKER_REVISION"))
        engine.reranker = CrossEncoder(
            "BAAI/bge-reranker-v2-m3", revision=revision, device="cpu", local_files_only=True
        )
    return engine


def retrieve(question, k=5, raw=False):
    engine = default_retriever()
    result = engine.search(question, int(k))
    if raw:
        return [{"props": engine.corpus.by_id[e.chunk_id], "score": e.score} for e in result]
    return "\n\n".join(f"[Căn cứ: {e.citation}]\n{e.quote}" for e in result), [e.citation for e in result]


def retrieve_random(k=10, seed=None):
    corpus = default_retriever().corpus
    return [
        {"props": row, "score": 0.0}
        for row in random.Random(seed).sample(corpus.rows, min(k, len(corpus.rows)))
    ]
