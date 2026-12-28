"""Metrics expose missing labels instead of converting them into perfect scores."""


def coverage(groups, ids):
    if not groups:
        return None
    present = set(ids)
    hits = [any(set(required) <= present for required in group) for group in groups]
    return {"coverage": sum(hits) / len(hits), "all_evidence": int(all(hits))}


def mrr(groups, ids):
    positives = {item for group in groups for required in group for item in required}
    if not positives:
        return None
    return next((1 / rank for rank, item in enumerate(ids, 1) if item in positives), 0)
