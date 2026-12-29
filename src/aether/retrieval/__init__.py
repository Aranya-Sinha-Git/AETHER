"""CPU exhaustive cosine retrieval over caller-validated partitions."""
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

import numpy as np


@dataclass(frozen=True)
class EmbeddingRecord:
    stable_id: str
    partition: str
    source_revision: str
    model_revision: str
    vector: Sequence[float] | np.ndarray

    def __post_init__(self):
        identity = (self.stable_id, self.partition, self.source_revision, self.model_revision)
        if any(not isinstance(value, str) or not value.strip() for value in identity):
            raise ValueError('embedding identity and revisions must be nonempty strings')


@dataclass(frozen=True)
class SearchHit:
    stable_id: str
    score: float


def _normalized_vector(values, *, label: str) -> np.ndarray:
    try:
        raw_vector = np.asarray(values)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label} must be a one-dimensional numeric vector') from exc
    if raw_vector.dtype.kind not in 'iuf':
        raise ValueError(f'{label} must be a one-dimensional real numeric vector')
    vector = raw_vector.astype(np.float64, copy=False)
    if vector.ndim != 1 or vector.size == 0:
        raise ValueError(f'{label} must be a nonempty one-dimensional vector')
    if not np.isfinite(vector).all():
        raise ValueError(f'{label} must contain only finite values')
    norm = float(np.linalg.norm(vector))
    if not np.isfinite(norm) or norm == 0:
        raise ValueError(f'{label} must have a finite nonzero norm')
    return vector / norm


def cosine_top_k(
    query_vector: Sequence[float] | np.ndarray,
    records: Iterable[EmbeddingRecord],
    *,
    partition: str,
    current_source_revisions: Mapping[str, str],
    model_revision: str,
    k: int = 5,
) -> list[SearchHit]:
    """Rank current rows in one trusted partition by cosine, then stable ID.

    Similarity only nominates candidates. This function does not authorize answer
    reuse; callers must verify authoritative source rows and answer equivalence.
    """
    if (
        not isinstance(partition, str)
        or not partition.strip()
        or not isinstance(model_revision, str)
        or not model_revision.strip()
    ):
        raise ValueError('partition and embedding model revision must be nonempty')
    if isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= 5:
        raise ValueError('k must be an integer from 1 through 5')
    query = _normalized_vector(query_vector, label='query vector')
    candidates = []
    seen_ids = set()
    for record in records:
        # Partition, current source and model revision are checked before a row's
        # vector is inspected, so stale or cross-scope data can never nominate.
        if record.partition != partition:
            continue
        if current_source_revisions.get(record.stable_id) != record.source_revision:
            continue
        if record.model_revision != model_revision:
            continue
        if record.stable_id in seen_ids:
            raise ValueError(f'duplicate current stable ID: {record.stable_id}')
        seen_ids.add(record.stable_id)
        vector = _normalized_vector(record.vector, label=f'vector for {record.stable_id}')
        if vector.shape != query.shape:
            raise ValueError(f'vector dimension mismatch for {record.stable_id}')
        candidates.append((record.stable_id, vector))
    if not candidates:
        return []
    matrix = np.stack([vector for _, vector in candidates], axis=0)
    scores = np.clip(matrix @ query, -1.0, 1.0)
    ranked = sorted(
        ((stable_id, float(score)) for (stable_id, _), score in zip(candidates, scores)),
        key=lambda hit: (-hit[1], hit[0]),
    )
    return [SearchHit(stable_id, score) for stable_id, score in ranked[:k]]


__all__ = ['EmbeddingRecord', 'SearchHit', 'cosine_top_k']
