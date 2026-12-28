"""Small opt-in live canary with a shared generation-call budget and sanitized artifacts."""

import argparse
import json
import time
from datetime import datetime, timezone

from backend.contracts import Message, QueryRequest
from backend.corpus import digest
from backend.generator import GeminiProvider, ProviderError
from backend.quiz import make_quiz
from backend.service import QAService
from backend.settings import ROOT


CASES = [
    (
        "explicit_definition",
        "Khoản 4 Điều 2 Luật số 35/2024/QH15 quy định kết cấu hạ tầng gồm những gì?",
        "linear",
        [],
        "answered",
    ),
    ("natural_definition", "Kết cấu hạ tầng đường bộ bao gồm những gì?", "linear", [], "answered"),
    ("natural_definition_bounded", "Kết cấu hạ tầng đường bộ bao gồm những gì?", "bounded", [], "answered"),
    (
        "explicit_penalty",
        "Điểm c khoản 7 Điều 7 Nghị định 168/2024/NĐ-CP phạt tiền xe máy thế nào?",
        "linear",
        [],
        "answered",
    ),
    ("clarification", "Vượt đèn đỏ phạt bao nhiêu?", "bounded", [], "clarify"),
    (
        "memory",
        "Nếu vượt đèn đỏ thì bị phạt thế nào?",
        "bounded",
        [
            Message(role="user", content="Tôi đi xe máy."),
            Message(role="assistant", content="Bạn muốn tra cứu hành vi nào?"),
        ],
        "answered",
    ),
    ("out_of_scope", "Hãy cho tôi công thức nấu phở.", "bounded", [], "out_of_scope"),
    ("temporal_scope", "Xe máy vượt đèn đỏ hiện nay phạt bao nhiêu?", "linear", [], "insufficient_evidence"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-api-calls", type=int, required=True)
    parser.add_argument("--case", action="append", choices=[c[0] for c in CASES])
    parser.add_argument("--skip-quiz", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.max_api_calls <= 12:
        parser.error("Canary supports a budget of 1..12 generation calls")
    provider = GeminiProvider(args.max_api_calls)

    class Borrowed:
        def __getattr__(self, name):
            return getattr(provider, name)

        def close(self):
            pass

    service = QAService(provider_factory=lambda calls: Borrowed())
    report = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "requested_model": provider.model,
        "corpus_version": service.retriever.corpus.version,
        "source_hash": digest(
            {
                p.relative_to(ROOT).as_posix(): p.read_text("utf8")
                for folder in ("backend", "evaluation")
                for p in (ROOT / folder).glob("*.py")
            }
        ),
        "generation_budget": args.max_api_calls,
        "cases": [],
        "quiz": {"status": "pending"},
        "quality_review": "ungraded; status matching is a behavioral check only",
    }
    try:
        for name, question, mode, history, expected in CASES:
            if args.case and name not in args.case:
                continue
            if provider.remaining <= 0:
                break
            call_start = len(provider.calls)
            result = service.query(QueryRequest(question=question, mode=mode, history=history))
            report["cases"].append(
                {
                    "id": name,
                    "question": question,
                    "expected_status": expected,
                    "status_matches": result.status == expected,
                    "result": result.model_dump(),
                    "calls": provider.calls[call_start:],
                }
            )
            print(name, result.status, result.error_code or "", flush=True)
            # Authentication, unavailable model and exhausted quota require an external fix.
            codes = {c.get("error_code") for c in provider.calls[call_start:]}
            if codes & {
                "provider_http_400",
                "provider_http_401",
                "provider_http_403",
                "provider_http_404",
                "provider_http_429",
            }:
                break
        if (
            not args.skip_quiz
            and provider.remaining > 0
            and not any(c.get("error_code", "").startswith("provider_http_") for c in provider.calls)
        ):
            try:
                questions = make_quiz("đèn tín hiệu giao thông", 2, provider=provider)
                report["quiz"] = {
                    "status": "generated" if questions else "no_evidence",
                    "questions": questions,
                }
            except ProviderError as exc:
                report["quiz"] = {"status": "failed", "error_code": str(exc)}
    finally:
        attempted = {c["id"] for c in report["cases"]}
        report["pending_cases"] = [
            c[0] for c in CASES if (not args.case or c[0] in args.case) and c[0] not in attempted
        ]
        report["calls"] = provider.calls
        report["generation_calls"] = args.max_api_calls - provider.remaining
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        report["elapsed_seconds_note"] = "Per-call elapsed_ms and per-case total_ms are measured."
        output = ROOT / "evaluation/reports" / ("canary-" + time.strftime("%Y%m%d-%H%M%S"))
        output.mkdir(parents=True, exist_ok=False)
        (output / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
        provider.close()
        print(output)


if __name__ == "__main__":
    main()
