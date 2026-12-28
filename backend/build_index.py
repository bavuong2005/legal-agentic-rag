"""Build exact vectors, optionally stage and verify an isolated Weaviate collection."""

import argparse
import json
import os
import uuid
from backend.corpus import Corpus
from backend.settings import ARTIFACTS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--weaviate", action="store_true")
    parser.add_argument("--version")
    parser.add_argument("--revision")
    args = parser.parse_args()
    corpus = Corpus()
    if args.build:
        from backend.dense_local import MODEL, build

        directory = build(corpus, MODEL, args.revision)
    else:
        if not args.version or not args.version.isalnum():
            parser.error("--version is required for verify")
        directory = ARTIFACTS / "indexes" / args.version
    manifest = json.loads((directory / "manifest.json").read_text("utf8"))
    from backend.dense_local import ExactDense

    dense = ExactDense(corpus, directory)
    if args.weaviate:
        import weaviate
        from weaviate.classes.config import Configure, DataType, Property
        from weaviate.classes.data import DataObject
        from backend.weaviate_backend import verify_collection

        client = weaviate.connect_to_local(host=os.getenv("WEAVIATE_HOST", "localhost"))
        name = "LawChunksV" + manifest["version"][:16]
        try:
            if args.build and not client.collections.exists(name):
                client.collections.create(
                    name,
                    vectorizer_config=Configure.Vectorizer.none(),
                    properties=[
                        Property(name="chunk_id", data_type=DataType.TEXT),
                        Property(name="index_version", data_type=DataType.TEXT),
                    ],
                )
                collection = client.collections.get(name)
                objects = [
                    DataObject(
                        uuid=uuid.uuid5(uuid.NAMESPACE_URL, f"roadlawqa/{corpus.version}/{r['id']}"),
                        properties={"chunk_id": r["id"], "index_version": manifest["version"]},
                        vector=v.tolist(),
                    )
                    for r, v in zip(corpus.rows, dense.matrix)
                ]
                for start in range(0, len(objects), 64):
                    response = collection.data.insert_many(objects[start : start + 64])
                    if response.has_errors:
                        raise RuntimeError("Batch failed; candidate remains unverified")
            verify_collection(client.collections.get(name), dense)
            print("Weaviate verified", name)
        finally:
            client.close()
    print(directory)


if __name__ == "__main__":
    main()
