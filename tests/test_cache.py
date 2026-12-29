import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from aether.gateway import create_app
from aether.providers.fixture import FixtureProvider
from aether.cache import ExactCache


class CacheGatewayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 1000.0
        self.store = ExactCache(Path(self.tmp.name) / 'cache.sqlite', clock=lambda: self.now, ttl=10)
        self.provider = FixtureProvider()
        app = create_app(self.provider, credentials={'alice': ('tenant', 'alice', True), 'bob': ('tenant', 'bob', False), 'other': ('other-tenant', 'alice', False)}, cache=self.store)
        self.client = TestClient(app, client=('127.0.0.1', 12345))
        self.body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}

    def post(self, key='alice', body=None, **headers):
        return self.client.post('/v1/chat/completions', json=body or self.body, headers={'Authorization': 'Bearer ' + key, **headers})

    def test_exact_isolation_expiry_and_clear(self):
        self.assertEqual(self.post().headers['x-aether-cache'], 'miss')
        hit = self.post()
        self.assertEqual(hit.headers['x-aether-cache'], 'exact')
        self.assertEqual(self.provider.calls, 1)
        self.assertEqual(hit.json()['aether']['upstream_usage']['total_tokens'], 0)
        self.assertEqual(self.post('bob').headers['x-aether-cache'], 'miss')
        self.assertEqual(self.post('other').headers['x-aether-cache'], 'miss')
        self.assertNotEqual(self.post(**{'X-Aether-Mode': 'off'}).json()['aether']['upstream_usage']['total_tokens'], 0)
        self.assertEqual(self.post(body={**self.body, 'temperature': .5}).headers['x-aether-cache'], 'bypass')
        self.assertEqual(self.post(**{'X-Aether-Corpus': 'v2'}).json()['choices'][0]['message']['content'], '3 hours')
        changed = {**self.body, 'messages': [{'role': 'system', 'content': 'A'}, *self.body['messages']]}
        self.assertEqual(self.post(body=changed).headers['x-aether-cache'], 'miss')
        changed['messages'][0]['content'] = 'B'
        self.assertEqual(self.post(body=changed).headers['x-aether-cache'], 'miss')
        self.assertEqual(self.post(body={**self.body, 'max_tokens': 2}).headers['x-aether-cache'], 'miss')
        other_question = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for staff?'}]}
        self.assertEqual(self.post(body=other_question).headers['x-aether-cache'], 'miss')
        self.now += 10
        self.assertEqual(self.post().headers['x-aether-cache'], 'miss')
        self.assertEqual(self.client.delete('/admin/cache', headers={'Authorization': 'Bearer bob'}).status_code, 401)
        self.assertEqual(self.client.request('DELETE', '/admin/cache', json={'user': 'bob'}, headers={'Authorization': 'Bearer alice'}).status_code, 422)
        self.assertEqual(self.client.delete('/admin/cache', headers={'Authorization': 'Bearer alice'}).status_code, 200)
        self.assertEqual(self.post().headers['x-aether-cache'], 'miss')

    def test_expired_records_are_purged(self):
        import sqlite3
        from contextlib import closing
        self.post()
        self.now += 10
        self.assertEqual(self.store.purge_expired(), 1)
        with closing(sqlite3.connect(self.store.path)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM entries').fetchone()[0], 0)
        self.assertEqual(self.post().headers['x-aether-cache'], 'miss')

    def test_cache_outage_bypasses_and_returns_fresh_result(self):
        import sqlite3
        from unittest.mock import patch
        with patch.object(self.store, 'generation', side_effect=sqlite3.OperationalError('unavailable')):
            response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['x-aether-cache'], 'bypass')
        self.assertEqual(response.headers['x-aether-reason'], 'cache_unavailable')
        self.assertEqual(self.post().headers['x-aether-cache'], 'miss')
        self.assertEqual(self.provider.calls, 2)

    def test_changed_source_and_local_admin_boundary(self):
        from unittest.mock import patch
        from aether.cedar import RULES
        self.assertEqual(self.post().headers['x-aether-cache'], 'miss')
        altered = list(RULES)
        altered[0] = {**altered[0], 'topic': 'changed source'}
        other_app = create_app(self.provider, credentials={'alice': ('tenant', 'alice', True)}, cache=self.store)
        remote = TestClient(other_app, client=('192.0.2.1', 1234))
        headers = {'Authorization': 'Bearer alice'}
        with patch('aether.gateway.RULES', tuple(altered)):
            self.assertEqual(remote.post('/v1/chat/completions', json=self.body, headers=headers).headers['x-aether-cache'], 'miss')
        self.assertEqual(remote.delete('/admin/cache', headers=headers).status_code, 401)

    def test_live_source_change_never_replays_old_answer(self):
        from aether.cedar import RULES
        from unittest.mock import patch
        first = self.post()
        self.assertEqual(first.json()['choices'][0]['message']['content'], '2 hours')
        self.assertEqual(self.post().headers['x-aether-cache'], 'exact')
        with patch.dict(RULES[0]['values'], {'v1': '99 hours'}):
            changed = self.post()
            self.assertEqual(changed.headers['x-aether-cache'], 'miss')
            self.assertEqual(changed.json()['choices'][0]['message']['content'], '99 hours')
            self.assertEqual(self.post().headers['x-aether-cache'], 'exact')

    def test_corrupt_cache_record_falls_back_to_fresh_inference(self):
        import sqlite3
        from contextlib import closing
        self.assertEqual(self.post().status_code, 200)
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute("UPDATE entries SET result='invalid json'")
            db.commit()
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['x-aether-cache'], 'bypass')
        self.assertEqual(response.json()['choices'][0]['message']['content'], '2 hours')
        self.assertEqual(self.provider.calls, 2)

    def test_structurally_corrupt_record_also_bypasses(self):
        import sqlite3
        from contextlib import closing
        self.assertEqual(self.post().status_code, 200)
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute("UPDATE entries SET result='{}'")
            db.commit()
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['x-aether-cache'], 'bypass')
        self.assertEqual(self.provider.calls, 2)

    def test_well_formed_record_with_changed_answer_bypasses(self):
        import json
        import sqlite3
        from contextlib import closing
        self.assertEqual(self.post().status_code, 200)
        with closing(sqlite3.connect(self.store.path)) as db:
            record = json.loads(db.execute('SELECT result FROM entries').fetchone()[0])
            record['result']['text'] = '99 hours'
            db.execute('UPDATE entries SET result=?', (json.dumps(record),))
            db.commit()
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['x-aether-cache'], 'bypass')
        self.assertEqual(response.json()['choices'][0]['message']['content'], '2 hours')
        self.assertEqual(self.provider.calls, 2)

    def test_legacy_record_is_safely_replaced_after_bypass(self):
        import json
        import sqlite3
        from contextlib import closing
        self.post()
        with closing(sqlite3.connect(self.store.path)) as db:
            record = json.loads(db.execute('SELECT result FROM entries').fetchone()[0])
            del record['checksum']
            db.execute('UPDATE entries SET result=?', (json.dumps(record),))
            db.commit()
        self.assertEqual(self.post().headers['x-aether-cache'], 'bypass')
        self.assertEqual(self.post().headers['x-aether-cache'], 'miss')
        self.assertEqual(self.post().headers['x-aether-cache'], 'exact')
        self.assertEqual(self.provider.calls, 3)

    def test_hit_expiring_during_record_validation_is_not_replayed(self):
        from unittest.mock import patch
        from aether.cache import _decode_record
        self.post()
        def slow_decode(*args):
            record = _decode_record(*args)
            self.now += 10
            return record
        with patch('aether.cache._decode_record', side_effect=slow_decode):
            response = self.post()
        self.assertEqual(response.headers['x-aether-cache'], 'miss')
        self.assertEqual(self.provider.calls, 2)

    def test_hit_expiring_during_reuse_encoding_is_not_replayed(self):
        from unittest.mock import patch
        from aether.cache import _encode_record
        self.assertEqual(self.post().headers['x-aether-cache'], 'miss')
        def slow_encode(record):
            encoded = _encode_record(record)
            self.now += 10
            return encoded
        with patch('aether.cache._encode_record', side_effect=slow_encode):
            response = self.post()
        self.assertNotEqual(response.headers['x-aether-cache'], 'exact')
        self.assertEqual(self.provider.calls, 2)

    def test_hit_expiring_before_delivery_is_not_replayed(self):
        from unittest.mock import patch
        original_get = self.store.get
        self.assertEqual(self.post().headers['x-aether-cache'], 'miss')
        def delayed_get(*args):
            result = original_get(*args)
            self.now += 10
            return result
        with patch.object(self.store, 'get', side_effect=delayed_get):
            response = self.post()
        self.assertNotEqual(response.headers['x-aether-cache'], 'exact')
        self.assertEqual(self.provider.calls, 2)

    def test_truncated_and_off_never_write(self):
        body = {**self.body, 'max_tokens': 1}
        self.assertEqual(self.post(body=body).json()['choices'][0]['finish_reason'], 'length')
        self.post(body=body)
        self.post(**{'X-Aether-Mode': 'off'})
        self.post(**{'X-Aether-Mode': 'off'})
        self.assertEqual(self.provider.calls, 4)


if __name__ == '__main__':
    unittest.main()

class CacheRaceTest(unittest.IsolatedAsyncioTestCase):
    async def test_clear_during_inference_cannot_repopulate(self):
        import asyncio
        import httpx
        with tempfile.TemporaryDirectory() as directory:
            provider = FixtureProvider(delay=.05)
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            app = create_app(provider, credentials={'admin': ('t', 'u', True)}, cache=cache)
            transport = httpx.ASGITransport(app=app, client=('127.0.0.1', 1234))
            async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
                headers = {'Authorization': 'Bearer admin'}
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                pending = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=headers))
                while not provider.calls:
                    await asyncio.sleep(.001)
                self.assertEqual((await client.delete('/admin/cache', headers=headers)).status_code, 200)
                self.assertEqual((await pending).status_code, 200)
                self.assertEqual((await client.post('/v1/chat/completions', json=body, headers=headers)).headers['x-aether-cache'], 'miss')
                self.assertEqual(provider.calls, 2)

    async def test_failed_provider_is_never_cached(self):
        import httpx
        with tempfile.TemporaryDirectory() as directory:
            provider = FixtureProvider(incomplete=True)
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            app = create_app(provider, api_key='key', cache=cache)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                for _ in range(2):
                    self.assertEqual((await client.post('/v1/chat/completions', json=body, headers={'Authorization': 'Bearer key'})).status_code, 503)
                self.assertEqual(provider.calls, 2)

    async def test_source_change_during_inference_rejects_and_never_writes(self):
        import asyncio
        import httpx
        from unittest.mock import patch
        from aether.cedar import RULES
        with tempfile.TemporaryDirectory() as directory:
            provider = FixtureProvider(delay=.05)
            cache = ExactCache(Path(directory) / 'cache.sqlite')
            app = create_app(provider, api_key='key', cache=cache)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                headers = {'Authorization': 'Bearer key'}
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                pending = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=headers))
                while not provider.calls:
                    await asyncio.sleep(.001)
                with patch.dict(RULES[0]['values'], {'v1': '99 hours'}):
                    response = await pending
                    self.assertEqual(response.status_code, 503)
                    self.assertEqual(response.json()['error']['category'], 'source_changed')
                    changed = await client.post('/v1/chat/completions', json=body, headers=headers)
                    self.assertEqual(changed.headers['x-aether-cache'], 'miss')
                    self.assertEqual(changed.json()['choices'][0]['message']['content'], '99 hours')
                original = await client.post('/v1/chat/completions', json=body, headers=headers)
                self.assertEqual(original.headers['x-aether-cache'], 'miss')
                self.assertEqual(original.json()['choices'][0]['message']['content'], '2 hours')
