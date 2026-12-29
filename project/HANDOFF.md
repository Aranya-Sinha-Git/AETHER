# Current handover

**2026-12-29 - Gate 1 expiry and timeout repairs locally tested; sync and independent review pending.** T01-T05 are on main through `7533a28`; Gate 1 is blocked until a separate read-only review passes. Do not start T06.

Cache hits and followers recheck expiry after slow processing and before replay. Cache writes receive a monotonic deadline; a controlled late write no longer populates the cache after a 504. Two prior Windows CI runs failed the timeout-recovery retry. A local 60 ms write under a 30 ms deadline reproduced a 504 and late cache write, but the hosted-run cause is not proven. The synthetic test budget/delay was scaled from 30/200 ms to 300/2000 ms, retaining the same ratio and assertions.

Windows CPython 3.13.6: focused cache 16/16, coalescing 13/13, full CPU 37/37. Fixture demo repeated three times per mode: 20 concurrent requests produced exact 1 vs off 20 calls, no errors. Raw observations and code hashes: `project/gate1-expiry-demo.json`.

**Resume:** Review and commit this diff, push and verify origin tip and CI. Obtain an independent read-only Gate 1 review of the committed milestone; record any findings before deciding whether it passes.
