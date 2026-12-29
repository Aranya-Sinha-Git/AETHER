import unittest
from fastapi.testclient import TestClient
from openai import OpenAI
from aether.gateway import create_app
from aether.providers.fixture import FixtureProvider


class GatewayTest(unittest.TestCase):
    def setUp(self):
        class RecordingFixture(FixtureProvider):
            async def complete_chat(self, request):
                self.last_request = request
                return await super().complete_chat(request)
        self.provider = RecordingFixture()
        self.client = TestClient(create_app(self.provider, api_key='test-key'))
        self.headers = {'Authorization': 'Bearer test-key'}
        self.body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}

    def test_client_and_disabled_cache(self):
        sdk = OpenAI(api_key='test-key', base_url='http://testserver/v1', http_client=self.client)
        for _ in range(2):
            result = sdk.chat.completions.create(**self.body)
            self.assertEqual(result.choices[0].message.content, '2 hours')
        self.assertEqual(self.provider.calls, 2)
        response = self.client.post('/v1/chat/completions', json={**self.body, 'stream': True}, headers=self.headers)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()['error']['category'], 'unsupported_feature')

    def test_generation_settings_and_usage(self):
        body = {**self.body, 'messages': [{'role': 'system', 'content': 'Use the handbook.'}, *self.body['messages']], 'temperature': 0.7, 'max_tokens': 1}
        response = self.client.post('/v1/chat/completions', json=body, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result['choices'][0]['message']['content'], '2')
        self.assertEqual(result['choices'][0]['finish_reason'], 'length')
        self.assertEqual(result['usage']['completion_tokens'], 1)
        self.assertEqual(result['usage']['total_tokens'], result['usage']['prompt_tokens'] + 1)
        self.assertEqual(self.provider.last_request.system, 'Use the handbook.')
        self.assertEqual(self.provider.last_request.temperature, 0.7)
        self.assertEqual(self.provider.last_request.max_tokens, 1)

    def test_errors_and_diagnostics(self):
        self.assertEqual(self.client.get('/health').status_code, 200)
        self.assertEqual(self.client.get('/ready').status_code, 200)
        for body, headers, status in [
            (self.body, {}, 401),
            ({**self.body, 'tools': []}, self.headers, 422),
            (self.body, {**self.headers, 'X-Aether-Corpus': 'missing'}, 404),
            ({**self.body, 'messages': []}, self.headers, 400),
        ]:
            response = self.client.post('/v1/chat/completions', json=body, headers=headers)
            self.assertEqual(response.status_code, status)
            self.assertIn('request_id', response.json()['error'])
        response = self.client.post('/v1/chat/completions', content=b'x' * 65537, headers=self.headers)
        self.assertEqual(response.status_code, 413)

    def test_timeout_and_readiness(self):
        client = TestClient(create_app(FixtureProvider(delay=.05), api_key='test-key', timeout=.001))
        self.assertEqual(client.post('/v1/chat/completions', json=self.body, headers=self.headers).status_code, 504)
        client = TestClient(create_app(None, api_key='test-key'))
        self.assertEqual(client.get('/health').status_code, 200)
        self.assertEqual(client.get('/ready').status_code, 503)
        self.assertEqual(client.post('/v1/chat/completions', json=self.body, headers=self.headers).status_code, 503)


if __name__ == '__main__':
    unittest.main()

class GatewayConcurrencyTest(unittest.IsolatedAsyncioTestCase):
    async def test_overload_and_release(self):
        import asyncio
        import httpx
        provider = FixtureProvider(delay=.05)
        app = create_app(provider, api_key='test-key', capacity=1)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            headers = {'Authorization': 'Bearer test-key'}
            body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
            first = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=headers))
            while provider.calls == 0:
                await asyncio.sleep(.001)
            second = await client.post('/v1/chat/completions', json=body, headers=headers)
            self.assertEqual(second.status_code, 429)
            self.assertEqual(second.json()['error']['category'], 'overloaded')
            self.assertEqual((await first).status_code, 200)
            self.assertEqual((await client.post('/v1/chat/completions', json=body, headers=headers)).status_code, 200)
