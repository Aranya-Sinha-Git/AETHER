import asyncio
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from aether.cache import ExactCache
from aether.cedar import RULES
from aether.gateway import create_app
from aether.providers.fixture import FixtureProvider

QUESTION = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
HEADERS = {'Authorization': 'Bearer key'}
RESULT = {'text': 'old', 'finish_reason': 'stop', 'prompt_tokens': 1, 'completion_tokens': 1}


class ReviewRaces(unittest.TestCase):
    def test_source_change_during_final_validation_rejects_hit(self):
        with tempfile.TemporaryDirectory() as directory:
            class ChangingCache(ExactCache):
                changed = False
                def is_current(self, *args, **kwargs):
                    result = super().is_current(*args, **kwargs)
                    if not self.changed:
                        self.changed = True
                        RULES[0]['values']['v1'] = '99 hours'
                    return result
            provider = FixtureProvider()
            cache = ChangingCache(Path(directory) / 'db')
            client = TestClient(create_app(provider, api_key='key', cache=cache))
            with patch.dict(RULES[0]['values']):
                self.assertEqual(client.post('/v1/chat/completions', json=QUESTION, headers=HEADERS).status_code, 200)
                response = client.post('/v1/chat/completions', json=QUESTION, headers=HEADERS)
                self.assertNotEqual(response.json().get('choices', [{}])[0].get('message', {}).get('content'), '2 hours')
                self.assertNotEqual(response.headers.get('x-aether-cache'), 'exact')

    def test_publication_guard_is_shared_across_processes(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as directory:
            cache = ExactCache(Path(directory) / 'db')
            script = ("import sys; from aether.cache import ExactCache; "
                      "cache=ExactCache(sys.argv[1]); print('ready', flush=True); "
                      "print(cache.get('s','k'), flush=True)")
            child = None
            try:
                with cache._publication_guard():
                    child = subprocess.Popen([sys.executable, '-c', script, cache.path],
                                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    self.assertEqual(child.stdout.readline().strip(), 'ready')
                    with self.assertRaises(subprocess.TimeoutExpired):
                        child.wait(timeout=.2)
                stdout, stderr = child.communicate(timeout=5)
                self.assertEqual(child.returncode, 0, stderr)
                self.assertEqual(stdout.strip(), 'None')
            finally:
                if child is not None:
                    if child.poll() is None:
                        child.terminate()
                    child.communicate(timeout=5)

    def test_late_commit_is_never_visible_to_concurrent_reader(self):
        committed = threading.Event()
        class SlowCommit(sqlite3.Connection):
            def commit(self):
                super().commit()
                if threading.current_thread().name == 'writer':
                    committed.set()
                    time.sleep(.25)
        class Cache(ExactCache):
            def _connect(self):
                return sqlite3.connect(self.path, timeout=2, isolation_level=None, factory=SlowCommit)
        with tempfile.TemporaryDirectory() as directory:
            cache = Cache(Path(directory) / 'db')
            outcome, observed = [], []
            def writer():
                outcome.append(cache.put_if_current('s', 'k', 0, RESULT, metadata={}, deadline=time.monotonic() + .05))
            thread = threading.Thread(target=writer, name='writer')
            thread.start()
            self.assertTrue(committed.wait(2))
            time.sleep(.08)
            reader = threading.Thread(target=lambda: observed.append(cache.get('s', 'k')))
            reader.start()
            thread.join(3)
            reader.join(3)
            self.assertFalse(thread.is_alive())
            self.assertFalse(reader.is_alive())
            self.assertEqual(outcome, [False])
            self.assertEqual(observed, [None])
            self.assertIsNone(cache.get('s', 'k'))
            self.assertTrue(cache.put_if_current('s', 'k', 0, RESULT, metadata={}, deadline=time.monotonic() + 2))
            self.assertEqual(cache.get('s', 'k')['text'], 'old')


class EventLoopRace(unittest.IsolatedAsyncioTestCase):
    async def test_source_change_during_final_follower_validation_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            class ChangingCache(ExactCache):
                checks = 0
                def is_current(self, *args, **kwargs):
                    result = super().is_current(*args, **kwargs)
                    self.checks += 1
                    if self.checks == 2:
                        RULES[0]['values']['v1'] = '99 hours'
                    return result
            provider = FixtureProvider(delay=.05)
            cache = ChangingCache(Path(directory) / 'db')
            app = create_app(provider, api_key='key', cache=cache)
            with patch.dict(RULES[0]['values']):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                    responses = await asyncio.gather(*(client.post('/v1/chat/completions', json=QUESTION, headers=HEADERS) for _ in range(2)))
                    self.assertEqual(responses[0].status_code, 200)
                    self.assertEqual(responses[1].status_code, 503)
                    self.assertEqual(responses[1].json()['error']['category'], 'source_changed')
                    self.assertEqual(provider.calls, 1)

    async def test_sqlite_lock_does_not_block_heartbeat_or_cancellation(self):
        with tempfile.TemporaryDirectory() as directory:
            class TrackingCache(ExactCache):
                entered = threading.Event()
                finished = threading.Event()
                def get(self, *args, **kwargs):
                    self.entered.set()
                    try:
                        return super().get(*args, **kwargs)
                    finally:
                        self.finished.set()
            cache = TrackingCache(Path(directory) / 'db')
            app = create_app(FixtureProvider(), api_key='key', cache=cache, timeout=.5)
            with closing(sqlite3.connect(cache.path, timeout=2, isolation_level=None)) as db:
                db.execute('BEGIN IMMEDIATE')
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                    pending = asyncio.create_task(client.post('/v1/chat/completions', json=QUESTION, headers=HEADERS))
                    self.assertTrue(await asyncio.to_thread(cache.entered.wait, 1))
                    start = time.monotonic()
                    await asyncio.sleep(.02)
                    elapsed = time.monotonic() - start
                    pending.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await pending
                    self.assertLess(elapsed, .3)
                db.rollback()
                self.assertTrue(await asyncio.to_thread(cache.finished.wait, 3))
