# Current handover

**2026-12-29 - Gate 1 replay authorization locally tested; sync and independent review pending.** Branch began clean and matched origin at `ec8f80a`. The owner requested expiry/invalidation repair, CI investigation and independent review before T06.

Replay source, generation and expiry now validate under the publication guard; a clear overlapping this validation waits. No inference runs in the guard. Exact and follower regressions cover expiry and overlapping clear. Six previously failing hosted concurrency tests assumed a fixed leader/follower order; those scenarios now synchronize the leader and follower explicitly, retaining their assertions. The cause on hosted CI remains unconfirmed until rerun.

Windows CPython 3.13.6: focused races 9/9; coalescing 13/13 in each of three runs; CPU 46/46. Fixture demo repeated three times per mode: 20 requests produced exact 1 vs off 20 provider calls, zero errors; raw `project/gate1-authorization-demo.json`.

**Resume:** Review and commit the diff, push and verify origin tip and hosted CI. Obtain an independent read-only Gate 1 review of the committed milestone; record its findings. Do not start T06 until it passes.
