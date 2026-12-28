"""Read-only runtime against an explicitly verified candidate collection."""

import os


def verify_collection(collection, exact):
    seen = set()
    for obj in collection.iterator():
        item = obj.properties.get("chunk_id")
        if item in seen or obj.properties.get("index_version") != exact.manifest["version"]:
            raise ValueError("Duplicate ID or incorrect index version")
        seen.add(item)
    if seen != set(exact.ids):
        raise ValueError("Weaviate candidate ID set mismatch")


class WeaviateDense:
    def __init__(self, exact, corpus):
        import weaviate

        self.exact, self.corpus = exact, corpus
        self.client = weaviate.connect_to_local(host=os.getenv("WEAVIATE_HOST", "localhost"))
        try:
            self.collection = self.client.collections.get("LawChunksV" + exact.manifest["version"][:16])
            verify_collection(self.collection, exact)
        except Exception:
            self.client.close()
            raise

    def search(self, query, k):
        from weaviate.classes.query import MetadataQuery

        vector = self.exact.model.encode(query, normalize_embeddings=True)
        result = self.collection.query.near_vector(
            near_vector=vector.tolist(), limit=k, return_metadata=MetadataQuery(distance=True)
        )
        rows = []
        for obj in result.objects:
            distance = obj.metadata.distance
            if distance is None or obj.properties["chunk_id"] not in self.corpus.by_id:
                raise ValueError("Invalid dense result")
            rows.append((obj.properties["chunk_id"], 1.0 - distance))
        return sorted(rows, key=lambda pair: (-pair[1], pair[0]))

    def close(self):
        self.client.close()
