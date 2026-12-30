"""Optional FAISS HNSW snapshot with authoritative revision filtering."""

from collections.abc import Iterable, Mapping
import json
from pathlib import Path

import numpy as np

from aether.retrieval import EmbeddingRecord, SearchHit


def _faiss_module():
    try:
        import faiss
    except (ImportError, OSError) as exc:
        raise RuntimeError('Install the optional HNSW backend with pip install .[hnsw].') from exc
    return faiss


def _normalize(values, *, dimension: int | None = None) -> np.ndarray:
    try:
        raw = np.asarray(values)
    except (TypeError, ValueError) as exc:
        raise ValueError('HNSW vectors must be one-dimensional real numbers') from exc
    if raw.dtype.kind not in 'iuf':
        raise ValueError('HNSW vectors must be one-dimensional real numbers')
    vector = raw.astype(np.float64, copy=False)
    if vector.ndim != 1 or vector.size == 0 or not np.isfinite(vector).all():
        raise ValueError('HNSW vectors must be finite, nonempty one-dimensional arrays')
    norm = float(np.linalg.norm(vector))
    if not np.isfinite(norm) or norm == 0:
        raise ValueError('HNSW vectors must have a finite nonzero norm')
    if dimension is not None and vector.size != dimension:
        raise ValueError('HNSW vector dimension does not match the index')
    return np.asarray(vector / norm, dtype=np.float32)


def _normalize_rows(records: list[EmbeddingRecord], dimension: int) -> np.ndarray:
    try:
        raw = np.asarray([record.vector for record in records])
    except (TypeError, ValueError) as exc:
        raise ValueError('HNSW vectors must form a rectangular numeric matrix') from exc
    if raw.dtype.kind not in 'iuf' or raw.ndim != 2 or raw.shape != (len(records), dimension):
        raise ValueError('HNSW vectors must form a rectangular numeric matrix of the index dimension')
    matrix = raw.astype(np.float64, copy=False)
    if not np.isfinite(matrix).all():
        raise ValueError('HNSW vectors must contain only finite values')
    norms = np.linalg.norm(matrix, axis=1)
    if not np.isfinite(norms).all() or np.any(norms == 0):
        raise ValueError('HNSW vectors must have finite nonzero norms')
    return np.ascontiguousarray(matrix / norms[:, None], dtype=np.float32)


class FaissHnswSnapshot:
    """A rebuildable approximate index; callers still own source authority.

    Index rows are ordered by stable ID. Source and encoder revisions are kept
    in a sidecar manifest, checked on load, and rechecked after every query.
    Deletion rebuilds the graph from retained rows because HNSW deletion support
    is backend-dependent and a stale candidate must never escape the snapshot.
    """

    MANIFEST_VERSION = 1

    def __init__(
        self,
        records: Iterable[EmbeddingRecord],
        *,
        partition: str,
        model_revision: str,
        current_source_revisions: Mapping[str, str],
        dimension: int | None = None,
        m: int = 32,
        ef_construction: int = 200,
        ef_search: int = 64,
    ) -> None:
        if not isinstance(partition, str) or not partition.strip():
            raise ValueError('partition must be a nonempty string')
        if not isinstance(model_revision, str) or not model_revision.strip():
            raise ValueError('model_revision must be a nonempty string')
        if type(m) is not int or not 4 <= m <= 128:
            raise ValueError('m must be an integer from 4 through 128')
        if type(ef_construction) is not int or ef_construction < m:
            raise ValueError('ef_construction must be an integer at least m')
        if type(ef_search) is not int or ef_search < 1:
            raise ValueError('ef_search must be a positive integer')
        if not isinstance(current_source_revisions, Mapping):
            raise ValueError('current_source_revisions must be a mapping')
        if dimension is not None and (type(dimension) is not int or dimension < 1):
            raise ValueError('dimension must be a positive integer')

        self.partition = partition
        self.model_revision = model_revision
        self.m = m
        self.ef_construction = ef_construction
        self.ef_search = ef_search
        self._faiss = _faiss_module()
        self._records: dict[str, EmbeddingRecord] = {}
        self.filtered_stale_count = 0

        for record in records:
            if record.partition != partition or record.model_revision != model_revision:
                continue
            if current_source_revisions.get(record.stable_id) != record.source_revision:
                self.filtered_stale_count += 1
                continue
            if record.stable_id in self._records:
                raise ValueError(f'duplicate current stable ID: {record.stable_id}')
            try:
                raw_vector = np.asarray(record.vector)
            except (TypeError, ValueError) as exc:
                raise ValueError(f'invalid vector for {record.stable_id}') from exc
            if raw_vector.dtype.kind not in 'iuf' or raw_vector.ndim != 1 or raw_vector.size == 0:
                raise ValueError(f'invalid vector for {record.stable_id}')
            if dimension is None:
                dimension = int(raw_vector.size)
            elif raw_vector.size != dimension:
                raise ValueError(f'vector dimension mismatch for {record.stable_id}')
            self._records[record.stable_id] = record
        if dimension is None:
            raise ValueError('dimension is required when building an empty HNSW snapshot')
        self.dimension = dimension
        self._build()

    @property
    def count(self) -> int:
        return len(self._records)

    @property
    def stable_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._records))

    def _build(self) -> None:
        index = self._faiss.IndexHNSWFlat(
            self.dimension, self.m, self._faiss.METRIC_INNER_PRODUCT,
        )
        index.hnsw.efConstruction = self.ef_construction
        index.hnsw.efSearch = self.ef_search
        self._ids = sorted(self._records)
        if self._ids:
            ordered_records = [self._records[stable_id] for stable_id in self._ids]
            matrix = _normalize_rows(ordered_records, self.dimension)
            index.add(matrix)
        self._index = index

    def insert(self, record: EmbeddingRecord, *, current_source_revisions: Mapping[str, str]) -> None:
        if record.partition != self.partition or record.model_revision != self.model_revision:
            raise ValueError('record does not match the index partition or model revision')
        if current_source_revisions.get(record.stable_id) != record.source_revision:
            raise ValueError(f'source revision is not current for {record.stable_id}')
        if record.stable_id in self._records:
            raise ValueError(f'duplicate stable ID: {record.stable_id}')
        _normalize(record.vector, dimension=self.dimension)
        self._records[record.stable_id] = record
        self._build()

    def delete(self, stable_id: str) -> bool:
        """Remove an ID and rebuild the graph before any later query or save."""
        if stable_id not in self._records:
            return False
        del self._records[stable_id]
        self._build()
        return True

    def set_search_breadth(self, ef_search: int) -> None:
        if type(ef_search) is not int or ef_search < 1:
            raise ValueError('ef_search must be a positive integer')
        self.ef_search = ef_search
        self._index.hnsw.efSearch = ef_search

    def search(
        self,
        query_vector,
        *,
        current_source_revisions: Mapping[str, str],
        k: int = 10,
    ) -> list[SearchHit]:
        if type(k) is not int or not 1 <= k <= 100:
            raise ValueError('k must be an integer from 1 through 100')
        query = _normalize(query_vector, dimension=self.dimension)
        if self._index.ntotal == 0:
            return []

        count = min(self._index.ntotal, max(k, k * 2))
        while True:
            distances, labels = self._index.search(query.reshape(1, -1), count)
            hits = []
            for score, label in zip(distances[0], labels[0]):
                if label < 0:
                    continue
                stable_id = self._ids[int(label)]
                record = self._records[stable_id]
                if current_source_revisions.get(stable_id) != record.source_revision:
                    continue
                hits.append(SearchHit(stable_id=stable_id, score=float(score)))
            hits.sort(key=lambda hit: (-hit.score, hit.stable_id))
            if len(hits) >= k or count == self._index.ntotal:
                return hits[:k]
            count = min(self._index.ntotal, max(count + 1, count * 2))

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self._faiss.write_index(self._index, str(target))
        manifest = {
            'schema_version': self.MANIFEST_VERSION,
            'partition': self.partition,
            'model_revision': self.model_revision,
            'dimension': self.dimension,
            'm': self.m,
            'ef_construction': self.ef_construction,
            'ef_search': self.ef_search,
            'records': [
                {'stable_id': stable_id, 'source_revision': self._records[stable_id].source_revision}
                for stable_id in self._ids
            ],
        }
        target.with_suffix(target.suffix + '.json').write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + '\n', encoding='utf-8',
        )

    @classmethod
    def load(
        cls,
        path: str | Path,
        *,
        partition: str,
        model_revision: str,
        current_source_revisions: Mapping[str, str],
    ) -> 'FaissHnswSnapshot':
        target = Path(path)
        try:
            manifest = json.loads(target.with_suffix(target.suffix + '.json').read_text(encoding='utf-8'))
            faiss = _faiss_module()
            index = faiss.read_index(str(target))
        except (OSError, RuntimeError, ValueError, TypeError) as exc:
            raise ValueError('Could not read a compatible FAISS HNSW snapshot') from exc
        if (
            not isinstance(manifest, dict)
            or manifest.get('schema_version') != cls.MANIFEST_VERSION
            or manifest.get('partition') != partition
            or manifest.get('model_revision') != model_revision
        ):
            raise ValueError('FAISS HNSW snapshot identity or schema is incompatible')
        dimension = manifest.get('dimension')
        m = manifest.get('m')
        ef_construction = manifest.get('ef_construction')
        ef_search = manifest.get('ef_search')
        rows = manifest.get('records')
        if (
            type(dimension) is not int or dimension < 1
            or type(m) is not int or not 4 <= m <= 128
            or type(ef_construction) is not int or ef_construction < m
            or type(ef_search) is not int or ef_search < 1
            or not isinstance(rows, list)
            or not isinstance(index, faiss.IndexHNSWFlat)
            or index.d != dimension or index.ntotal != len(rows)
            or index.hnsw.nb_neighbors(1) != m
            or index.hnsw.efConstruction != ef_construction
            or index.hnsw.efSearch != ef_search
        ):
            raise ValueError('FAISS HNSW data and manifest do not match')
        records = []
        seen = set()
        stale_count = 0
        try:
            for row_number, row in enumerate(rows):
                if not isinstance(row, dict):
                    raise ValueError('record manifest row is invalid')
                stable_id = row.get('stable_id')
                source_revision = row.get('source_revision')
                if (
                    not isinstance(stable_id, str) or not stable_id
                    or not isinstance(source_revision, str) or not source_revision
                    or stable_id in seen
                ):
                    raise ValueError('record manifest identity is invalid or duplicated')
                if records and stable_id <= records[-1].stable_id:
                    raise ValueError('record manifest rows are not in stable-ID order')
                seen.add(stable_id)
                records.append(EmbeddingRecord(
                    stable_id=stable_id,
                    partition=partition,
                    source_revision=source_revision,
                    model_revision=model_revision,
                    vector=index.reconstruct(row_number),
                ))
        except (RuntimeError, TypeError, ValueError, IndexError) as exc:
            raise ValueError('Could not reconstruct the FAISS HNSW rows') from exc
        current_records = []
        for record in records:
            if current_source_revisions.get(record.stable_id) == record.source_revision:
                current_records.append(record)
            else:
                stale_count += 1

        if stale_count:
            try:
                snapshot = cls(
                    current_records,
                    partition=partition,
                    model_revision=model_revision,
                    current_source_revisions=current_source_revisions,
                    dimension=dimension,
                    m=m,
                    ef_construction=ef_construction,
                    ef_search=ef_search,
                )
                snapshot.filtered_stale_count = stale_count
                return snapshot
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError('FAISS HNSW snapshot parameters are invalid') from exc

        # Preserve the serialized graph when the source map is current. Rebuilding
        # here would make save/load a vector export rather than persistence and
        # could change approximate results at the same efSearch value.
        snapshot = cls.__new__(cls)
        snapshot.partition = partition
        snapshot.model_revision = model_revision
        snapshot.m = m
        snapshot.ef_construction = ef_construction
        snapshot.ef_search = ef_search
        snapshot._faiss = faiss
        snapshot._records = {record.stable_id: record for record in records}
        snapshot.filtered_stale_count = 0
        snapshot.dimension = dimension
        snapshot._ids = [record.stable_id for record in records]
        snapshot._index = index
        return snapshot
