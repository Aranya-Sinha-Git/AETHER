"""Deterministically start a leader and wait for a follower to join."""
import asyncio
from unittest.mock import patch
from aether.providers.fixture import FixtureProvider


async def ordered_pair(client, app, body, headers):
    started = asyncio.Event()
    joined = asyncio.Event()
    release = asyncio.Event()
    original_complete = FixtureProvider.complete_chat
    coalescer = app.state.coalescer
    original_run = coalescer.run

    async def gated_complete(provider, request, **kwargs):
        started.set()
        await release.wait()
        return await original_complete(provider, request, **kwargs)

    async def observed_run(key, work, *, timeout):
        if key in coalescer.pending:
            joined.set()
        return await original_run(key, work, timeout=timeout)

    tasks = []
    try:
        with patch.object(FixtureProvider, 'complete_chat', gated_complete), patch.object(coalescer, 'run', observed_run):
            tasks.append(asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=headers)))
            await asyncio.wait_for(started.wait(), 3)
            tasks.append(asyncio.create_task(client.post('/v1/chat/completions', json=body, headers=headers)))
            await asyncio.wait_for(joined.wait(), 3)
            release.set()
            return await asyncio.gather(*tasks)
    finally:
        release.set()
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
