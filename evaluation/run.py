"""Resumable retrieval benchmark. QA scoring remains explicitly ungraded."""

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import time
from pathlib import Path
import numpy as np
from backend.contracts import QueryRequest
from backend.corpus import digest
from backend.retriever_custom import Retriever
from backend.service import QAService
from backend.settings import ROOT, ARTIFACTS, model_settings, require_commit
from evaluation.metrics import coverage, mrr


def atomic(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), "utf8")
    os.replace(temp, path)


class RunBudget:
    """One writer holds the run lock. Reserve before sending even if the process stops."""

    def __init__(self, directory, limit):
        self.path = directory / "generation_attempts.json"
        self.limit = limit
        self.spent = json.loads(self.path.read_text("utf8")) if self.path.exists() else 0

    def reserve(self):
        from backend.generator import ProviderError

        if self.spent >= self.limit:
            raise ProviderError("budget_exhausted")
        atomic(self.path, self.spent + 1)
        self.spent += 1


def stage_scores(groups, result):
    metrics = result.metrics
    passes = metrics.get("retrieval_passes", [])
    ranked = (metrics.get("before_packing") or (passes[0]["reranked"] if passes else []))[:5]
    return {
        "coverage5": coverage(groups, ranked),
        "mrr5": mrr(groups, ranked),
        "coverage20_by_pass": [coverage(groups, stage["candidates"][:20]) for stage in passes],
        "coverage_sent": coverage(groups, metrics["sent_ids"]) if "sent_ids" in metrics else None,
        "coverage_cited": coverage(groups, [e.chunk_id for e in result.evidence])
        if result.status == "answered"
        else None,
    }


def measure_warm(service, cases, directory, repeats):
    requests = [QueryRequest(question=c["question"], k=5) for c in cases]
    for request in requests[:3]:
        service.query(request)
    samples = []
    for _ in range(repeats):
        for case, request in zip(cases, requests):
            result = service.query(request)
            ids = [e.chunk_id for e in result.evidence]
            original = json.loads((directory / "cases" / (case["id"] + ".json")).read_text("utf8"))
            if result.status != "search_results" or ids != [
                e["chunk_id"] for e in original["result"]["evidence"]
            ]:
                raise ValueError("Non-reproducible search result on case " + case["id"])
            samples.append(result.metrics["total_ms"])
    atomic(directory / "warm_timings.json", samples)
    return {
        "requests": len(samples),
        "warmup": min(len(cases), 3),
        "passes": repeats,
        "p50_ms": float(np.percentile(samples, 50)),
        "p95_ms": float(np.percentile(samples, 95)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="legacy")
    parser.add_argument("--split", default="dev", choices=["dev"])
    parser.add_argument("--mode", default="search", choices=["search", "linear", "bounded"])
    parser.add_argument("--tokenizer", default="pyvi", choices=["pyvi", "whitespace"])
    parser.add_argument("--retriever", default="bm25", choices=["bm25", "dense", "rrf", "hybrid-alpha"])
    parser.add_argument("--dense-directory", type=Path)
    parser.add_argument("--rerank", choices=["on", "off"], default="off")
    parser.add_argument("--reranker-revision")
    parser.add_argument("--max-api-calls", type=int, default=0)
    parser.add_argument("--run-id")
    parser.add_argument("--timing-repeats", type=int, choices=range(0, 11), default=0)
    args = parser.parse_args()
    source = ROOT / "evaluation/data/qa_legacy.jsonl" if args.dataset == "legacy" else Path(args.dataset)
    cases = [json.loads(line) for line in source.read_text("utf8").splitlines() if line]
    ids = [case["id"] for case in cases]
    if (
        not ids
        or len(ids) != len(set(ids))
        or any(
            not isinstance(i, str) or not i.isascii() or not i.isalnum() or Path(i).is_reserved() for i in ids
        )
        or len(set(i.lower() for i in ids)) != len(ids)
    ):
        parser.error("Dataset requires nonempty unique alphanumeric case IDs")
    if args.timing_repeats and args.mode != "search":
        parser.error("Timing repeats require offline search")
    started = time.perf_counter()
    retriever = Retriever(tokenizer=args.tokenizer, method=args.retriever)
    for case in cases:
        if case.get("evidence_groups") and case.get("corpus_version") != retriever.corpus.version:
            parser.error("Reviewed qrels do not match corpus version")
        for group in case.get("evidence_groups", []):
            if not group or any(
                not isinstance(s, list) or not s or not set(s) <= retriever.corpus.by_id.keys() for s in group
            ):
                parser.error("Empty or unknown acceptable evidence set: " + case["id"])
    if args.retriever != "bm25":
        from backend.dense_local import ExactDense

        if not args.dense_directory:
            parser.error("--dense-directory required")
        retriever.dense = ExactDense(retriever.corpus, args.dense_directory)
    if args.rerank == "on":
        require_commit(args.reranker_revision)
        from sentence_transformers import CrossEncoder

        retriever.reranker = CrossEncoder(
            "BAAI/bge-reranker-v2-m3", revision=args.reranker_revision, device="cpu", local_files_only=True
        )
    startup = time.perf_counter() - started
    if args.mode != "search" and args.max_api_calls <= 0:
        parser.error("Live QA requires explicit --max-api-calls")
    manifest = {
        "requested_model": model_settings()["model"] if args.mode != "search" else None,
        "dataset_hash": hashlib.sha256(source.read_bytes()).hexdigest(),
        "corpus_version": retriever.corpus.version,
        "config": vars(args) | {"run_id": None, "dense_directory": str(args.dense_directory)},
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "index_version": retriever.dense.manifest["version"] if retriever.dense else None,
        "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        if (ROOT / ".git").exists()
        else None,
        "lock_hash": digest((ROOT / "uv.lock").read_text("utf8")),
        "source_hash": digest(
            {
                p.relative_to(ROOT).as_posix(): p.read_text("utf8")
                for folder in ("backend", "evaluation")
                for p in (ROOT / folder).glob("*.py")
            }
        ),
    }
    run_id = args.run_id or digest(manifest)[:16]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id) or Path(run_id).is_reserved():
        parser.error("Invalid run ID")
    directory = ARTIFACTS / "runs" / run_id
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / ".writer"
    with lock.open("x"):
        pass
    try:
        existing = directory / "manifest.json"
        if existing.exists() and json.loads(existing.read_text("utf8")) != manifest:
            raise ValueError("Resume manifest mismatch")
        atomic(existing, manifest)
        from backend.generator import GeminiProvider

        budget = RunBudget(directory, args.max_api_calls)
        service = QAService(retriever, lambda calls: GeminiProvider(calls, reserve_call=budget.reserve))
        case_dir = directory / "cases"
        case_dir.mkdir(exist_ok=True)
        latencies, scores, reciprocal_ranks = [], [], []
        statuses = {}
        for case in cases:
            target = case_dir / (case["id"] + ".json")
            if target.exists():
                record = json.loads(target.read_text("utf8"))
            else:
                if args.mode != "search" and budget.spent >= budget.limit:
                    continue
                result = service.query(QueryRequest(question=case["question"], k=5, mode=args.mode))
                groups = case.get("evidence_groups", [])
                record = {
                    "id": case["id"],
                    "result": result.model_dump(),
                    **stage_scores(groups, result),
                    "qa_grade": "ungraded",
                }
                atomic(target, record)
            latencies.append(record["result"]["metrics"]["total_ms"])
            status = record["result"]["status"]
            statuses[status] = statuses.get(status, 0) + 1
            if record["coverage5"] is not None:
                scores.append(record["coverage5"])
                reciprocal_ranks.append(record["mrr5"])
        summary = {
            "cases": len(cases),
            "completed": len(latencies),
            "pending": len(cases) - len(latencies),
            "labeled": len(scores),
            "startup_seconds": startup,
            "p50_ms": float(np.percentile(latencies, 50)) if latencies else None,
            "p95_ms": float(np.percentile(latencies, 95)) if latencies else None,
            "mrr5": float(np.mean(reciprocal_ranks)) if scores else None,
            "statuses": statuses,
            "generation_attempts_reserved": budget.spent,
            "coverage5": float(np.mean([s["coverage"] for s in scores])) if scores else None,
            "all_evidence5": float(np.mean([s["all_evidence"] for s in scores])) if scores else None,
            "qa_quality": "ungraded",
        }
        if args.timing_repeats:
            summary["warm_search"] = measure_warm(service, cases, directory, args.timing_repeats)
        atomic(directory / "metrics.json", summary)
        (directory / "report.md").write_text(
            "# Retrieval run "
            + run_id
            + "\n\n"
            + json.dumps(summary, indent=2)
            + "\n\nGold labels inherited from workbook require source review. QA has not been scored.\n",
            "utf8",
        )
        print(directory)
        print(json.dumps(summary, indent=2))
    finally:
        lock.unlink()


if __name__ == "__main__":
    main()
