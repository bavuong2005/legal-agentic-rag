"""Load one immutable, content-addressed corpus snapshot."""

import hashlib
import json
import re
from pathlib import Path
from backend.settings import DATA


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


class Corpus:
    def __init__(self, directory: Path = DATA):
        manifest = json.loads((directory / "corpus_manifest.json").read_text("utf-8"))
        self.documents = {d["source_file"]: d for d in manifest["documents"]}
        if len(self.documents) != len(manifest["documents"]):
            raise ValueError("Duplicate document in manifest")
        self.rows = sorted(
            [
                r
                for p in sorted((directory / "processed").glob("*.json"))
                for r in json.loads(p.read_text("utf-8"))
            ],
            key=lambda r: r["id"],
        )
        if not self.rows or len({r["id"] for r in self.rows}) != len(self.rows):
            raise ValueError("Empty corpus or duplicate chunk IDs")
        if {r["source_file"] for r in self.rows} != set(self.documents):
            raise ValueError("Processed snapshot does not cover the declared documents")
        for doc in self.documents.values():
            if (
                hashlib.sha256((directory / "raw" / doc["source_file"]).read_bytes()).hexdigest()
                != doc["sha256"]
            ):
                raise ValueError("Raw source checksum mismatch")
        for row in self.rows:
            if not row["text"].strip() or row["source_file"] not in self.documents:
                raise ValueError("Invalid chunk")
        self.version = digest(
            {
                "parser": manifest["parser_version"],
                "rows": self.rows,
                "raw_sha256": {name: doc["sha256"] for name, doc in self.documents.items()},
            }
        )
        self.by_id = {r["id"]: r for r in self.rows}

    def evidence(self, row, score, ranks=None):
        from backend.contracts import Evidence

        return Evidence(
            chunk_id=row["id"],
            provision_id=re.sub(r"_w\d+$", "", row["id"]),
            corpus_version=self.version,
            citation=row["display_citation"],
            official_url=self.documents[row["source_file"]]["official_url"],
            quote=row["enriched_text"],
            score=float(score),
            stage_ranks=ranks or {},
        )
