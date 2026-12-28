"""Import only gold columns. Existing predictions and scores are never copied."""

import json
from backend.settings import DATA, ROOT


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    output = ROOT / "evaluation/data/qa_legacy.jsonl"
    if output.exists() and not args.force:
        parser.error("Dataset exists. Use --force only when intentionally replacing reviewed labels.")
    from openpyxl import load_workbook

    book = load_workbook(
        DATA / "benchmark/groundtruth-50questions-RoadLawQA.xlsx", read_only=True, data_only=True
    )
    rows = []
    for r in list(book.worksheets[0].values)[1:]:
        if isinstance(r[0], (int, float)) and r[2]:
            rows.append(
                {
                    "id": str(int(r[0])),
                    "category": r[1],
                    "question": r[2],
                    "gold_answer": r[3],
                    "gold_citations_raw": r[4],
                    "review_status": "needs_review",
                    "evidence_groups": [],
                }
            )
    book.close()
    output = ROOT / "evaluation/data/qa_legacy.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf8")
    print("Imported", len(rows), "gold-only cases")


if __name__ == "__main__":
    main()
