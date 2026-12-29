# Current handover

**2026-12-29 - Independent Gate 1 review blocked.** Expiry/timeout repair `ca89eab` was pushed and origin matched. Windows CI run 52525692373 passed; Windows CPython 3.13.6 focused cache 16/16, coalescing 13/13 and CPU 37/37 passed. The separate read-only reviewer also passed CPU 37/37. Fixture demo: 20-request bursts, exact 1 vs off 20 calls in three repeats; raw `project/gate1-expiry-demo.json`.

Three high-severity review findings were independently reproduced with temporary databases:

1. Source changes during final `cache.is_current` can return the old exact answer; followers have the same ordering.
2. A commit visible after its request deadline can be read by a concurrent thread. The read increments reuse count, so the late writer's conditional cleanup misses the row.
3. Synchronous cache I/O blocks the event loop: a 300 ms read delayed a 20 ms heartbeat about 313 ms, despite a 50 ms timeout.

**Resume:** Add regression tests for source changes during final validation, a paused post-commit writer with concurrent reader, and SQLite lock contention with heartbeat/cancellation. Repair without weakening assertions, run focused and full CPU checks, sync and verify CI, then obtain a fresh independent Gate 1 review. Do not start T06 until the gate passes.
