"""Measure direct cold provider latency for the T11 synthetic item classes."""

import asyncio
import json
import os
from pathlib import Path
import platform
import statistics
import sys
import time

from aether.providers import CompletionRequest
from aether.providers.local import LocalLlamaProvider, MODEL_ID


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'project' / 't11-generation-costs.json'
REPEATS = 3
ITEM_REQUESTS = {
    'rare-expensive': {
        'question': 'Explain in several sentences why users should respect the interactive login idle limit.',
        'max_tokens': 160,
    },
    'frequent-cheap': {
        'question': 'What is the staff GPU reservation? Answer with one short sentence.',
        'max_tokens': 48,
    },
    'moderate': {
        'question': 'Summarize the maintenance window and give one practical reminder.',
        'max_tokens': 96,
    },
    'rare-cheap': {
        'question': 'How long are scratch files retained? Answer briefly.',
        'max_tokens': 48,
    },
    'large': {
        'question': 'Write a public maintenance notice in two short paragraphs, about 90 words. End after the notice.',
        'max_tokens': 256,
    },
    'oversized': {
        'question': 'Write a thorough public handbook appendix in two paragraphs, about 180 words, with examples and reminders. End after the appendix.',
        'max_tokens': 512,
    },
}
SYSTEM = (
    'Use only this public Cedar note: users have a 30 minute interactive login idle limit; '
    'staff GPU reservation is 80 GB; scheduled maintenance is 01:00 to 03:00 UTC; '
    'scratch files expire after 14 days. Keep facts unchanged.'
)


def model_path() -> Path:
    configured = os.environ.get('AETHER_MODEL_PATH')
    if configured:
        return Path(configured).expanduser()
    root = Path(os.environ.get('AETHER_MODEL_ROOT', Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models'))
    return root / 'qwen2.5-1.5b-instruct-q4_k_m.gguf'


async def measure() -> dict:
    provider = LocalLlamaProvider(model_path(), n_ctx=2048, n_threads=4, n_gpu_layers=0)
    if not provider.ready:
        raise RuntimeError(provider.readiness_error or 'Pinned local model is unavailable.')
    identity = provider.cache_identity
    if identity is None or identity.get('model_id') != MODEL_ID:
        raise RuntimeError('Loaded model does not expose the pinned cache-approved identity.')

    warmup = CompletionRequest(
        version='v1', system=SYSTEM,
        question='Answer briefly: what time does scheduled maintenance begin?',
        temperature=0.0, max_tokens=48,
    )
    await provider.complete_chat(warmup)

    items = []
    for item_id, spec in ITEM_REQUESTS.items():
        request = CompletionRequest(
            version='v1', system=SYSTEM, question=spec['question'],
            temperature=0.0, max_tokens=spec['max_tokens'],
        )
        samples = []
        for repeat in range(1, REPEATS + 1):
            started = time.perf_counter()
            result = await provider.complete_chat(request)
            elapsed_ms = (time.perf_counter() - started) * 1000
            if result.finish_reason != 'stop':
                raise RuntimeError(
                    f'{item_id} repeat {repeat} did not finish completely: {result.finish_reason}'
                )
            samples.append({
                'repeat': repeat,
                'elapsed_ms': round(elapsed_ms, 3),
                'prompt_tokens': result.prompt_tokens,
                'completion_tokens': result.completion_tokens,
                'finish_reason': result.finish_reason,
            })
        items.append({
            'item_id': item_id,
            'question': spec['question'],
            'max_tokens': spec['max_tokens'],
            'samples': samples,
            'mean_elapsed_ms': round(statistics.fmean(row['elapsed_ms'] for row in samples), 3),
            'median_elapsed_ms': round(statistics.median(row['elapsed_ms'] for row in samples), 3),
        })
    if provider.calls != 1 + len(ITEM_REQUESTS) * REPEATS:
        raise RuntimeError(f'Unexpected provider call count: {provider.calls}')
    return {
        'ticket': 'T11 cold provider costs',
        'environment': {
            'platform': platform.platform(),
            'python': sys.version,
            'warmup_calls': 1,
            'measured_repeats_per_item': REPEATS,
            'provider_calls': provider.calls,
        },
        'model_identity': identity,
        'timing_definition': 'time.perf_counter around direct LocalLlamaProvider.complete_chat; excludes ASGI, retrieval, verification and cache lookup. One warm-up call is not included in item costs.',
        'items': items,
    }


def main() -> None:
    result = asyncio.run(measure())
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Wrote {OUTPUT.relative_to(ROOT)}')
    print('item_id | samples_ms | mean_ms | median_ms')
    for row in result['items']:
        values = ','.join(f"{sample['elapsed_ms']:.3f}" for sample in row['samples'])
        print(f"{row['item_id']} | {values} | {row['mean_elapsed_ms']:.3f} | {row['median_elapsed_ms']:.3f}")


if __name__ == '__main__':
    main()
