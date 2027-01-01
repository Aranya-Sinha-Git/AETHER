import json
import tempfile
import unittest
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from aether.cache import ExactCache
from aether.gateway import create_app
from aether.providers.hosted import HostedProvider


class HostedGatewayTest(unittest.TestCase):
    def test_providers_send_requests_and_bypass_cache(self):
        responses = {
            'openai': {'choices': [{'message': {'content': 'answer'}, 'finish_reason': 'stop'}], 'usage': {'prompt_tokens': 8, 'completion_tokens': 3}},
            'anthropic': {'content': [{'type': 'text', 'text': 'answer'}], 'stop_reason': 'end_turn', 'usage': {'input_tokens': 8, 'output_tokens': 3}},
            'gemini': {'candidates': [{'content': {'parts': [{'text': 'answer'}]}, 'finishReason': 'STOP'}], 'usageMetadata': {'promptTokenCount': 8, 'totalTokenCount': 11}},
        }
        for name, payload in responses.items():
            with self.subTest(provider=name), tempfile.TemporaryDirectory() as directory:
                seen = []
                def handler(request):
                    seen.append(request)
                    return httpx.Response(200, json=payload)
                provider = HostedProvider(name, 'test-model', 'secret', transport=httpx.MockTransport(handler))
                app = create_app(provider, api_key='gateway-key', cache=ExactCache(Path(directory) / 'cache.db'))
                with TestClient(app) as client:
                    body = {'model': 'test-model', 'messages': [{'role': 'system', 'content': 'instructions'}, {'role': 'user', 'content': 'question'}]}
                    for _ in range(2):
                        result = client.post('/v1/chat/completions', json=body, headers={'Authorization': 'Bearer gateway-key'})
                        self.assertEqual(result.status_code, 200, result.text)
                        self.assertEqual(result.json()['choices'][0]['message']['content'], 'answer')
                        self.assertEqual(result.json()['usage']['total_tokens'], 11)
                        self.assertEqual(result.headers['x-aether-cache'], 'bypass')
                self.assertEqual(len(seen), 2)
                sent = json.loads(seen[0].content)
                self.assertIn('question', json.dumps(sent))
                self.assertIn('instructions', json.dumps(sent))
                self.assertNotIn('gateway-key', str(seen[0].headers))
                self.assertNotIn('secret', str(seen[0].url))

    def test_provider_errors_and_incomplete_responses_are_safe(self):
        for response in [httpx.Response(401, text='secret private prompt'), httpx.Response(200, json={'choices': []})]:
            provider = HostedProvider('openai', 'test-model', 'secret', transport=httpx.MockTransport(lambda request: response))
            with TestClient(create_app(provider, api_key='gateway-key')) as client:
                result = client.post('/v1/chat/completions', json={'model': 'test-model', 'messages': [{'role': 'user', 'content': 'private prompt'}]}, headers={'Authorization': 'Bearer gateway-key'})
                self.assertEqual(result.status_code, 503)
                self.assertNotIn('secret', result.text)
                self.assertNotIn('private prompt', result.text)

    def test_model_identifier_rejects_urls(self):
        with self.assertRaises(ValueError):
            HostedProvider('gemini', '../other', 'secret')

    def test_timeout_returns_gateway_timeout(self):
        def timeout(request):
            raise httpx.ReadTimeout('secret')
        provider = HostedProvider('openai', 'test-model', 'secret', transport=httpx.MockTransport(timeout))
        with TestClient(create_app(provider, api_key='gateway-key')) as client:
            result = client.post('/v1/chat/completions', json={'model': 'test-model', 'messages': [{'role': 'user', 'content': 'question'}]}, headers={'Authorization': 'Bearer gateway-key'})
            self.assertEqual(result.status_code, 504)
            self.assertNotIn('secret', result.text)
