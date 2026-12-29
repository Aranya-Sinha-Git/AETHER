import asyncio
import tempfile
import unittest
from pathlib import Path
import httpx
from aether.cache import ExactCache
from aether.coalescing import Coalescer
from aether.gateway import create_app
from aether.providers.fixture import FixtureProvider


class CoalescingTest(unittest.IsolatedAsyncioTestCase):
    async def test_burst_and_off_control(self):
        with tempfile.TemporaryDirectory() as directory:
            provider = FixtureProvider(delay=.1)
            app = create_app(provider, api_key='key', cache=ExactCache(Path(directory) / 'db'), capacity=25)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                headers = {'Authorization': 'Bearer key'}
                async def burst(extra):
                    return await asyncio.gather(*(client.post('/v1/chat/completions', json=body, headers={**headers, **extra}) for _ in range(20)))
                responses = await burst({})
                self.assertTrue(all(r.status_code == 200 for r in responses))
                self.assertEqual(provider.calls, 1)
                self.assertEqual(len(app.state.coalescer.pending), 0)
                self.assertEqual((await client.post('/v1/chat/completions', json=body, headers=headers)).headers['x-aether-cache'], 'exact')
                await burst({'X-Aether-Mode': 'off'})
                self.assertEqual(provider.calls, 21)

    async def test_cancellation_failure_timeout_and_retry(self):
        c = Coalescer()
        started = asyncio.Event()
        finish = asyncio.Event()
        calls = 0
        async def work():
            nonlocal calls
            calls += 1
            started.set()
            await finish.wait()
            return 'ok'
        leader = asyncio.create_task(c.run(('scope', 0), work, timeout=1))
        await started.wait()
        follower = asyncio.create_task(c.run(('scope', 0), work, timeout=1))
        await asyncio.sleep(0)
        follower.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await follower
        finish.set()
        self.assertEqual((await leader)[0], 'ok')
        await asyncio.sleep(0)
        self.assertEqual(c.pending, {})
        self.assertEqual(calls, 1)
        async def fail():
            raise ValueError('failure')
        with self.assertRaises(ValueError):
            await c.run(('scope', 0), fail, timeout=1)
        await asyncio.sleep(0)
        self.assertEqual(c.pending, {})
        self.assertEqual((await c.run(('scope', 0), work, timeout=1))[0], 'ok')
        finish.clear()
        with self.assertRaises(TimeoutError):
            await c.run(('scope', 0), work, timeout=.001)
        finish.set()
        await asyncio.sleep(.01)
        self.assertEqual(c.pending, {})

    async def test_scope_and_generation_isolation(self):
        with tempfile.TemporaryDirectory() as directory:
            provider = FixtureProvider(delay=.1)
            cache = ExactCache(Path(directory) / 'db')
            app = create_app(provider, credentials={'a': ('tenant', 'a', True), 'b': ('tenant', 'b', False)}, cache=cache, capacity=5)
            transport = httpx.ASGITransport(app=app, client=('127.0.0.1', 1234))
            async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                a, b = {'Authorization': 'Bearer a'}, {'Authorization': 'Bearer b'}
                first = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=a))
                while provider.calls < 1:
                    await asyncio.sleep(.001)
                follower = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=a))
                other = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=b))
                while provider.calls < 2:
                    await asyncio.sleep(.001)
                self.assertEqual((await client.delete('/admin/cache', headers=a)).status_code, 200)
                new = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=a))
                results = await asyncio.gather(first, follower, other, new)
                self.assertEqual([r.status_code for r in results], [200, 503, 200, 200])
                self.assertEqual(results[1].json()['error']['category'], 'invalidated')
                self.assertEqual(provider.calls, 3)
                self.assertEqual(len(app.state.coalescer.pending), 0)
                self.assertEqual((await client.post('/v1/chat/completions', json=body, headers=a)).headers['x-aether-cache'], 'exact')

    async def test_leader_failure_releases_followers_and_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            provider = FixtureProvider(delay=.05)
            app = create_app(provider, api_key='key', cache=ExactCache(Path(directory) / 'db'))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                headers = {'Authorization': 'Bearer key'}
                first = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=headers))
                while not provider.calls:
                    await asyncio.sleep(.001)
                follower = asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=headers))
                await asyncio.sleep(.01)
                provider.incomplete = True
                self.assertEqual([r.status_code for r in await asyncio.gather(first, follower)], [503, 503])
                self.assertEqual(len(app.state.coalescer.pending), 0)
                provider.incomplete = False
                self.assertEqual((await client.post('/v1/chat/completions', json=body, headers=headers)).status_code, 200)
                self.assertEqual(provider.calls, 2)

    async def test_cancelled_leader_keeps_shared_work_alive(self):
        c = Coalescer()
        started = asyncio.Event()
        finish = asyncio.Event()
        async def work():
            started.set()
            await finish.wait()
            return 'done'
        leader = asyncio.create_task(c.run('same', work, timeout=1))
        await started.wait()
        follower = asyncio.create_task(c.run('same', work, timeout=1))
        await asyncio.sleep(0)
        leader.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await leader
        finish.set()
        self.assertEqual(await follower, ('done', False))
        await asyncio.sleep(0)
        self.assertEqual(c.pending, {})

    async def test_provider_timeout_releases_followers(self):
        with tempfile.TemporaryDirectory() as directory:
            # Keep the 20/3 delay-to-timeout ratio while allowing hosted Windows
            # scheduling and SQLite work on the successful retry.
            provider = FixtureProvider(delay=2)
            app = create_app(provider, api_key='key', cache=ExactCache(Path(directory) / 'db'), timeout=.3)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                headers = {'Authorization': 'Bearer key'}
                results = await asyncio.gather(*(client.post('/v1/chat/completions', json=body, headers=headers) for _ in range(5)))
                self.assertTrue(all(r.status_code == 504 for r in results))
                await asyncio.sleep(.01)
                self.assertEqual(len(app.state.coalescer.pending), 0)
                provider.delay = 0
                self.assertEqual((await client.post('/v1/chat/completions', json=body, headers=headers)).status_code, 200)

    async def test_shutdown_cancels_pending_work(self):
        c = Coalescer()
        started = asyncio.Event()
        async def work():
            started.set()
            await asyncio.Event().wait()
        waiter = asyncio.create_task(c.run('one', work, timeout=2))
        await started.wait()
        await c.close()
        with self.assertRaises(asyncio.CancelledError):
            await waiter
        self.assertEqual(c.pending, {})

    async def test_follower_rejects_expired_shared_result(self):
        with tempfile.TemporaryDirectory() as directory:
            now = [0.0]
            class ClockJumpCache(ExactCache):
                def put_if_current(self, *args, **kwargs):
                    stored = super().put_if_current(*args, **kwargs)
                    now[0] = 10.0
                    return stored
            cache = ClockJumpCache(Path(directory) / 'db', clock=lambda: now[0], ttl=10)
            provider = FixtureProvider(delay=.05)
            app = create_app(provider, api_key='key', cache=cache)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                headers = {'Authorization': 'Bearer key'}
                results = await asyncio.gather(*(client.post('/v1/chat/completions', json=body, headers=headers) for _ in range(2)))
                self.assertEqual(provider.calls, 1)
                self.assertEqual([r.status_code for r in results], [200, 503])
                self.assertEqual(results[1].json()['error']['category'], 'expired')
                self.assertEqual(len(app.state.coalescer.pending), 0)

    async def test_truncated_followers_get_fresh_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            provider = FixtureProvider(delay=.05)
            app = create_app(provider, api_key='key', cache=ExactCache(Path(directory) / 'db'))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'max_tokens': 1, 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                headers = {'Authorization': 'Bearer key'}
                results = await asyncio.gather(*(client.post('/v1/chat/completions', json=body, headers=headers) for _ in range(2)))
                self.assertEqual([r.status_code for r in results], [200, 200])
                self.assertTrue(all(r.json()['choices'][0]['finish_reason'] == 'length' for r in results))
                self.assertEqual(results[1].headers['x-aether-reason'], 'not_reusable')
                self.assertEqual(provider.calls, 2)

    async def test_corruption_during_shared_work_falls_back_to_fresh_inference(self):
        import sqlite3
        from contextlib import closing
        with tempfile.TemporaryDirectory() as directory:
            class CorruptAfterWriteCache(ExactCache):
                def put_if_current(self, *args, **kwargs):
                    stored = super().put_if_current(*args, **kwargs)
                    with closing(sqlite3.connect(self.path)) as db:
                        db.execute("UPDATE entries SET result='invalid'")
                        db.commit()
                    return stored
            provider = FixtureProvider(delay=.05)
            cache = CorruptAfterWriteCache(Path(directory) / 'db')
            app = create_app(provider, api_key='key', cache=cache)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                headers = {'Authorization': 'Bearer key'}
                results = await asyncio.gather(*(client.post('/v1/chat/completions', json=body, headers=headers) for _ in range(2)))
                self.assertEqual([r.status_code for r in results], [200, 200])
                self.assertEqual(results[1].headers['x-aether-reason'], 'cache_unavailable')
                self.assertEqual(provider.calls, 2)

    async def test_failed_cache_write_makes_follower_infer_fresh(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as directory:
            class WriteFailureCache(ExactCache):
                def put_if_current(self, *args, **kwargs):
                    raise sqlite3.OperationalError('write failed')
            provider = FixtureProvider(delay=.05)
            cache = WriteFailureCache(Path(directory) / 'db')
            app = create_app(provider, api_key='key', cache=cache)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                headers = {'Authorization': 'Bearer key'}
                results = await asyncio.gather(*(client.post('/v1/chat/completions', json=body, headers=headers) for _ in range(2)))
                self.assertEqual([r.status_code for r in results], [200, 200])
                self.assertEqual(results[1].headers['x-aether-reason'], 'cache_unavailable')
                self.assertEqual(provider.calls, 2)

    async def test_timed_out_write_does_not_populate_cache(self):
        import time
        with tempfile.TemporaryDirectory() as directory:
            class SlowWriteCache(ExactCache):
                delay = .3
                def put_if_current(self, *args, **kwargs):
                    time.sleep(self.delay)
                    return super().put_if_current(*args, **kwargs)
            provider = FixtureProvider(delay=0)
            cache = SlowWriteCache(Path(directory) / 'db')
            app = create_app(provider, api_key='key', cache=cache, timeout=.2)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                headers = {'Authorization': 'Bearer key'}
                self.assertEqual((await client.post('/v1/chat/completions', json=body, headers=headers)).status_code, 504)
                cache.delay = 0
                retry = await client.post('/v1/chat/completions', json=body, headers=headers)
                self.assertEqual(retry.status_code, 200)
                self.assertEqual(retry.headers['x-aether-cache'], 'miss')
                self.assertEqual(provider.calls, 2)

    async def test_follower_expiring_after_source_recheck_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            now = [0.0]
            class ClockJumpAfterCheck(ExactCache):
                checks = 0
                def is_current(self, *args, **kwargs):
                    result = super().is_current(*args, **kwargs)
                    self.checks += 1
                    if self.checks == 1:
                        now[0] = 10.0
                    return result
            cache = ClockJumpAfterCheck(Path(directory) / 'db', clock=lambda: now[0], ttl=10)
            provider = FixtureProvider(delay=.05)
            app = create_app(provider, api_key='key', cache=cache)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
                headers = {'Authorization': 'Bearer key'}
                results = await asyncio.gather(*(client.post('/v1/chat/completions', json=body, headers=headers) for _ in range(2)))
                self.assertEqual([r.status_code for r in results], [200, 503])
                self.assertEqual(results[1].json()['error']['category'], 'expired')
                self.assertEqual(provider.calls, 1)
