"""Replay one fixed synthetic request trace against four bounded cache policies."""

import hashlib
import json
import math
from pathlib import Path
import platform
import random
import sqlite3
import sys

from aether.cache import _encode_record
from aether.eviction import CacheItem, TraceRequest, replay_trace


ROOT = Path(__file__).resolve().parents[1]
GENERATION_COSTS = ROOT / 'project' / 't11-generation-costs.json'
OUTPUT = ROOT / 'project' / 't11-eviction-study.json'
CAPACITIES_BYTES = (12_000, 24_000, 48_000)
TTL_SECONDS = 400.0
UTILITY_HALF_LIFE_SECONDS = 180.0
FREQUENCY_WINDOW = 20

ITEMS = {
    'rare-expensive': {
        'question': 'Explain in several sentences why users should respect the interactive login idle limit.',
        'answer': 'The interactive login idle limit for users is 30 minutes. Exceeding it ends an unattended session and requires signing in again. Save work before leaving a session idle.',
        'seed': 1101,
    },
    'frequent-cheap': {
        'question': 'What is the staff GPU reservation? Answer with one short sentence.',
        'answer': 'The staff GPU reservation is 80 GB.',
        'seed': 1102,
    },
    'moderate': {
        'question': 'Summarize the maintenance window and give one practical reminder.',
        'answer': 'Scheduled maintenance runs from 01:00 to 03:00 UTC. Save active work before that window.',
        'seed': 1103,
    },
    'rare-cheap': {
        'question': 'How long are scratch files retained? Answer briefly.',
        'answer': 'Scratch files are retained for 14 days.',
        'seed': 1104,
    },
    'large': {
        'question': 'Write a public maintenance notice in two short paragraphs, about 90 words. End after the notice.',
        'answer': 'Public Cedar appendix detail. ' * 160,
        'seed': 1105,
    },
    'oversized': {
        'question': 'Write a thorough public handbook appendix in two paragraphs, about 180 words, with examples and reminders. End after the appendix.',
        'answer': 'Public Cedar appendix detail. ' * 900,
        'seed': 1106,
    },
}

TRACE_PATTERN = (
    'rare-expensive', 'frequent-cheap', 'moderate', 'frequent-cheap', 'frequent-cheap',
    'rare-cheap', 'frequent-cheap', 'moderate', 'rare-expensive', 'frequent-cheap',
    'large', 'frequent-cheap', 'oversized', 'frequent-cheap', 'frequent-cheap',
    'rare-cheap', 'moderate', 'frequent-cheap', 'rare-expensive', 'frequent-cheap',
)


def _embedding(seed: int) -> list[float]:
    rng = random.Random(seed)
    values = [rng.uniform(-1.0, 1.0) for _ in range(384)]
    norm = math.sqrt(sum(value * value for value in values))
    return [round(value / norm, 8) for value in values]


def _serialized_entry_bytes(item: dict, cold_ms: float, provider_identity: dict) -> int:
    """Measure payload bytes using the current cache record serializer."""
    record = {
        'id': f'{item["seed"]:032x}',
        'scope': 'cedar-public:eviction-study',
        'exact_fingerprint': f'{item["seed"]:064x}',
        'generation': 0,
        'created': 1000.0,
        'expires': 1400.0,
        'reuse_count': 0,
        'result': {
            'text': item['answer'],
            'finish_reason': 'stop',
            'prompt_tokens': 722,
            'completion_tokens': max(1, len(item['answer'].split())),
        },
        'partition_fingerprint': 'a' * 64,
        'question': item['question'],
        'corpus_digest': 'b' * 64,
        'server_document_digest': 'c' * 64,
        'corpus_version': 'v1',
        'model_revision': provider_identity['model_revision'],
        'tokenizer_identity': provider_identity['tokenizer_identity'],
        'provider_identity': provider_identity,
        'evidence_ids': ['v1.login_idle', 'v1.login_idle.exception'],
        'generation_seconds': cold_ms / 1000.0,
        'embedding': _embedding(item['seed']),
        'embedding_model_revision': 'sentence-transformers/all-MiniLM-L6-v2@d13954661f83248295ba75c1ed411eef3b7b936e',
    }
    encoded = _encode_record(record)
    return len(encoded.encode('utf-8'))


def main() -> dict:
    cost_bytes = GENERATION_COSTS.read_bytes()
    cost_evidence = json.loads(cost_bytes)
    cost_rows = {row['item_id']: row for row in cost_evidence['items']}
    catalog: dict[str, CacheItem] = {}
    input_catalog = []
    for item_id, item in ITEMS.items():
        measured = cost_rows[item_id]
        cold_ms = float(measured['mean_elapsed_ms'])
        entry_bytes = _serialized_entry_bytes(item, cold_ms, cost_evidence['model_identity'])
        catalog[item_id] = CacheItem(item_id, entry_bytes, cold_ms)
        input_catalog.append({
            'item_id': item_id,
            'question': item['question'],
            'answer_utf8_bytes': len(item['answer'].encode('utf-8')),
            'payload_source': 'synthetic public Cedar text; large/oversized responses are padded to exercise serialized-byte eviction',
            'embedding_dimensions': 384,
            'entry_payload_bytes': entry_bytes,
            'measured_cold_provider_ms_mean': cold_ms,
            'measurement_repeats': len(measured['samples']),
            'cost_evidence_item_id': item_id,
        })

    trace = tuple(
        TraceRequest(item_id, float(index * 10))
        for index, item_id in enumerate(TRACE_PATTERN * 3)
    )
    trace_json = [
        {'sequence': index, 'at_seconds': request.at_seconds, 'item_id': request.item_id}
        for index, request in enumerate(trace, start=1)
    ]
    trace_digest = hashlib.sha256(
        json.dumps(trace_json, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()

    results = []
    for capacity in CAPACITIES_BYTES:
        for policy in ('fifo', 'lru', 'lfu', 'utility_per_byte'):
            result = replay_trace(
                catalog,
                trace,
                policy=policy,
                capacity_bytes=capacity,
                ttl_seconds=TTL_SECONDS,
                utility_half_life_seconds=UTILITY_HALF_LIFE_SECONDS,
                frequency_window=FREQUENCY_WINDOW,
            )
            observations_out = [
                {
                    'sequence': event.sequence,
                    'item_id': event.item_id,
                    'outcome': event.outcome,
                    'evicted_item_ids': list(event.evicted_item_ids),
                    'eviction_scores_per_byte': list(event.eviction_scores_per_byte),
                    'bytes_after': event.bytes_after,
                    'cold_generation_ms': event.cold_generation_ms,
                }
                for event in result.observations
            ]
            results.append({
                'policy': result.policy,
                'capacity_bytes': result.capacity_bytes,
                'hits': result.hits,
                'misses': result.misses,
                'provider_calls': result.provider_calls,
                'provider_calls_avoided_vs_no_cache': len(trace) - result.provider_calls,
                'evictions': result.evictions,
                'evicted_bytes': result.evicted_bytes,
                'expired_entries': result.expired_entries,
                'oversized_misses': result.oversized_misses,
                'generation_time_avoided_ms': result.generation_time_avoided_ms,
                'cold_generation_time_ms': result.cold_generation_time_ms,
                'peak_payload_bytes': result.peak_bytes,
                'final_payload_bytes': result.final_bytes,
                'within_hard_cap': result.peak_bytes <= capacity,
                'request_observations': observations_out,
            })

    output = {
        'ticket': 'T11',
        'method': {
            'same_trace_for_every_policy_and_capacity': True,
            'trace_repeat_count': 1,
            'trace_event_count': len(trace),
            'trace_sha256': trace_digest,
            'capacity_bytes': list(CAPACITIES_BYTES),
            'ttl_seconds': TTL_SECONDS,
            'generation_cost_evidence_sha256': hashlib.sha256(cost_bytes).hexdigest(),
            'utility_policy': {
                'formula': 'smoothed prior-window request probability * measured cold-miss wall latency * exponential age freshness / serialized entry bytes',
                'frequency_window': FREQUENCY_WINDOW,
                'smoothing': 'Laplace alpha=1 over item IDs observed before the current request; counts use only the preceding request window',
                'freshness_half_life_seconds': UTILITY_HALF_LIFE_SECONDS,
                'evict_order': 'lowest utility first; item_id ascending breaks exact ties',
            },
            'tie_breaking': {
                'fifo': 'inserted sequence, then item_id',
                'lru': 'last access sequence, then item_id',
                'lfu': 'resident reference count, then item_id',
                'utility_per_byte': 'score ascending, then item_id',
            },
            'entry_accounting': 'UTF-8 byte length of the current AETHER serialized cache record, including result text, 384-value embedding, and metadata. SQLite indexes, page overhead, allocator overhead, and guard database are excluded.',
            'payload_text_source': 'Synthetic public Cedar response strings. The long appendix cases are padded stress records, not captured Qwen responses.',
            'cold_latency_source': 'Each per-item cost is the mean of three direct LocalLlamaProvider.complete_chat wall-time samples after one excluded warm-up, on the pinned CPU model; samples and model identity are in project/t11-generation-costs.json. This includes provider adapter overhead but excludes ASGI, retrieval, verification and cache lookup. Avoided time is modeled as the sum of that item cost for hits.',
            'oversized_item': 'The long public appendix record is admitted only when its complete serialized payload fits the selected capacity.',
        },
        'environment': {
            'platform': platform.platform(),
            'python': sys.version,
            'sqlite': sqlite3.sqlite_version,
        },
        'items': input_catalog,
        'trace': trace_json,
        'results': results,
    }
    OUTPUT.write_text(json.dumps(output, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Wrote {OUTPUT.relative_to(ROOT)}')
    print(f'Trace: {len(trace)} requests, sha256 {trace_digest}')
    print('capacity | policy          | hits | calls | evictions | expired | oversize | avoided-ms | peak-bytes')
    for row in results:
        print(
            f"{row['capacity_bytes']:8} | {row['policy']:15} | {row['hits']:4} | "
            f"{row['provider_calls']:5} | {row['evictions']:9} | {row['expired_entries']:7} | "
            f"{row['oversized_misses']:8} | {row['generation_time_avoided_ms']:10.1f} | "
            f"{row['peak_payload_bytes']:10}"
        )
    return output


if __name__ == '__main__':
    main()
