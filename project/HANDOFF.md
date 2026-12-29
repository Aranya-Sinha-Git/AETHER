# Current handover

**2026-12-29 - Gate 1 repair batch locally tested; independent review pending.** T01-T05 are on main through `09ee9bf` with Windows CI run 52522029607 passed. The owner requested repairs for stale source reuse, expired followers and corrupt cache rows before a new Gate 1 review.

The fixture now answers from a per-request source snapshot and rechecks the source before reuse and after inference. Followers validate the stored result's generation, expiry and integrity; unavailable stores and incomplete results use fresh inference rather than uncertain reuse. Corrupt or legacy rows bypass to fresh inference. The unkeyed checksum detects accidental corruption, not malicious local writes.

Windows CPython 3.13.6: focused cache 14/14, coalescing 11/11, full CPU 33/33. The fixture demonstration repeated three times per mode: 20 simultaneous requests gave exact 1 vs off 20 provider calls, zero failures, with exact follow-up hits. Raw observations and source hashes: `project/gate1-repair-demo.json`.

**Resume:** Review the repair diff, commit and push; verify origin tip and CI. Then conduct the runbook's independent read-only Gate 1 review. Do not begin T06 until the gate passes.
