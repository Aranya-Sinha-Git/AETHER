"""Compare optional FAISS HNSW against AETHER's exact CPU cosine oracle."""

import ctypes
import gc
import hashlib
import json
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import time

import faiss
import numpy as np

from aether.retrieval import EmbeddingRecord, cosine_top_k
from aether.retrieval.faiss_hnsw import FaissHnswSnapshot


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'project' / 't12-hnsw-evidence.json'
SIZES = (1_000, 10_000)
SEEDS = (17, 29, 41)
DIMENSION = 384
QUERY_COUNT = 100
WARMUP_QUERIES = 10
SEARCH_BREADTHS = (16, 32, 64, 128, 256)
THREADS = 1
M = 32
EF_CONSTRUCTION = 200
PARTITION = 'cedar-public:synthetic-v1'
MODEL_REVISION = 'synthetic-minilm-l6-v1'


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ('cb', ctypes.c_ulong),
        ('PageFaultCount', ctypes.c_ulong),
        ('PeakWorkingSetSize', ctypes.c_size_t),
        ('WorkingSetSize', ctypes.c_size_t),
        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
        ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
        ('PagefileUsage', ctypes.c_size_t),
        ('PeakPagefileUsage', ctypes.c_size_t),
    ]


def working_set_bytes() -> int | None:
    if sys.platform != 'win32':
        return None
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = (
        wintypes.HANDLE, ctypes.POINTER(_ProcessMemoryCounters), wintypes.DWORD,
    )
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if not psapi.GetProcessMemoryInfo(
        kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb,
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return int(counters.WorkingSetSize)


def normalized_random(seed: int, count: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    vectors = rng.normal(size=(count, DIMENSION)).astype(np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors /= norms
    return np.ascontiguousarray(vectors)


def exact_top10(vectors: np.ndarray, queries: np.ndarray) -> np.ndarray:
    """Vectorized exhaustive cosine oracle with stable-ID tie ordering."""
    # Corpus rows are ordered by stable ID. Stable argsort preserves that order
    # when float scores tie, matching cosine_top_k's score/ID convention.
    scores = queries @ vectors.T
    return np.argsort(-scores, axis=1, kind='stable')[:, :10]


def build_records(vectors: np.ndarray) -> list[EmbeddingRecord]:
    return [
        EmbeddingRecord(
            stable_id=f'cedar-{row:05d}',
            partition=PARTITION,
            source_revision='source-v1',
            model_revision=MODEL_REVISION,
            vector=vectors[row],
        )
        for row in range(vectors.shape[0])
    ]


def source_map(records: list[EmbeddingRecord]) -> dict[str, str]:
    return {record.stable_id: record.source_revision for record in records}


def build_index(records: list[EmbeddingRecord], *, ef_search: int) -> FaissHnswSnapshot:
    return FaissHnswSnapshot(
        records,
        partition=PARTITION,
        model_revision=MODEL_REVISION,
        current_source_revisions=source_map(records),
        dimension=DIMENSION,
        m=M,
        ef_construction=EF_CONSTRUCTION,
        ef_search=ef_search,
    )


def dataset_run(size: int, seed: int) -> dict:
    vectors = normalized_random(seed, size)
    queries = normalized_random(seed + 100_000, QUERY_COUNT)
    records = build_records(vectors)
    current = source_map(records)
    exact_rows = exact_top10(vectors, queries)

    # Cross-check the experiment's vectorized top-10 oracle against the existing
    # public CPU oracle for one query; that API intentionally caps k at five.
    exact_five = cosine_top_k(
        queries[0], records,
        partition=PARTITION,
        current_source_revisions=current,
        model_revision=MODEL_REVISION,
        k=5,
    )
    exact_five_ids = [records[int(row)].stable_id for row in exact_rows[0, :5]]
    if [hit.stable_id for hit in exact_five] != exact_five_ids:
        raise RuntimeError('Vectorized top-10 oracle disagrees with cosine_top_k top-5.')
    exact_latency_samples_ms = []
    for query_number, query in enumerate(queries):
        started = time.perf_counter()
        normalized_query = query / np.linalg.norm(query)
        scores = vectors @ normalized_query
        exact_order = np.argsort(-scores, kind='stable')[:10]
        exact_latency_samples_ms.append((time.perf_counter() - started) * 1000)
        if not np.array_equal(exact_order, exact_rows[query_number]):
            raise RuntimeError('Measured exact query disagrees with the stored CPU oracle result.')
    exact_p95_latency_ms = round(float(np.percentile(exact_latency_samples_ms, 95)), 6)

    dataset_digest = hashlib.sha256(vectors.tobytes(order='C')).hexdigest()
    memory_before = working_set_bytes()
    build_started = time.perf_counter()
    index = build_index(records, ef_search=SEARCH_BREADTHS[0])
    build_ms = (time.perf_counter() - build_started) * 1000
    memory_after = working_set_bytes()

    reproducibility_queries = queries[:20]
    first_repro = [
        [hit.stable_id for hit in index.search(q, current_source_revisions=current, k=10)]
        for q in reproducibility_queries
    ]
    repeat_started = time.perf_counter()
    repeated = build_index(records, ef_search=SEARCH_BREADTHS[0])
    repeated_build_ms = (time.perf_counter() - repeat_started) * 1000
    second_repro = [
        [hit.stable_id for hit in repeated.search(q, current_source_revisions=current, k=10)]
        for q in reproducibility_queries
    ]
    repeated_seed_results_match = first_repro == second_repro
    del repeated
    gc.collect()

    breadth_results = []
    for breadth in SEARCH_BREADTHS:
        index.set_search_breadth(breadth)
        for query in queries[:WARMUP_QUERIES]:
            index.search(query, current_source_revisions=current, k=10)
        latency_samples_ms = []
        recall_samples = []
        for query_number, query in enumerate(queries):
            started = time.perf_counter()
            hits = index.search(query, current_source_revisions=current, k=10)
            latency_samples_ms.append((time.perf_counter() - started) * 1000)
            exact_ids = {
                records[int(row)].stable_id for row in exact_rows[query_number]
            }
            recall_samples.append(len(exact_ids.intersection(hit.stable_id for hit in hits)) / 10)
        breadth_results.append({
            'ef_search': breadth,
            'query_count': QUERY_COUNT,
            'warmup_queries': WARMUP_QUERIES,
            'mean_recall_at_10': round(statistics.fmean(recall_samples), 6),
            'recall_at_10_samples': [round(value, 6) for value in recall_samples],
            'p50_latency_ms': round(float(np.percentile(latency_samples_ms, 50)), 6),
            'p95_latency_ms': round(float(np.percentile(latency_samples_ms, 95)), 6),
            'exact_oracle_p95_latency_ms': exact_p95_latency_ms,
            'exact_oracle_latency_samples_ms': [round(value, 6) for value in exact_latency_samples_ms],
            'latency_samples_ms': [round(value, 6) for value in latency_samples_ms],
        })

    with tempfile.TemporaryDirectory(prefix='aether-t12-faiss-') as temporary:
        path = Path(temporary) / f'index-{size}-{seed}.faiss'
        index.set_search_breadth(SEARCH_BREADTHS[-1])
        before_save_ids = [
            hit.stable_id
            for hit in index.search(queries[0], current_source_revisions=current, k=10)
        ]
        index.save(path)
        serialized_index_bytes = path.stat().st_size
        loaded = FaissHnswSnapshot.load(
            path,
            partition=PARTITION,
            model_revision=MODEL_REVISION,
            current_source_revisions=current,
        )
        loaded_results_match = [
            hit.stable_id for hit in loaded.search(queries[0], current_source_revisions=current, k=10)
        ] == before_save_ids

        deleted_id = records[0].stable_id
        delete_started = time.perf_counter()
        deleted = loaded.delete(deleted_id)
        delete_rebuild_ms = (time.perf_counter() - delete_started) * 1000
        deleted_path = Path(temporary) / f'index-{size}-{seed}-deleted.faiss'
        loaded.save(deleted_path)
        restored = FaissHnswSnapshot.load(
            deleted_path,
            partition=PARTITION,
            model_revision=MODEL_REVISION,
            current_source_revisions=current,
        )
        deleted_id_absent_after_reload = deleted and deleted_id not in restored.stable_ids
        deleted_id_absent_after_reload = deleted_id_absent_after_reload and all(
            hit.stable_id != deleted_id
            for hit in restored.search(vectors[0], current_source_revisions=current, k=10)
        )

    return {
        'vector_count': size,
        'dimension': DIMENSION,
        'seed': seed,
        'dataset_sha256': dataset_digest,
        'model_revision': MODEL_REVISION,
        'partition': PARTITION,
        'm': M,
        'ef_construction': EF_CONSTRUCTION,
        'thread_count': THREADS,
        'build_ms': round(build_ms, 6),
        'repeat_build_ms': round(repeated_build_ms, 6),
        'repeated_seed_results_match': repeated_seed_results_match,
        'process_working_set_before_bytes': memory_before,
        'process_working_set_after_bytes': memory_after,
        'process_working_set_delta_bytes': (
            memory_after - memory_before
            if memory_before is not None and memory_after is not None else None
        ),
        'serialized_index_bytes': serialized_index_bytes,
        'oracle_top5_crosscheck_passed': True,
        'save_reload_top10_match': loaded_results_match,
        'delete_rebuild_ms': round(delete_rebuild_ms, 6),
        'deleted_id_absent_after_reload': deleted_id_absent_after_reload,
        'breadth_results': breadth_results,
    }


def main() -> dict:
    faiss.omp_set_num_threads(THREADS)
    results = [dataset_run(size, seed) for size in SIZES for seed in SEEDS]
    output = {
        'ticket': 'T12',
        'backend': {
            'name': 'FAISS IndexHNSWFlat with inner product over normalized float32 vectors',
            'package': 'faiss-cpu==1.16.1',
            'license': 'MIT',
            'index_type': 'IndexHNSWFlat',
            'thread_count': THREADS,
            'm': M,
            'ef_construction': EF_CONSTRUCTION,
            'search_breadths': list(SEARCH_BREADTHS),
        },
        'method': {
            'sizes': list(SIZES),
            'seeds': list(SEEDS),
            'dimension': DIMENSION,
            'queries_per_seed': QUERY_COUNT,
            'warmup_queries_per_breadth': WARMUP_QUERIES,
            'recall_definition': 'per query |approximate top-10 intersect exhaustive NumPy cosine top-10| / 10; exact scores are float32 dot products over normalized vectors sorted by stable ID on ties',
            'p95_definition': 'linear 95th percentile of 100 timed wrapper search calls after 10 warm-ups',
            'build_definition': 'time to validate/filter current records, normalize vectors and construct the FAISS graph',
            'memory_definition': 'serialized FAISS index bytes plus process working-set before/after delta on Windows; working-set delta includes allocator/runtime effects and is noisy',
            'deletion_definition': 'remove one stable ID by filtered graph rebuild; save and reload, then verify the ID is absent from the manifest and search results',
            'external_ids': 'stable IDs are sidecar metadata mapped to deterministic sorted FAISS row positions; revisions are rechecked on load and query',
        },
        'environment': {
            'platform': platform.platform(),
            'python': sys.version,
            'numpy': np.__version__,
            'faiss': faiss.__version__,
        },
        'runs': results,
    }
    OUTPUT.write_text(json.dumps(output, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Wrote {OUTPUT.relative_to(ROOT)}')
    print('size | seed | build_ms | file_bytes | efSearch | recall@10 | hnsw_p95 | exact_p95 | repeat')
    for run in results:
        for row in run['breadth_results']:
            print(
                f"{run['vector_count']:5} | {run['seed']:4} | {run['build_ms']:8.2f} | "
                f"{run['serialized_index_bytes']:10} | {row['ef_search']:8} | "
                f"{row['mean_recall_at_10']:9.4f} | {row['p95_latency_ms']:9.3f} | "
                f"{row['exact_oracle_p95_latency_ms']:9.3f} | "
                f"{run['repeated_seed_results_match']}"
            )
    return output


if __name__ == '__main__':
    main()
