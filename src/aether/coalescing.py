"""Bounded shared work; cancellation of a waiter never cancels its peers."""
import asyncio


class CoalescingOverload(Exception):
    pass


class Coalescer:
    def __init__(self, *, max_pending=64):
        if max_pending < 1:
            raise ValueError('max_pending must be positive')
        self.max_pending = max_pending
        self.pending = {}

    async def close(self):
        tasks = tuple(self.pending.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def run(self, key, work, *, timeout):
        task = self.pending.get(key)
        leader = task is None
        if leader:
            if len(self.pending) >= self.max_pending:
                raise CoalescingOverload()
            task = asyncio.create_task(asyncio.wait_for(work(), timeout))
            self.pending[key] = task
            def done(finished):
                if self.pending.get(key) is finished:
                    self.pending.pop(key, None)
                if not finished.cancelled():
                    finished.exception()  # Observe errors even if every waiter departed.
            task.add_done_callback(done)
        return await asyncio.wait_for(asyncio.shield(task), timeout), leader
