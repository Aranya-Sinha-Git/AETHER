# AETHER progress

GitHub checkpoint · 2026-12-29 · Pushed T01–T02 baseline `0ee4d3f` to [Aranya-Sinha-Git/AETHER](https://github.com/Aranya-Sinha-Git/AETHER) on `main` and verified the remote tip. Windows CPython 3.13.6 passed Cedar 2/2 and CPU 3/3. [Windows CI](https://github.com/Aranya-Sinha-Git/AETHER/actions/runs/52518500387) passed installation and tests.

Planning update 2026-12-29. See [implementation plan](../IMPLEMENTATION.md) and D06. All implementation work starts pending. Use active, blocked, verified or deferred as work proceeds. Record the actual checkpoint and evidence before marking verified. A dash means no recorded value.

| Ticket | Deliverable | Depends on | State | Owner | Checkpoint / evidence | Blocker | Next action |
|---|---|---|---|---|---|---|---|
| T01 | Foundation and hardware inventory | - | verified | Codex | Offline wheel installation and smoke test passed; see docs/DEVELOPMENT.md | Local network source install unverified | Complete |
| T02 | Cedar and the provider boundary | T01 | verified | Codex | 20 rules, 19 families; focused 2/2 and CPU suite 3/3 passed | - | Complete |
| T03 | Gateway | T02 | verified | Codex | Windows CPython 3.13.6: focused 5/5, CPU 8/8 and fresh `.[dev]` install 8/8; Windows CI run 52520362153 passed | Fixture is synthetic and does not interpret instructions or sample | Complete |
| T04 | Exact cache and invalidation | T03 | verified | Codex | Windows CPython 3.13.6: focused 7/7 and CPU 15/15; Windows CI run 52521316291 passed | Fixture-only; expired on-disk records purge while service runs | Complete |
| T05 | Coalescing and first demonstration | T04 | verified | Codex | Windows CPython 3.13.6: focused 7/7, CPU 22/22; fixture demo 3 x 20 requests: exact 1 call vs off 20; raw observations project/t05-demo.json | Synthetic fixture; prior Gate 1 findings repaired locally, independent review pending | Sync repair and perform independent Gate 1 review |
| T06 | Real local inference | T03 | pending | — | — | — | Read T06 |
| T07 | CPU search oracle | T04 | pending | — | — | — | Read T07 |
| T08 | Verified reuse | T05 and T07 | pending | — | — | — | Read T08 |
| T09 | Compression | T06 and T07 | pending | — | — | — | Read T09 |
| T10 | End-to-end application demo | T05, T08 and T09 | pending | — | — | — | Read T10 |
| T11 | Eviction study | T05 | pending | — | — | — | Read T11 |
| T12 | Library HNSW comparison | T07 | pending | — | — | — | Read T12 |
| T13 | GPU similarity benchmark | T07 | pending | — | — | — | Read T13 |
| T14 | Local distributed cache | T05 and T07 | pending | — | — | — | Read T14 |
| T15 | Evaluation | T10 | pending | — | — | — | Read T15 |
| T16 | Interactive public replay | T15 | pending | — | — | — | Read T16 |
| T17 | Python package and contributor experience | T10 | pending | — | — | — | Read T17 |
| T18 | Final audit and application link | T15–T17 | pending | — | — | — | Read T18 |




## Gate 1 repair checkpoint - 2026-12-29

The owner identified three blocked findings: mutable source reuse, follower expiry and corrupt cache fallback. Regression tests reproduced all three before repairs. Windows CPython 3.13.6: `python -m unittest discover -s tests -p test_cache.py -v` passed 14/14, `python -m unittest discover -s tests -p test_coalescing.py -v` passed 11/11, and the full CPU suite passed 33/33. The synthetic 20-request demonstration repeated three times per mode: exact 1 call, off 20 calls, zero failed responses; see `project/gate1-repair-demo.json`. Repair sync, CI and an independent read-only Gate 1 review remain pending. Do not start T06 until Gate 1 passes.
