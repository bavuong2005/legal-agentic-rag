"""One service for CLI, Streamlit and evaluation."""

import re
import time
import unicodedata
import uuid
from decimal import Decimal
from backend.contracts import Answer, QueryRequest, QueryResult
from backend.generator import GeminiProvider, ProviderError, answer_prompt
from backend.retriever_custom import default_retriever


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def numeric_values(text):
    values = set()
    for token in re.findall(r"\d+(?:[.,]\d+)*", text):
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", token):
            token = token.replace(".", "").replace(",", "")
        else:
            token = token.replace(",", ".")
        try:
            values.add(Decimal(token))
        except ArithmeticError:
            values.add(token)
    return values


_NUMBER = r"\d+(?:[.,]\d+)*"
_AMOUNT = re.compile(
    rf"(?:({_NUMBER})\s*(?:đến|[-–])\s*)?({_NUMBER})\s*(nghìn|ngàn|triệu|tỷ)?\s*(?:đồng|vnd)\b", re.I
)


def monetary_values(text):
    scales = {"": 1, "nghìn": 1000, "ngàn": 1000, "triệu": 10**6, "tỷ": 10**9}
    amounts = set()
    for lower, upper, scale in _AMOUNT.findall(normalize(text).lower()):
        for number in (lower, upper):
            for value in numeric_values(number):
                if isinstance(value, Decimal):
                    amounts.add(value * scales[scale])
    return amounts


def validate_answer(answer, evidence):
    sent = {e.chunk_id: e.quote for e in evidence}
    citations = {e.chunk_id: e.citation for e in evidence}
    if answer.status != "answered":
        return terminal_message(answer.status), []
    if not answer.claims:
        return "Chưa đủ căn cứ để kết luận.", []
    for claim in answer.claims:
        for support in claim.supports:
            quote = normalize(support.quote)
            if support.chunk_id not in sent or not quote or quote not in normalize(sent[support.chunk_id]):
                return "Trích dẫn không hợp lệ, cần kiểm tra lại nguồn.", []
        # This is a numeric consistency heuristic, not semantic entailment.
        numbers = numeric_values(claim.text)
        cited = " ".join(s.quote + " " + citations[s.chunk_id] for s in claim.supports)
        quoted = " ".join(s.quote for s in claim.supports)
        if not numbers <= numeric_values(cited) or not monetary_values(claim.text) <= monetary_values(quoted):
            return "Chưa xác minh được số liệu từ trích dẫn.", []
    used = {s.chunk_id for c in answer.claims for s in c.supports}
    return "\n\n".join(c.text for c in answer.claims), [e for e in evidence if e.chunk_id in used]


def terminal_message(status):
    return {
        "clarify": "Bạn có thể nêu rõ phương tiện, hành vi và tình huống cần tra cứu?",
        "out_of_scope": "Câu hỏi nằm ngoài phạm vi của ba văn bản giao thông trong snapshot.",
        "insufficient_evidence": "Chưa đủ căn cứ trong các đoạn tìm được để kết luận.",
    }[status]


_PARTICIPANT = re.compile(
    r"\b(ô tô|ôtô|xe (?:con|hơi|tải|khách|buýt|máy|mô tô|gắn máy|đạp|thô sơ|điện|chuyên dùng|đầu kéo)|"
    r"mô tô|môtô|đi bộ|vật nuôi|máy kéo)\b",
    re.I,
)


def ambiguous_penalty(request, evidence, corpus):
    """Abstain from choosing between participant-specific traffic-rule articles."""
    question = normalize(request.question).lower()
    if not re.search(r"\b(phạt|chế tài)\b", question):
        return False
    if re.search(r"\b(điều\s+\d+|so sánh|từng loại|các loại|tất cả|những loại)\b", question):
        return False
    user_texts = [question, *(normalize(m.content) for m in request.history if m.role == "user")]
    if any(_PARTICIPANT.search(t) for t in user_texts):
        return False
    targets = set()
    for item in evidence:
        row = corpus.by_id[item.chunk_id]
        title = row["article_title"]
        if row["law_code"] == "ND168-2024" and "vi phạm quy tắc giao thông" in title.lower():
            participant = _PARTICIPANT.search(title)
            if participant:
                targets.add(participant.group().lower())
    return len(targets) > 1


class QAService:
    def __init__(self, retriever=None, provider_factory=GeminiProvider):
        self.retriever = retriever or default_retriever()
        self.provider_factory = provider_factory

    def retrieve(self, question, k, result):
        trace = {}
        evidence = self.retriever.search(question, k, trace=trace)
        result.metrics.setdefault("retrieval_passes", []).append(trace)
        return evidence

    def query(self, request: QueryRequest):
        started = time.perf_counter()
        result = QueryResult(
            request_id=str(uuid.uuid4()),
            status="insufficient_evidence",
            text="Không tìm thấy căn cứ.",
            corpus_version=self.retriever.corpus.version,
        )
        provider = None
        usage_start = 0
        try:
            if request.mode != "search" and re.search(
                r"hiện nay|hiện tại|hiện hành|hôm nay|mới nhất|bây giờ|năm\s+20\d\d|ngày\s+\d|\b\d{1,2}[/.-]\d{1,2}[/.-]20\d\d\b",
                normalize(request.question),
                re.I,
            ):
                result.text = (
                    "Snapshot chưa xác minh hiệu lực tại ngày được hỏi. Hãy dùng chế độ tra cứu để xem nguồn."
                )
                return result
            if request.mode == "bounded":
                from backend.agent import bounded_query

                provider = self.provider_factory(3)
                usage_start = len(getattr(provider, "usage", []))
                return bounded_query(self, request, provider, started, result)
            evidence = self.retrieve(request.question, request.k, result)
            result.metrics["before_packing"] = [e.chunk_id for e in evidence]
            result.evidence = evidence
            if request.mode == "search":
                result.status = "search_results"
                result.text = f"Tìm thấy {len(evidence)} đoạn trong snapshot."
                return result
            if not evidence:
                return result
            provider = self.provider_factory(1)
            usage_start = len(getattr(provider, "usage", []))
            return self.finalize(request, evidence, provider, started, result)
        except ProviderError as exc:
            result.status, result.error_code = "unavailable", str(exc)
            result.text = "Dịch vụ sinh câu trả lời chưa sẵn sàng. Có thể chuyển sang tra cứu."
        except ImportError:
            result.status, result.error_code = "unavailable", "missing_dependency"
            result.text = "Dịch vụ sinh câu trả lời chưa sẵn sàng. Có thể chuyển sang tra cứu."
        except Exception:
            result.status, result.error_code = "unavailable", "dependency_failed"
            result.text = "Không thể xử lý yêu cầu. Dùng request ID để kiểm tra."
        finally:
            result.metrics["total_ms"] = (time.perf_counter() - started) * 1000
            if provider:
                result.metrics["usage"] = getattr(provider, "usage", [])[usage_start:]
                provider.close()
        return result

    def finalize(self, request, evidence, provider, started, result=None):
        result = result or QueryResult(
            request_id=str(uuid.uuid4()),
            status="insufficient_evidence",
            text="",
            corpus_version=self.retriever.corpus.version,
        )
        from backend.generator import evidence_payload

        packed = list(evidence)
        result.metrics["before_packing"] = [e.chunk_id for e in evidence]
        if ambiguous_penalty(request, evidence, self.retriever.corpus):
            result.status = "clarify"
            result.text = "Bạn tham gia giao thông bằng phương tiện nào, hay đang đi bộ?"
            result.evidence = []
            result.metrics["sent_ids"] = []
            return result
        while packed:
            count = provider.count_tokens(evidence_payload(packed), started + 45)
            if count <= 4000:
                break
            packed.pop()
        result.metrics["sent_ids"] = [e.chunk_id for e in packed]
        if not packed:
            result.text = "Không đủ ngân sách context cho bằng chứng."
            return result
        answer = provider.complete(
            answer_prompt(request.question, [m.model_dump() for m in request.history], packed),
            Answer,
            started + 45,
        )
        text, used = validate_answer(answer, packed)
        result.status = answer.status if answer.status != "answered" or used else "insufficient_evidence"
        result.text = text
        result.claims = answer.claims if used else []
        result.evidence = used
        return result
