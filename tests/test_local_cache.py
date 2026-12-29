import asyncio
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import numpy as np
from aether.cache import ExactCache
from aether.compression import Passage
from aether.gateway import create_app
from aether.providers import CompletionResult
from aether.providers.local import MODEL_ID


def identity(**overrides):
    values = {
        'provider': 'llama-cpp-python',
        'model_id': MODEL_ID,
        'model_revision': 'qwen-1.5b@pinned',
        'model_sha256': 'a' * 64,
        'runtime_version': '0.3.38',
        'tokenizer_identity': 'tokenizer-template-v1',
        'chat_template_sha256': 'b' * 64,
        'context_size': 2048,
        'threads': 4,
        'gpu_layers': 0,
        'generation_defaults': {'temperature': 0, 'top_p': 0.95, 'seed': 0},
    }
    values.update(overrides)
    return values


class FakeLocalProvider:
    model_name = MODEL_ID
    ready = True
    readiness_error = None

    def __init__(self, cache_identity, *, delay=0):
        self.cache_identity = cache_identity
        self.delay = delay
        self.calls = 0
        self.requests = []

    @property
    def context_size(self):
        return 2048

    def count_prompt_tokens(self, request):
        return 9 + len((request.system or '').split()) + len(request.question.split())

    async def complete_chat(self, request):
        self.calls += 1
        self.requests.append(request)
        if self.delay:
            await asyncio.sleep(self.delay)
        return CompletionResult('Students may reserve the GPU for 2 hours.', 'stop', 31, 9)


class _GpuEncoder:
    dimension = 2
    model_revision = 'test-gpu-encoder'

    def encode(self, texts):
        return np.asarray([
            [1, 0] if 'gpu' in text.casefold() else [0, 1]
            for text in texts
        ], dtype=np.float32)


class _BlockingGpuEncoder(_GpuEncoder):
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()

    def encode(self, texts):
        self.started.set()
        self.release.wait(2)
        return super().encode(texts)


class LocalCacheGatewayTest(unittest.TestCase):
    def test_local_exact_entry_expires_before_reuse(self):
        with tempfile.TemporaryDirectory() as directory:
            now = [100.0]
            cache = ExactCache(Path(directory) / 'cache.sqlite', clock=lambda: now[0], ttl=10)
            provider = FakeLocalProvider(identity())
            body = {
                'model': MODEL_ID,
                'messages': [{'role': 'user', 'content': 'How long can a student reserve a GPU?'}],
            }
            with patch('aether.gateway.LocalLlamaProvider', FakeLocalProvider):
                client = TestClient(create_app(provider, api_key='key', cache=cache))
                headers = {'Authorization': 'Bearer key'}
                self.assertEqual(client.post('/v1/chat/completions', json=body, headers=headers).headers['x-aether-cache'], 'miss')
                self.assertEqual(client.post('/v1/chat/completions', json=body, headers=headers).headers['x-aether-cache'], 'exact')
                now[0] += 10
                self.assertEqual(client.post('/v1/chat/completions', json=body, headers=headers).headers['x-aether-cache'], 'miss')
                self.assertEqual(provider.calls, 2)

    def test_local_identity_enables_exact_reuse_and_separates_model_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            base = FakeLocalProvider(identity())
            other = FakeLocalProvider(identity(threads=6))
            body = {
                'model': MODEL_ID,
                'messages': [
                    {'role': 'system', 'content': 'Use only Cedar v1.'},
                    {'role': 'user', 'content': 'How long can a student reserve a GPU?'},
                ],
                'temperature': 0,
                'max_tokens': 64,
            }
            with patch('aether.gateway.LocalLlamaProvider', FakeLocalProvider):
                credentials = {
                    'key': ('tenant', 'alice', True),
                    'other': ('tenant', 'bob', False),
                }
                first_client = TestClient(
                    create_app(base, credentials=credentials, cache=cache),
                    client=('127.0.0.1', 12345),
                )
                self.assertEqual(first_client.post(
                    '/v1/chat/completions', json=body,
                    headers={'Authorization': 'Bearer key'},
                ).headers['x-aether-cache'], 'miss')
                self.assertEqual(first_client.post(
                    '/v1/chat/completions', json=body,
                    headers={'Authorization': 'Bearer key'},
                ).headers['x-aether-cache'], 'exact')
                self.assertEqual(base.calls, 1)
                self.assertEqual(first_client.post(
                    '/v1/chat/completions', json=body,
                    headers={'Authorization': 'Bearer other'},
                ).headers['x-aether-cache'], 'miss')
                self.assertEqual(base.calls, 2)
                self.assertEqual(first_client.delete(
                    '/admin/cache', headers={'Authorization': 'Bearer key'},
                ).status_code, 200)
                self.assertEqual(first_client.post(
                    '/v1/chat/completions', json=body,
                    headers={'Authorization': 'Bearer key'},
                ).headers['x-aether-cache'], 'miss')
                self.assertEqual(base.calls, 3)

                other_client = TestClient(
                    create_app(other, credentials=credentials, cache=cache),
                    client=('127.0.0.1', 12345),
                )
                self.assertEqual(other_client.post(
                    '/v1/chat/completions', json=body,
                    headers={'Authorization': 'Bearer key'},
                ).headers['x-aether-cache'], 'miss')
                self.assertEqual(other.calls, 1)

    def test_unapproved_provider_bypasses_reuse(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            provider = FakeLocalProvider(identity())
            client = TestClient(create_app(provider, api_key='key', cache=cache))
            body = {
                'model': MODEL_ID,
                'messages': [{'role': 'user', 'content': 'How long can a student reserve a GPU?'}],
            }
            headers = {'Authorization': 'Bearer key'}
            self.assertEqual(client.post('/v1/chat/completions', json=body, headers=headers).headers['x-aether-cache'], 'bypass')
            self.assertEqual(client.post('/v1/chat/completions', json=body, headers=headers).headers['x-aether-cache'], 'bypass')
            self.assertEqual(provider.calls, 2)

    def test_compression_header_selects_linked_evidence_and_full_mode_preserves_all(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            provider = FakeLocalProvider(identity())
            documents = {
                'v1': (
                    Passage('gpu-student', 'Students may reserve the GPU for 2 hours.', 0, 'gpu'),
                    Passage('gpu-staff', 'Staff may reserve the GPU for 6 hours.', 1, 'gpu'),
                    Passage('storage', 'Student storage is 20 GB.', 2),
                    Passage('maintenance', 'Planned maintenance notice is 48 hours.', 3),
                ),
            }
            client = TestClient(create_app(
                provider,
                api_key='key',
                cache=cache,
                compression_documents=documents,
                compression_encoder=_GpuEncoder(),
                compression_prompt_budget_tokens=48,
            ))
            body = {
                'model': MODEL_ID,
                'messages': [
                    {'role': 'system', 'content': 'Use the supplied Cedar handbook only.'},
                    {'role': 'user', 'content': 'How long can students reserve a GPU?'},
                ],
            }
            headers = {'Authorization': 'Bearer key', 'X-Aether-Compression': 'off'}
            self.assertEqual(client.get('/ready').json()['compression'], 'ready')
            full = client.post('/v1/chat/completions', json=body, headers=headers)
            self.assertEqual(full.status_code, 200)
            self.assertEqual(full.json()['aether']['context']['strategy'], 'full')
            self.assertFalse(full.json()['aether']['context']['compression_requested'])
            self.assertIn('Planned maintenance notice', provider.requests[0].system)
            headers['X-Aether-Compression'] = 'on'
            compressed = client.post('/v1/chat/completions', json=body, headers=headers)
            self.assertEqual(compressed.status_code, 200)
            self.assertTrue(compressed.json()['aether']['context']['compression_requested'])
            compressed_system = provider.requests[1].system
            self.assertIn('[gpu-student]', compressed_system)
            self.assertIn('[gpu-staff]', compressed_system)
            self.assertNotIn('Planned maintenance notice', compressed_system)
            self.assertTrue(compressed_system.startswith('Use the supplied Cedar handbook only.'))
            too_large = client.post(
                '/v1/chat/completions',
                json={**body, 'max_tokens': 2048},
                headers=headers,
            )
            self.assertEqual(too_large.status_code, 422)
            self.assertEqual(too_large.json()['error']['category'], 'context_limit')
            headers['X-Aether-Mode'] = 'off'
            disabled = client.post('/v1/chat/completions', json=body, headers=headers)
            self.assertEqual(disabled.status_code, 200)
            self.assertFalse(disabled.json()['aether']['context']['compression_requested'])
            self.assertIn('Planned maintenance notice', provider.requests[2].system)
            self.assertEqual(provider.calls, 3)

    def test_changed_unselected_document_passage_does_not_reuse_compressed_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            provider = FakeLocalProvider(identity())
            documents = {
                'v1': (
                    Passage('gpu-student', 'Students may reserve the GPU for 2 hours.', 0, 'gpu'),
                    Passage('gpu-staff', 'Staff may reserve the GPU for 6 hours.', 1, 'gpu'),
                    Passage('maintenance', 'Planned maintenance notice is 48 hours.', 2),
                ),
            }
            with patch('aether.gateway.LocalLlamaProvider', FakeLocalProvider):
                client = TestClient(create_app(
                    provider,
                    api_key='key',
                    cache=cache,
                    compression_documents=documents,
                    compression_encoder=_GpuEncoder(),
                    compression_prompt_budget_tokens=48,
                ))
                body = {
                    'model': MODEL_ID,
                    'messages': [
                        {'role': 'system', 'content': 'Use the supplied Cedar handbook only.'},
                        {'role': 'user', 'content': 'How long can students reserve a GPU?'},
                    ],
                }
                headers = {'Authorization': 'Bearer key', 'X-Aether-Compression': 'on'}
                first = client.post('/v1/chat/completions', json=body, headers=headers)
                self.assertEqual(first.headers['x-aether-cache'], 'miss')
                selected_before = first.json()['aether']['context']['selected_passage_ids']
                documents['v1'] = (
                    documents['v1'][0],
                    documents['v1'][1],
                    Passage('maintenance', 'Planned maintenance notice is 72 hours.', 2),
                )
                changed = client.post('/v1/chat/completions', json=body, headers=headers)
                self.assertEqual(changed.headers['x-aether-cache'], 'miss')
                self.assertEqual(changed.json()['aether']['context']['selected_passage_ids'], selected_before)
                self.assertEqual(provider.calls, 2)


class LocalCacheCoalescingTest(unittest.IsolatedAsyncioTestCase):
    async def test_compression_selection_runs_off_the_event_loop(self):
        import httpx

        with tempfile.TemporaryDirectory() as directory:
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            provider = FakeLocalProvider(identity())
            encoder = _BlockingGpuEncoder()
            app = create_app(
                provider,
                api_key='key',
                cache=cache,
                compression_documents={
                    'v1': (
                        Passage('gpu-student', 'Students may reserve the GPU for 2 hours.', 0, 'gpu'),
                        Passage('gpu-staff', 'Staff may reserve the GPU for 6 hours.', 1, 'gpu'),
                        Passage('maintenance', 'Planned maintenance notice is 48 hours.', 2),
                    ),
                },
                compression_encoder=encoder,
                compression_prompt_budget_tokens=48,
            )
            body = {
                'model': MODEL_ID,
                'messages': [
                    {'role': 'system', 'content': 'Use the supplied Cedar handbook only.'},
                    {'role': 'user', 'content': 'How long can students reserve a GPU?'},
                ],
            }
            with patch('aether.gateway.LocalLlamaProvider', FakeLocalProvider):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url='http://test', timeout=3,
                ) as client:
                    pending = asyncio.create_task(client.post(
                        '/v1/chat/completions',
                        json=body,
                        headers={'Authorization': 'Bearer key', 'X-Aether-Compression': 'on'},
                    ))
                    try:
                        started = await asyncio.to_thread(encoder.started.wait, 1)
                        remains_pending = not pending.done()
                        await asyncio.sleep(.01)
                    finally:
                        encoder.release.set()
                    response = await pending
            self.assertTrue(started)
            self.assertTrue(remains_pending)
            self.assertEqual(response.status_code, 200)

    async def test_matching_local_requests_coalesce_on_verified_identity(self):
        import httpx

        with tempfile.TemporaryDirectory() as directory:
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            provider = FakeLocalProvider(identity(), delay=0.03)
            body = {
                'model': MODEL_ID,
                'messages': [{'role': 'user', 'content': 'How long can a student reserve a GPU?'}],
            }
            app = create_app(provider, api_key='key', cache=cache, capacity=16)
            with patch('aether.gateway.LocalLlamaProvider', FakeLocalProvider):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url='http://test',
                ) as client:
                    headers = {'Authorization': 'Bearer key'}
                    responses = await asyncio.gather(*(
                        client.post('/v1/chat/completions', json=body, headers=headers)
                        for _ in range(12)
                    ))
            self.assertTrue(all(response.status_code == 200 for response in responses))
            self.assertEqual(provider.calls, 1)

    async def test_document_change_during_local_inference_rejects_and_does_not_cache(self):
        import httpx

        with tempfile.TemporaryDirectory() as directory:
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            provider = FakeLocalProvider(identity(), delay=0.04)
            documents = {
                'v1': (Passage('gpu-student', 'Students may reserve the GPU for 2 hours.', 0),),
            }
            app = create_app(
                provider,
                api_key='key',
                cache=cache,
                compression_documents=documents,
                compression_encoder=_GpuEncoder(),
            )
            body = {
                'model': MODEL_ID,
                'messages': [
                    {'role': 'system', 'content': 'Use only Cedar evidence.'},
                    {'role': 'user', 'content': 'How long can a student reserve a GPU?'},
                ],
            }
            with patch('aether.gateway.LocalLlamaProvider', FakeLocalProvider):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url='http://test',
                ) as client:
                    headers = {'Authorization': 'Bearer key'}
                    pending = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=headers))
                    while provider.calls == 0:
                        await asyncio.sleep(.001)
                    documents['v1'] = (Passage('gpu-student', 'Students may reserve the GPU for 3 hours.', 0),)
                    stale = await pending
                    self.assertEqual(stale.status_code, 503)
                    self.assertEqual(stale.json()['error']['category'], 'source_changed')
                    fresh = await client.post('/v1/chat/completions', json=body, headers=headers)
                    self.assertEqual(fresh.headers['x-aether-cache'], 'miss')
                    self.assertEqual(provider.calls, 2)


if __name__ == '__main__':
    unittest.main()
