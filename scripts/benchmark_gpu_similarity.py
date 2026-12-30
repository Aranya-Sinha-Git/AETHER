"""Compare NumPy and optional CUDA PyTorch FP32 cosine matrix multiplication."""

import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import time

import numpy as np
import torch

from aether.retrieval.gpu_similarity import cosine_similarity_matrix


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_PATH = ROOT / 'project' / 't13-gpu-evidence.json'
CHART_PATH = ROOT / 'project' / 't13-gpu-similarity.svg'
VECTOR_COUNTS = (1_000, 10_000)
DIMENSIONS = (127, 384, 385)
BATCH_SIZES = (1, 8, 32)
WARMUPS = 5
REPETITIONS = 30
SEED_BASE = 20261230
ABS_TOLERANCE = 1e-4
MAX_ESTIMATED_GPU_BYTES = 512 * 1024**2


def normalized_rows(seed: int, count: int, dimension: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    rows = rng.normal(size=(count, dimension)).astype(np.float32)
    norms = np.linalg.norm(rows.astype(np.float64), axis=1)
    return np.ascontiguousarray(rows / norms[:, None].astype(np.float32))


def float64_oracle(queries: np.ndarray, corpus: np.ndarray) -> np.ndarray:
    query64 = queries.astype(np.float64)
    corpus64 = corpus.astype(np.float64)
    query64 /= np.linalg.norm(query64, axis=1)[:, None]
    corpus64 /= np.linalg.norm(corpus64, axis=1)[:, None]
    return query64 @ corpus64.T


def latency_summary(samples_ms: list[float]) -> dict:
    return {
        'p50_ms': round(float(np.percentile(samples_ms, 50)), 6),
        'p95_ms': round(float(np.percentile(samples_ms, 95)), 6),
        'samples_ms': [round(float(value), 6) for value in samples_ms],
    }


def measure_numpy(queries: np.ndarray, corpus: np.ndarray) -> dict:
    for _ in range(WARMUPS):
        queries @ corpus.T
    samples_ms = []
    for _ in range(REPETITIONS):
        started = time.perf_counter()
        scores = queries @ corpus.T
        samples_ms.append((time.perf_counter() - started) * 1000)
        del scores
    return latency_summary(samples_ms)


def estimate_gpu_bytes(query_count: int, corpus_count: int, dimension: int) -> int:
    corpus_bytes = corpus_count * dimension * np.dtype(np.float32).itemsize
    query_bytes = query_count * dimension * np.dtype(np.float32).itemsize
    result_bytes = query_count * corpus_count * np.dtype(np.float32).itemsize
    # Account for resident inputs plus a second set of transfer-path inputs and
    # outputs at once, including allocator overlap while a copy is in flight.
    return 2 * (corpus_bytes + query_bytes + result_bytes)


def ensure_gpu_memory_bound(estimated_bytes: int) -> tuple[int, int, int]:
    free_bytes, total_bytes = torch.cuda.mem_get_info()
    allowed_bytes = min(MAX_ESTIMATED_GPU_BYTES, int(free_bytes * 0.5))
    if estimated_bytes > allowed_bytes:
        raise MemoryError(
            f'estimated GPU application allocations {estimated_bytes} bytes exceed '
            f'the safe limit {allowed_bytes} bytes'
        )
    return int(free_bytes), int(total_bytes), allowed_bytes


def measure_gpu_resident(queries: np.ndarray, corpus: np.ndarray) -> tuple[dict, int]:
    query_gpu = torch.as_tensor(queries, device='cuda')
    corpus_gpu = torch.as_tensor(corpus, device='cuda')
    for _ in range(WARMUPS):
        cosine_similarity_matrix(query_gpu, corpus_gpu)
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    samples_ms = []
    for _ in range(REPETITIONS):
        started = torch.cuda.Event(enable_timing=True)
        finished = torch.cuda.Event(enable_timing=True)
        started.record()
        scores = cosine_similarity_matrix(query_gpu, corpus_gpu)
        finished.record()
        finished.synchronize()
        samples_ms.append(float(started.elapsed_time(finished)))
        del scores
    peak_allocated_bytes = int(torch.cuda.max_memory_allocated())
    del query_gpu, corpus_gpu
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    return latency_summary(samples_ms), peak_allocated_bytes


def measure_gpu_query_transfer(queries: np.ndarray, corpus: np.ndarray) -> tuple[dict, int]:
    corpus_gpu = torch.as_tensor(corpus, device='cuda')

    def transfer_query_and_measure():
        query_gpu = torch.as_tensor(queries, device='cuda')
        scores_gpu = cosine_similarity_matrix(query_gpu, corpus_gpu)
        scores_cpu = scores_gpu.cpu()
        torch.cuda.synchronize()
        return scores_cpu

    for _ in range(WARMUPS):
        scores = transfer_query_and_measure()
        del scores
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    samples_ms = []
    for _ in range(REPETITIONS):
        started = time.perf_counter()
        scores = transfer_query_and_measure()
        samples_ms.append((time.perf_counter() - started) * 1000)
        del scores
    peak_allocated_bytes = int(torch.cuda.max_memory_allocated())
    del corpus_gpu
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    return latency_summary(samples_ms), peak_allocated_bytes


def measure_gpu_full_transfer(queries: np.ndarray, corpus: np.ndarray) -> tuple[dict, int]:
    def transfer_and_measure():
        query_gpu = torch.as_tensor(queries, device='cuda')
        corpus_gpu = torch.as_tensor(corpus, device='cuda')
        scores_gpu = cosine_similarity_matrix(query_gpu, corpus_gpu)
        scores_cpu = scores_gpu.cpu()
        torch.cuda.synchronize()
        return scores_cpu

    for _ in range(WARMUPS):
        scores = transfer_and_measure()
        del scores
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    samples_ms = []
    for _ in range(REPETITIONS):
        started = time.perf_counter()
        scores = transfer_and_measure()
        samples_ms.append((time.perf_counter() - started) * 1000)
        del scores
    peak_allocated_bytes = int(torch.cuda.max_memory_allocated())
    torch.cuda.empty_cache()
    return latency_summary(samples_ms), peak_allocated_bytes


def dataset_run(vector_count: int, dimension: int, batch_size: int) -> dict:
    seed = SEED_BASE + vector_count + 10 * dimension + batch_size
    corpus = normalized_rows(seed, vector_count, dimension)
    queries = normalized_rows(seed + 1, batch_size, dimension)
    estimated_bytes = estimate_gpu_bytes(batch_size, vector_count, dimension)
    free_before_bytes, total_bytes, allocation_limit_bytes = ensure_gpu_memory_bound(estimated_bytes)

    cpu32 = queries @ corpus.T
    oracle64 = float64_oracle(queries, corpus)
    cpu_max_abs_error = float(np.max(np.abs(cpu32.astype(np.float64) - oracle64)))

    query_gpu = torch.as_tensor(queries, device='cuda')
    corpus_gpu = torch.as_tensor(corpus, device='cuda')
    gpu32 = cosine_similarity_matrix(query_gpu, corpus_gpu).cpu().numpy()
    torch.cuda.synchronize()
    gpu_max_abs_error = float(np.max(np.abs(gpu32.astype(np.float64) - oracle64)))
    del query_gpu, corpus_gpu, gpu32
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    if cpu_max_abs_error > ABS_TOLERANCE or gpu_max_abs_error > ABS_TOLERANCE:
        raise AssertionError(
            f'FP32 parity failed: CPU max error {cpu_max_abs_error}, '
            f'CUDA max error {gpu_max_abs_error}, tolerance {ABS_TOLERANCE}'
        )

    numpy_timing = measure_numpy(queries, corpus)
    resident_timing, resident_peak = measure_gpu_resident(queries, corpus)
    query_transfer_timing, query_transfer_peak = measure_gpu_query_transfer(queries, corpus)
    transfer_timing, transfer_peak = measure_gpu_full_transfer(queries, corpus)
    return {
        'vector_count': vector_count,
        'dimension': dimension,
        'query_batch_size': batch_size,
        'seed': seed,
        'corpus_sha256': hashlib.sha256(corpus.tobytes(order='C')).hexdigest(),
        'queries_sha256': hashlib.sha256(queries.tobytes(order='C')).hexdigest(),
        'warmup_repetitions': WARMUPS,
        'measured_repetitions': REPETITIONS,
        'absolute_tolerance': ABS_TOLERANCE,
        'cpu_max_abs_error_vs_float64': round(cpu_max_abs_error, 10),
        'gpu_max_abs_error_vs_float64': round(gpu_max_abs_error, 10),
        'numpy_cpu': numpy_timing,
        'cuda_resident': resident_timing,
        'cuda_query_transfer': query_transfer_timing,
        'cuda_full_transfer': transfer_timing,
        'estimated_peak_device_bytes_before_allocation': estimated_bytes,
        'safe_device_allocation_limit_bytes': allocation_limit_bytes,
        'free_device_bytes_before_allocation': free_before_bytes,
        'total_device_bytes': total_bytes,
        'resident_peak_allocated_bytes': resident_peak,
        'query_transfer_peak_allocated_bytes': query_transfer_peak,
        'full_transfer_peak_allocated_bytes': transfer_peak,
    }


def nvidia_smi_inventory() -> str | None:
    try:
        completed = subprocess.run(
            [
                'nvidia-smi',
                '--query-gpu=name,memory.total,driver_version',
                '--format=csv,noheader',
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return completed.stdout.strip()
    except (FileNotFoundError, subprocess.SubprocessError):
        return None


def _svg_escape(value: str) -> str:
    return value.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def render_chart(results: list[dict]) -> None:
    width, height = 1_150, 650
    top, left, panel_w, panel_h, col_gap, row_gap = 78, 65, 345, 250, 26, 34
    minimum_ms, maximum_ms = 0.001, 100.0
    ticks_ms = (0.001, 0.01, 0.1, 1.0, 10.0, 100.0)
    colors = {
        'numpy_cpu': '#444444',
        'cuda_resident': '#1769aa',
        'cuda_query_transfer': '#24824a',
        'cuda_full_transfer': '#c45a11',
    }
    labels = {
        'numpy_cpu': 'NumPy CPU',
        'cuda_resident': 'CUDA resident',
        'cuda_query_transfer': 'CUDA query transfer',
        'cuda_full_transfer': 'CUDA full transfer',
    }
    by_cell = {
        (row['vector_count'], row['dimension']): [
            next(
                result for result in results
                if result['vector_count'] == row['vector_count']
                and result['dimension'] == row['dimension']
                and result['query_batch_size'] == batch
            )
            for batch in BATCH_SIZES
        ]
        for row in results
    }
    cell_keys = sorted(by_cell)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Segoe UI,Arial,sans-serif;fill:#222}.axis{stroke:#666;stroke-width:1}.grid{stroke:#ddd;stroke-width:1}.line{fill:none;stroke-width:2}.point{stroke:white;stroke-width:1}</style>',
        '<text x="575" y="28" text-anchor="middle" font-size="18" font-weight="600">FP32 cosine similarity P95 latency by workload</text>',
    ]
    legend_x = (width - 760) / 2
    for offset, key in enumerate(labels):
        x = legend_x + offset * 190
        parts.append(f'<line x1="{x}" y1="51" x2="{x + 22}" y2="51" stroke="{colors[key]}" stroke-width="3"/>')
        parts.append(f'<text x="{x + 29}" y="55" font-size="12">{labels[key]}</text>')

    x_positions = (0, 1, 2)
    for cell_index, (vector_count, dimension) in enumerate(cell_keys):
        row_index, col_index = divmod(cell_index, 3)
        x0 = left + col_index * (panel_w + col_gap)
        y0 = top + row_index * (panel_h + row_gap)
        plot_left, plot_top = x0 + 48, y0 + 27
        plot_w, plot_h = panel_w - 63, panel_h - 65
        parts.append(f'<text x="{x0 + panel_w / 2}" y="{y0 + 14}" text-anchor="middle" font-size="14" font-weight="600">{vector_count:,} vectors, dim {dimension}</text>')
        for tick in ticks_ms:
            log_fraction = (math.log10(tick) - math.log10(minimum_ms)) / (math.log10(maximum_ms) - math.log10(minimum_ms))
            y = plot_top + plot_h * (1 - log_fraction)
            parts.append(f'<line class="grid" x1="{plot_left}" y1="{y:.2f}" x2="{plot_left + plot_w}" y2="{y:.2f}"/>')
            parts.append(f'<text x="{plot_left - 7}" y="{y + 4:.2f}" text-anchor="end" font-size="10">{tick:g}</text>')
        parts.append(f'<line class="axis" x1="{plot_left}" y1="{plot_top}" x2="{plot_left}" y2="{plot_top + plot_h}"/>')
        parts.append(f'<line class="axis" x1="{plot_left}" y1="{plot_top + plot_h}" x2="{plot_left + plot_w}" y2="{plot_top + plot_h}"/>')
        for xi, batch in zip(x_positions, BATCH_SIZES):
            x = plot_left + plot_w * xi / 2
            parts.append(f'<text x="{x:.2f}" y="{plot_top + plot_h + 17}" text-anchor="middle" font-size="10">{batch}</text>')
        cell_results = by_cell[(vector_count, dimension)]
        for key in labels:
            points = []
            for xi, result in zip(x_positions, cell_results):
                latency = result[key]['p95_ms']
                log_fraction = (math.log10(max(minimum_ms, min(maximum_ms, latency))) - math.log10(minimum_ms)) / (math.log10(maximum_ms) - math.log10(minimum_ms))
                x = plot_left + plot_w * xi / 2
                y = plot_top + plot_h * (1 - log_fraction)
                points.append((x, y))
            point_string = ' '.join(f'{x:.2f},{y:.2f}' for x, y in points)
            parts.append(f'<polyline class="line" stroke="{colors[key]}" points="{point_string}"/>')
            for x, y in points:
                parts.append(f'<circle class="point" cx="{x:.2f}" cy="{y:.2f}" r="3.5" fill="{colors[key]}"/>')
    parts.append(f'<text x="575" y="{height - 14}" text-anchor="middle" font-size="12">Query batch size (log scale for latency, ms)</text>')
    parts.append('</svg>')
    CHART_PATH.write_text('\n'.join(parts) + '\n', encoding='utf-8')


def main() -> dict:
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA PyTorch is installed but no usable NVIDIA GPU is available.')
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.cuda.set_device(0)
    results = [
        dataset_run(vector_count, dimension, batch_size)
        for vector_count in VECTOR_COUNTS
        for dimension in DIMENSIONS
        for batch_size in BATCH_SIZES
    ]
    output = {
        'ticket': 'T13',
        'method': {
            'similarity': 'FP32 matrix multiplication over finite L2-normalized rows',
            'cpu_backend': 'NumPy matrix multiplication',
            'gpu_backend': 'Prebuilt PyTorch CUDA FP32 torch.mm; TF32 disabled',
            'gpu_resident_timing': 'CUDA events around matrix multiplication with query and corpus tensors already resident on device',
            'gpu_query_transfer_timing': 'host wall time for copying the query batch to CUDA, multiplying against a resident corpus, copying scores back to host and synchronizing',
            'gpu_full_transfer_timing': 'host wall time for copying corpus and query inputs to CUDA, matrix multiplication, copying scores back to host and synchronizing',
            'warmup_repetitions': WARMUPS,
            'measured_repetitions': REPETITIONS,
            'absolute_tolerance': ABS_TOLERANCE,
            'memory_bound': f'estimate at most {MAX_ESTIMATED_GPU_BYTES} bytes and at most half the currently free device memory before allocation',
            'timing_percentile': 'linear percentile over per-operation samples',
            'top_k': 'not measured; this ticket isolates cosine similarity, and no backend-specific top-k is used',
        },
        'environment': {
            'platform': platform.platform(),
            'python': sys.version,
            'numpy': np.__version__,
            'torch': torch.__version__,
            'cuda_runtime': torch.version.cuda,
            'gpu_name': torch.cuda.get_device_name(0),
            'gpu_capability': list(torch.cuda.get_device_capability(0)),
            'gpu_total_memory_bytes': int(torch.cuda.get_device_properties(0).total_memory),
            'nvidia_smi': nvidia_smi_inventory(),
            'torch_tf32_matmul_enabled': bool(torch.backends.cuda.matmul.allow_tf32),
        },
        'workloads': results,
    }
    EVIDENCE_PATH.write_text(json.dumps(output, indent=2) + '\n', encoding='utf-8')
    render_chart(results)
    print(f'Wrote {EVIDENCE_PATH.relative_to(ROOT)}')
    print(f'Wrote {CHART_PATH.relative_to(ROOT)}')
    print('vectors | dim | batch | CPU p95 ms | GPU resident p95 ms | GPU query-transfer p95 ms | GPU full-transfer p95 ms | max CUDA error')
    for row in results:
        print(
            f"{row['vector_count']:7d} | {row['dimension']:3d} | {row['query_batch_size']:5d} | "
            f"{row['numpy_cpu']['p95_ms']:10.4f} | {row['cuda_resident']['p95_ms']:20.4f} | "
            f"{row['cuda_query_transfer']['p95_ms']:25.4f} | "
            f"{row['cuda_full_transfer']['p95_ms']:25.4f} | {row['gpu_max_abs_error_vs_float64']:.2e}"
        )
    return output


if __name__ == '__main__':
    main()
