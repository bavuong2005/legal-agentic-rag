"""Exact cosine backend. Artifact preparation is explicit and revision-pinned."""

import json
import os
from pathlib import Path
import numpy as np
from backend.corpus import digest
from backend.settings import ARTIFACTS, require_commit

MODEL = "Alibaba-NLP/gte-multilingual-base"


class ExactDense:
    def __init__(self, corpus, directory, device="cpu"):
        directory = Path(directory)
        self.manifest = json.loads((directory / "manifest.json").read_text("utf8"))
        if self.manifest["corpus_version"] != corpus.version:
            raise ValueError("Dense/corpus version mismatch")
        revision = require_commit(self.manifest["revision"])
        expected = digest({"corpus": corpus.version, "model": MODEL, "revision": revision})
        if (
            self.manifest["model"] != MODEL
            or expected != self.manifest["version"]
            or directory.name != expected
        ):
            raise ValueError("Unexpected encoder or dense artifact version")
        self.ids = json.loads((directory / "ids.json").read_text("utf8"))
        self.matrix = np.load(directory / "embeddings.npy", allow_pickle=False)
        if self.ids != [r["id"] for r in corpus.rows] or len(self.ids) != len(self.matrix):
            raise ValueError("Dense ID mapping mismatch")
        if digest(self.matrix.tolist()) != self.manifest["matrix_hash"]:
            raise ValueError("Dense matrix checksum mismatch")
        if (
            self.matrix.ndim != 2
            or self.matrix.dtype != np.float32
            or not np.isfinite(self.matrix).all()
            or not np.allclose(np.linalg.norm(self.matrix, axis=1), 1, atol=1e-4)
        ):
            raise ValueError("Invalid normalized vectors")
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(
            self.manifest["model"],
            revision=self.manifest["revision"],
            device=device,
            trust_remote_code=True,
            local_files_only=True,
        )

    def search(self, query, k):
        vec = self.model.encode(query, normalize_embeddings=True)
        scores = self.matrix @ vec
        indices = sorted(range(len(scores)), key=lambda i: (-float(scores[i]), self.ids[i]))[:k]
        return [(self.ids[i], float(scores[i])) for i in indices]


def build(corpus, model, revision, device="cpu"):
    require_commit(revision)
    if model != MODEL:
        raise ValueError("Unexpected encoder")
    from sentence_transformers import SentenceTransformer

    version = digest({"corpus": corpus.version, "model": model, "revision": revision})
    directory = ARTIFACTS / "indexes" / version
    if (directory / "manifest.json").exists():
        return directory
    directory.mkdir(parents=True, exist_ok=True)
    encoder = SentenceTransformer(model, revision=revision, device=device, trust_remote_code=True)
    matrix = encoder.encode(
        [r["enriched_text"] for r in corpus.rows], batch_size=16, normalize_embeddings=True
    ).astype("float32")
    if not np.isfinite(matrix).all():
        raise ValueError("Non-finite embeddings")
    np.save(directory / "embeddings.npy", matrix, allow_pickle=False)
    (directory / "ids.json").write_text(json.dumps([r["id"] for r in corpus.rows]), "utf8")
    manifest = {
        "corpus_version": corpus.version,
        "model": model,
        "revision": revision,
        "matrix_hash": digest(matrix.tolist()),
        "version": version,
    }
    temp = directory / "manifest.tmp"
    temp.write_text(json.dumps(manifest), "utf8")
    os.replace(temp, directory / "manifest.json")
    return directory
