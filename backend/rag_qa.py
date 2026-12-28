"""CLI and backwards-compatible QA entry point."""

import argparse
from backend.contracts import QueryRequest
from backend.service import QAService


def ask_law(question, k=5):
    result = QAService().query(QueryRequest(question=question, k=k, mode="linear"))
    return result.text, [e.citation for e in result.evidence]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", required=True)
    parser.add_argument("--mode", choices=["search", "linear", "bounded"], default="search")
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    from pydantic import ValidationError

    try:
        request = QueryRequest(**vars(args))
    except ValidationError:
        parser.error("Question must contain 1..2000 characters and k must be 1..15")
    result = QAService().query(request)
    print(result.model_dump_json(indent=2))
    if result.status == "unavailable":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
