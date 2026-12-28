"""Schema-validated quiz generation sharing the evidence contract."""

import json
import time
from typing import Literal
from pydantic import BaseModel, Field
from backend.generator import GeminiProvider, ProviderError
from backend.prompts import QUIZ_PROMPT
from backend.retriever_custom import default_retriever, retrieve_random


class Question(BaseModel):
    question: str = Field(min_length=1)
    options: dict[str, str]
    correct_answer: Literal["A", "B", "C", "D"]
    explanation: str = Field(min_length=1)
    chunk_id: str


class Quiz(BaseModel):
    questions: list[Question]


def generate_from_context(context, num_questions=3, allowed=None, provider=None):
    if not 1 <= num_questions <= 20:
        raise ValueError("Question count must be 1..20")
    if allowed is None:
        raise ValueError("Quiz generation requires evidence IDs")
    owns_provider = provider is None
    provider = provider or GeminiProvider(1)
    try:
        response = provider.complete(
            QUIZ_PROMPT.format(num_questions=num_questions, context=context),
            Quiz,
            time.perf_counter() + 45,
        )
        seen = set()
        for q in response.questions:
            if (
                set(q.options) != set("ABCD")
                or any(not v.strip() for v in q.options.values())
                or len({" ".join(v.split()).casefold() for v in q.options.values()}) != 4
                or not q.question.strip()
                or not q.explanation.strip()
                or q.chunk_id not in allowed
                or " ".join(q.question.split()).casefold() in seen
            ):
                raise ProviderError("invalid_quiz")
            seen.add(" ".join(q.question.split()).casefold())
        if len(response.questions) != num_questions:
            raise ProviderError("invalid_quiz_count")
        return [dict(q.model_dump(), citation=allowed[q.chunk_id]) for q in response.questions]
    finally:
        if owns_provider:
            provider.close()


def make_quiz(topic="", num_questions=3, random_mode=False, seed=None, provider=None):
    if not 1 <= num_questions <= 20 or len(topic) > 2000:
        raise ValueError("Topic is limited to 2000 characters and question count to 1..20")
    engine = default_retriever()
    if random_mode:
        rows = [x["props"] for x in retrieve_random(12, seed)]
        evidence = [engine.corpus.evidence(r, 0) for r in rows]
    else:
        evidence = engine.search(topic, 5)
    if not evidence:
        return []
    return generate_from_context(
        json.dumps([e.model_dump() for e in evidence], ensure_ascii=False),
        num_questions,
        {e.chunk_id: e.citation for e in evidence},
        provider=provider,
    )
