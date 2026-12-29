"""Run the pinned local model, cache, verifier and compressor end to end."""
import asyncio
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time
from importlib.metadata import version

import httpx

from aether.cache import ExactCache
from aether.gateway import create_app
from aether.providers.local import LocalLlamaProvider, MODEL_ID
from aether.retrieval.encoder import (
    FastEmbedSentenceEncoder,
    MODEL_LICENSE as ENCODER_LICENSE,
    MODEL_NAME as ENCODER_NAME,
    MODEL_REVISION as ENCODER_REVISION,
)
from aether.verification import PairVerifier
from aether.verification_model import (
    MODEL_LICENSE as VERIFIER_LICENSE,
    MODEL_REVISION as VERIFIER_REVISION,
    ONNX_REPOSITORY,
    ONNX_REVISION,
    OnnxNliPredictor,
)
from download_local_model import MODELS
from demo_compression import cedar_passages, model_root


MODEL = MODELS['1.5b']
PROMPT_BUDGET_TOKENS = 320
OUTPUT_RESERVE_TOKENS = 64
REQUEST_TIMEOUT_SECONDS = 90


async def run() -> dict:
    root = model_root()
    provider = LocalLlamaProvider(
        root / MODEL['filename'], n_ctx=2048, n_threads=4, n_gpu_layers=0,
    )
    if not provider.ready:
        raise RuntimeError(provider.readiness_error or 'Local model is unavailable.')
    if provider.cache_identity is None:
        raise RuntimeError('The loaded local model does not match the cache-approved identity.')
    encoder = FastEmbedSentenceEncoder(root / 'all-MiniLM-L6-v2')
    verifier = PairVerifier(
        OnnxNliPredictor(root / 'nli-deberta-v3-xsmall'),
        cosine_threshold=0.85,
        entailment_threshold=0.90,
        contradiction_ceiling=0.05,
    )
    documents = {version: cedar_passages(version) for version in ('v1', 'v2')}
    instructions = 'Answer only from the supplied versioned Cedar handbook evidence. Preserve exceptions.'

    with tempfile.TemporaryDirectory(prefix='aether-t10-demo-') as temporary:
        cache = ExactCache(Path(temporary) / 'cache.sqlite')
        app = create_app(
            provider,
            credentials={
                'demo': ('cedar-public', 'demo', True),
                'other': ('cedar-public', 'other', False),
            },
            cache=cache,
            capacity=32,
            timeout=REQUEST_TIMEOUT_SECONDS,
            semantic_encoder=encoder,
            semantic_verifier=verifier,
            compression_documents=documents,
            compression_encoder=encoder,
            compression_prompt_budget_tokens=PROMPT_BUDGET_TOKENS,
        )

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=('127.0.0.1', 12345)),
            base_url='http://aether.local',
            timeout=REQUEST_TIMEOUT_SECONDS,
        ) as client:
            ready = (await client.get('/ready')).json()
            if ready.get('provider') != 'ready' or ready.get('compression') != 'ready':
                raise RuntimeError(f'Configured T10 features are not ready: {ready}')

            async def post(
                label: str,
                question: str,
                *,
                expected: str,
                user: str = 'demo',
                corpus: str = 'v1',
                mode: str = 'verified',
                compression: str = 'off',
            ) -> dict:
                body = {
                    'model': MODEL_ID,
                    'messages': [
                        {'role': 'system', 'content': instructions},
                        {'role': 'user', 'content': question},
                    ],
                    'temperature': 0,
                    'max_tokens': OUTPUT_RESERVE_TOKENS,
                }
                headers = {
                    'Authorization': f'Bearer {user}',
                    'X-Aether-Corpus': corpus,
                    'X-Aether-Mode': mode,
                    'X-Aether-Compression': compression,
                }
                before_calls = provider.calls
                started = time.perf_counter()
                response = await client.post('/v1/chat/completions', json=body, headers=headers)
                elapsed_ms = (time.perf_counter() - started) * 1000
                payload = response.json()
                choice = payload.get('choices', [{}])[0]
                answer = choice.get('message', {}).get('content')
                return {
                    'scenario': label,
                    'http_status': response.status_code,
                    'cache': response.headers.get('x-aether-cache'),
                    'reason': response.headers.get('x-aether-reason'),
                    'corpus_version': corpus,
                    'cache_mode': mode,
                    'compression': compression,
                    'question': question,
                    'expected': expected,
                    'answer': answer,
                    'expected_answer_observed': expected.casefold() in (answer or '').casefold(),
                    'prompt_tokens': payload.get('usage', {}).get('prompt_tokens'),
                    'upstream_prompt_tokens': payload.get('aether', {}).get('upstream_usage', {}).get('prompt_tokens'),
                    'context': payload.get('aether', {}).get('context'),
                    'provider_calls': provider.calls - before_calls,
                    'elapsed_ms': round(elapsed_ms, 1),
                }

            first = await post(
                'first question',
                'What is the interactive login idle limit for users?',
                expected='30 minutes',
            )
            exact = await post(
                'identical question',
                'What is the interactive login idle limit for users?',
                expected='30 minutes',
            )
            paraphrase = await post(
                'equivalent paraphrase',
                'For users, what limit applies to interactive login idle limit?',
                expected='30 minutes',
            )
            protected_fact = await post(
                'protected role change',
                'What is the interactive login idle limit for accessible sessions?',
                expected='60 minutes',
            )
            other_user = await post(
                'different user scope',
                'What is the interactive login idle limit for users?',
                expected='30 minutes',
                user='other',
                mode='exact',
            )
            changed_version = await post(
                'changed corpus version',
                'What is the GPU reservation for students?',
                expected='3 hours',
                corpus='v2',
                mode='exact',
            )
            full = await post(
                'long documentation without compression',
                'What is the maintenance notice for planned maintenance?',
                expected='48 hours',
                mode='exact',
                compression='off',
            )
            compressed = await post(
                'same question with evidence compression',
                'What is the maintenance notice for planned maintenance?',
                expected='48 hours',
                mode='exact',
                compression='on',
            )

            concurrent_question = 'What is the home storage quota for students?'
            before_concurrent = provider.calls
            concurrent_body = {
                'model': MODEL_ID,
                'messages': [
                    {'role': 'system', 'content': instructions},
                    {'role': 'user', 'content': concurrent_question},
                ],
                'temperature': 0,
                'max_tokens': OUTPUT_RESERVE_TOKENS,
            }
            concurrent_headers = {
                'Authorization': 'Bearer demo',
                'X-Aether-Corpus': 'v1',
                'X-Aether-Mode': 'exact',
                'X-Aether-Compression': 'on',
            }
            started = time.perf_counter()
            concurrent_responses = await asyncio.gather(*(
                client.post(
                    '/v1/chat/completions',
                    json=concurrent_body,
                    headers=concurrent_headers,
                )
                for _ in range(20)
            ))
            concurrent_calls = provider.calls - before_concurrent
            concurrent_answers = [
                response.json().get('choices', [{}])[0].get('message', {}).get('content')
                for response in concurrent_responses
            ]
            concurrent = {
                'scenario': '20 concurrent identical requests',
                'request_count': len(concurrent_responses),
                'http_statuses': [response.status_code for response in concurrent_responses],
                'cache_reasons': [response.headers.get('x-aether-reason') for response in concurrent_responses],
                'expected': '20 GB',
                'answers_observed': sum('20 GB' in (answer or '') for answer in concurrent_answers),
                'provider_calls': concurrent_calls,
                'elapsed_ms': round((time.perf_counter() - started) * 1000, 1),
            }

    observations = [
        first, exact, paraphrase, protected_fact, other_user, changed_version, full, compressed,
    ]
    checks = {
        'first_is_fresh': first['http_status'] == 200 and first['cache'] == 'miss' and first['provider_calls'] == 1,
        'identical_is_exact_hit': exact['cache'] == 'exact' and exact['provider_calls'] == 0,
        'paraphrase_is_verified_hit': paraphrase['cache'] == 'verified' and paraphrase['reason'] == 'verified_hit' and paraphrase['provider_calls'] == 0,
        'protected_fact_uses_fresh_inference': protected_fact['cache'] == 'miss' and protected_fact['reason'] == 'protected_fact_mismatch' and protected_fact['provider_calls'] == 1,
        'user_scope_isolated': other_user['cache'] == 'miss' and other_user['provider_calls'] == 1,
        'version_isolated': changed_version['cache'] == 'miss' and changed_version['provider_calls'] == 1,
        'compression_preserves_answer': full['answer'] == compressed['answer'] and compressed['expected_answer_observed'],
        'generation_token_counts_match_usage': (
            full.get('context') is not None
            and compressed.get('context') is not None
            and full['prompt_tokens'] == full['context']['prompt_tokens']
            and compressed['prompt_tokens'] == compressed['context']['prompt_tokens']
        ),
        'compression_saves_at_least_40_percent': (
            isinstance(full['prompt_tokens'], int)
            and isinstance(compressed['prompt_tokens'], int)
            and compressed['prompt_tokens'] <= PROMPT_BUDGET_TOKENS
            and 1 - compressed['prompt_tokens'] / full['prompt_tokens'] >= 0.40
        ),
        'concurrent_requests_coalesce': (
            all(status == 200 for status in concurrent['http_statuses'])
            and concurrent['provider_calls'] == 1
            and concurrent['answers_observed'] == concurrent['request_count']
        ),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise RuntimeError(f'T10 acceptance checks failed: {failed}')
    return {
        'ticket': 'T10',
        'environment': {
            'platform': platform.platform(),
            'python': sys.version.split()[0],
            'llama_cpp_python': version('llama-cpp-python'),
            'bm25s': version('bm25s'),
        },
        'generation_model': provider.cache_identity,
        'embedding_model': {
            'name': ENCODER_NAME,
            'revision': ENCODER_REVISION,
            'license': ENCODER_LICENSE,
        },
        'verifier_model': {
            'revision': VERIFIER_REVISION,
            'onnx_repository': ONNX_REPOSITORY,
            'onnx_revision': ONNX_REVISION,
            'license': VERIFIER_LICENSE,
            'cosine_threshold': 0.85,
            'bidirectional_entailment_threshold': 0.90,
            'contradiction_ceiling': 0.05,
        },
        'compression': {
            'prompt_budget_tokens': PROMPT_BUDGET_TOKENS,
            'output_reserve_tokens': OUTPUT_RESERVE_TOKENS,
            'bm25_weight': 0.5,
            'embedding_weight': 0.5,
            'diversity_penalty': 0.2,
        },
        'observations': observations,
        'concurrency': concurrent,
        'checks': checks,
        'total_provider_calls': provider.calls,
        'limitations': [
            'The live local-model walkthrough uses curated public Cedar evidence and one model/runtime configuration.',
            'This is an integration demonstration, not a held-out quality benchmark or production performance claim.',
            'The SQLite cache is temporary and local; model weights remain outside the repository.',
        ],
    }


def main() -> None:
    print(json.dumps(asyncio.run(run()), indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
