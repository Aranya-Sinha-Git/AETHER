# Current handover

**2026-12-29 - Gate 1 remains blocked.** Repair `6528a9c` was pushed to main and origin matched. Windows CI run 52524155996 failed 1/33: `test_provider_timeout_releases_followers` expected a successful retry but received 504. The cause is not established; do not loosen the assertion or timeout without evidence. The user requested source, expiry and corruption repairs, a sync, and independent Gate 1 review before T06.

The committed repair adds source snapshots, follower generation/expiry validation and corrupt-record fallback. Windows CPython 3.13.6: cache 14/14, coalescing 11/11, full CPU 33/33. Fixture demo: three 20-request runs per mode, exact 1 vs off 20 provider calls, zero failures; raw `project/gate1-repair-demo.json`.

A same-session read-only review found a remaining high-priority expiry defect: `ExactCache.get` checks the clock, then encodes and updates the reuse record before returning. With TTL 10 and a fake clock advanced from 0 to 10 inside patched `_encode_record`, the second request returned `200`, `X-Aether-Cache: exact`, and provider calls stayed at 1. This violates expiry at the boundary. The check is not an independent review.

**Resume:** Write this regression first. Ensure expiration is rechecked after all potentially slow hit processing and before delivery, including follower paths. Investigate the CI timeout-retry failure with a bounded reproduction. Run focused and CPU checks, refresh evidence, sync and verify CI, then obtain the independent read-only Gate 1 review. Do not start T06 until it passes.
