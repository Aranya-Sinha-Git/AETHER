# AETHER progress

GitHub checkpoint · 2026-12-29 · Pushed T01–T02 baseline `0ee4d3f` to [Aranya-Sinha-Git/AETHER](https://github.com/Aranya-Sinha-Git/AETHER) on `main` and verified the remote tip. Windows CPython 3.13.6 passed Cedar 2/2 and CPU 3/3. [Windows CI](https://github.com/Aranya-Sinha-Git/AETHER/actions/runs/52518500387) passed installation and tests.

Planning update 2026-12-29. See [implementation plan](../IMPLEMENTATION.md) and D06. All implementation work starts pending. Use active, blocked, verified or deferred as work proceeds. Record the actual checkpoint and evidence before marking verified. A dash means no recorded value.

| Ticket | Deliverable | Depends on | State | Owner | Checkpoint / evidence | Blocker | Next action |
|---|---|---|---|---|---|---|---|
| T01 | Foundation and hardware inventory | - | verified | Codex | Offline wheel installation and smoke test passed; see docs/DEVELOPMENT.md | Local network source install unverified | Complete |
| T02 | Cedar and the provider boundary | T01 | verified | Codex | 20 rules, 19 families; focused 2/2 and CPU suite 3/3 passed | - | Complete |
| T03 | Gateway | T02 | verified | Codex | Windows CPython 3.13.6: focused 5/5, CPU 8/8 and fresh `.[dev]` install 8/8; Windows CI run 52520362153 passed | Fixture is synthetic and does not interpret instructions or sample | Complete |
| T04 | Exact cache and invalidation | T03 | verified | Codex | `f3504cf`: Windows CPU 46/46, CI 52529227557 and independent Gate 1 review passed | Fixture-only cache eligibility | Complete |
| T05 | Coalescing and first demonstration | T04 | verified | Codex | `f3504cf`: focused races 9/9, CPU 46/46, CI and independent Gate 1 review passed | Two tests retain timing/polling scheduling risk | Complete |
| T06 | Real local inference | T03 | verified | Codex | `db0d712`: `t06-inference-evidence.json`; focused 3/3, CPU 49/49, Windows CI 52564406540 passed; remote SHA verified | Two examples only; 0.5B candidate failed abstention | Complete |
| T07 | CPU search oracle | T04 | verified | Codex | `3161fd2`; focused retrieval 11/11, full CPU 60/60, real pinned model in `project/t07-embedding-evidence.json`; Windows CI 52569705159 passed and remote SHA matched | T08 must enforce protected-fact mismatches; cosine is only candidate ranking | Complete |
| T08 | Verified reuse | T05 and T07 | verified | Codex | `c979c29`; Windows CPython 3.13.6: focused 18/18, CPU 78/78, real pinned NLI dev run accepted 4/15; CI run 52576661077 passed; see `t08-verification-evidence.json` and `t08-gateway-demo.json` | Local provider cache eligibility was deferred to T10 and is now implemented | Complete |
| T09 | Compression | T06 and T07 | verified | Codex | `b62cd30`: focused 8/8, local-provider 4/4, CPU 87/87; fresh `.[dev,compression]` install and CPU 87/87; real Qwen/MiniLM evidence; Windows CI 52586648593 passed and remote SHA matched | Two public curated examples only | Complete |
| T10 | End-to-end application demo | T05, T08 and T09 | verified | Codex | `f863302`: Windows CI 52592928738 passed and remote SHA matched; local CPU 96/96; independent Gate 2 PASS; all 10 real-demo checks in `t10-end-to-end-evidence.json` | One curated local run and small synthetic question set; no held-out quality estimate | Complete |
| T11 | Eviction study | T05 | verified | Codex | `86b1b17`: Windows CI 52782239887 passed and remote SHA matched; Win11 / CPython 3.13.6 focused 6/6, full CPU 102/102, `pip check` clean; see `t11-generation-costs.json` and `t11-eviction-study.json` | One synthetic trace and one CPU machine; production policy unchanged | Complete |
| T12 | Library HNSW comparison | T07 | verified | Codex | `7454ed1` implementation; Windows CPython 3.13.6 focused 4/4, CPU 106/106, `pip check` clean; six seeded sweeps pass; CI 52788169703 passed both jobs on follow-up `a054b48`, remote tip matched | HNSW has no >=0.95-recall speed win on the measured corpus | Complete |
| T13 | GPU similarity benchmark | T07 | pending | — | — | — | Read T13 |
| T14 | Local distributed cache | T05 and T07 | pending | — | — | — | Read T14 |
| T15 | Evaluation | T10 | pending | — | — | — | Read T15 |
| T16 | Interactive public replay | T15 | pending | — | — | — | Read T16 |
| T17 | Python package and contributor experience | T10 | pending | — | — | — | Read T17 |
| T18 | Final audit and application link | T15–T17 | pending | — | — | — | Read T18 |

## Gate 2 final review - 2026-12-29

**PASS** for T10 code commit `f863302`. The independent read-only reviewer reran the Windows 11 / CPython 3.13.6 CPU suite (96/96) and `scripts/demo_t10.py` (exit 0, all 10 checks true). Reported evidence matched: exact hit, approved semantic hit, protected-role miss, user/version isolation, full/compressed 721/292 tokens, and one provider call for 20 concurrent identical requests. Reviewer found no gate-blocking cache, source invalidation, compression, protected-fact or evaluation-integrity issue. Windows CI run 52592928738 passed for the same implementation commit. Model quality and compression quality remain limited to curated synthetic Cedar observations; no held-out estimate is claimed. Stop before T11.




## Gate 1 repair checkpoint - 2026-12-29

The owner identified three blocked findings: mutable source reuse, follower expiry and corrupt cache fallback. Regression tests reproduced all three before repairs. Windows CPython 3.13.6: `python -m unittest discover -s tests -p test_cache.py -v` passed 14/14, `python -m unittest discover -s tests -p test_coalescing.py -v` passed 11/11, and the full CPU suite passed 33/33. The synthetic 20-request demonstration repeated three times per mode: exact 1 call, off 20 calls, zero failed responses; see `project/gate1-repair-demo.json`. Repair `6528a9c` was pushed and the remote tip verified; Windows CI run 52524155996 failed 1/33: timeout-recovery retry returned 504 rather than 200 in `test_provider_timeout_releases_followers`; the cause is unconfirmed. A subsequent same-session read-only self-review reproduced an expired cache hit when the clock crosses the TTL while `_encode_record` runs after the expiry check. Gate 1 remains blocked and an independent review is still pending. Do not start T06 until Gate 1 passes.

## Gate 1 expiry and timeout checkpoint - 2026-12-29

The TTL-boundary regression failed before repair and passes after it. A controlled local test showed a 60 ms cache write exceeding a 30 ms deadline could return 504 and still populate the cache; the new deadline check prevents that reproduction. CI runs 52524155996 and 52524644218 both failed the timeout-recovery retry (504 instead of 200). The hosted cause remains unconfirmed. The test-only budget and provider delay were scaled together from 30/200 ms to 300/2000 ms, preserving their ratio and all timeout/retry assertions. On Windows CPython 3.13.6, focused cache 16/16, coalescing 13/13, full CPU 37/37 passed. Fixture demo: 1 vs 20 calls in each of three bursts, zero failures; see `project/gate1-expiry-demo.json`. Sync, CI and independent Gate 1 review remain pending.

## Independent Gate 1 review - 2026-12-29

**Blocked.** A separate read-only reviewer inspected `ca89eab` and ran the CPU suite 37/37; Windows CI run 52525692373 passed. Three high-severity findings were reproduced: (1) changing source during final `is_current` validation returns the old exact answer; the coalesced follower path has the same ordering; (2) a slow commit exposes a post-deadline row to a concurrent reader, whose reuse update prevents the writer's conditional cleanup; (3) synchronous SQLite reads block the asyncio event loop, so a 300 ms read delayed a 20 ms heartbeat about 313 ms despite a 50 ms configured timeout. The review used temporary databases. Next: write regressions, repair the races and event-loop blocking, rerun the CPU suite and CI, then obtain another independent review. Do not start T06.

## Gate 1 concurrency repair checkpoint - 2026-12-29

Three independent-review findings reproduced as failing tests, then passed after repair: live source changes during final cache validation, post-deadline commit visibility to a concurrent reader, and SQLite lock contention blocking the event loop. Windows CPython 3.13.6: `python -m unittest discover -s tests -p test_gate1_races.py -v` passed 5/5; full CPU suite passed 42/42. Fixture demo repeated three times per mode: 20 requests produced 1 exact vs 20 off provider calls, zero errors; raw `project/gate1-concurrency-demo.json`. Cache I/O now runs on workers; a separate SQLite guard coordinates API readers and writers across processes. Direct SQL access bypassing the guard is unsupported. Sync, CI and a fresh independent review are pending. T06 remains blocked.

## Fresh independent Gate 1 review - 2026-12-29

**Blocked.** Separate read-only review of `b80731a` passed focused races 5/5 and CPU 42/42 on Windows CPython 3.13.6. The prior source-during-validation, delayed-commit and event-loop tests passed. The reviewer and implementer reproduced stale exact replays when expiry or scope clear occurs during the final source fingerprint after `is_current` succeeds: both returned 200/exact; clear deleted one entry and advanced generation. The analogous follower ordering is an untested risk. Windows CI run 52527366257 failed 6/42 concurrent tests: three expected follower reason codes but saw exact_miss, two observed status order [503, 200] rather than [200, 503], and the follower source-change test observed 503 where 200 was expected. The exact CI cause is not established; investigate scheduling and synchronization, without weakening assertions. Next: add final-fingerprint expiry and clear regressions, including follower cases; repair, rerun focused and full checks and CI, then request another independent review. Do not start T06.

## Gate 1 final authorization checkpoint - 2026-12-29

Expiry during final source fingerprint reproduced before the fix. Source, generation and expiry are now checked in one publication-guarded operation; overlapping clears wait until that operation completes, and inference is outside the guard. Exact and follower regressions cover expiry and concurrent clear. Six prior hosted CI failures had assumed a fixed leader/follower order from concurrent scheduling; the affected tests now wait explicitly for a leader and joined follower while keeping status and reason assertions. The hosted cause is not confirmed until CI reruns. Windows CPython 3.13.6: focused races 9/9, coalescing 13/13 in each of three repeats, CPU 46/46. Synthetic demo: three 20-request bursts per mode, exact 1 vs off 20 calls, zero failures; see `project/gate1-authorization-demo.json`. Sync, CI and independent Gate 1 review remain pending. Do not start T06.

## Independent Gate 1 review - final authorization - 2026-12-29

**PASS** for `f3504cf`. A separate reviewer reproduced no correctness defects in the reviewed paths, passed focused races 9/9 and CPU 46/46, and independently verified Windows CI run 52529227557 succeeded for the same commit. The prior six hosted failures were addressed with explicit leader/follower synchronization and all assertions retained. Two other concurrency tests still use timing or polling; a scheduling failure remains an unobserved, non-blocking risk. The owner requested stopping before T06 until this gate passed; T06 has not been started.

## T11 local verification - 2026-12-30

Implemented a standard-library SQLite replay simulator for FIFO, LRU, LFU and utility per byte; production eviction behavior is unchanged. The same 60-request trace (SHA-256 `80065c3f415c66ceebe8363ed693e7a288c1cb469c7a46914cb2783910d4546f`) ran across 12/24/48 kB serialized-payload budgets. Win11 / CPython 3.13.6 / SQLite 3.50.4: focused 6/6, full CPU 102/102 and `pip check` clean. Three direct pinned LocalLlamaProvider timings per item followed one warm-up, all with complete `stop` finishes. The maximum payload stayed within each hard cap, expired entries were removed before lookup and oversized entries were skipped when they did not fit. Utility per byte avoided the most measured provider time at 24 kB (28.27 s); LFU led at 48 kB (28.37 s); policies tied at 12 kB because only one normal entry fit. These are deterministic replay estimates, not a workload generalization claim. Timings exclude ASGI/retrieval/cache operations and come from one CPU machine. Commit `86b1b17` was pushed to `main`; Windows CI 52782239887 passed and the remote SHA matched.

## T12 local verification - 2026-12-30

Implemented optional FAISS 1.16.1 CPU HNSW with revision-filtered insert/query, delete-by-rebuild, compatibility-checked persistence and deterministic row IDs. Current compatible loads retain the serialized graph; stale-source loads rebuild only retained rows. The first benchmark exposed that the initial load path rebuilt the graph and compared results at different `efSearch` settings; both were corrected, and all six final save/reload parity flags are true. Windows 11 / CPython 3.13.6 / NumPy 2.6.0: focused HNSW 4/4, CPU 106/106, `pip check` clean. Six datasets (1k/10k vectors, three seeds each) have reproducible results, exact top-5 oracle cross-checks and deletion-after-reload checks. At 1k, exact search beat HNSW at all measured breadths. At 10k, HNSW was faster only below 0.87 recall; at 0.975 recall its mean P95 was 2.025 ms versus 1.025 ms exact. Mean build time was 92 ms/7.34 s for 1k/10k; serialized indexes 1.81/18.08 MB. All timings are one-machine synthetic random-vector measurements. Initial CI run 52787710101 failed before jobs due to the unquoted `:all:` pip option; after quoting the YAML command, both jobs passed in run 52788169703 on `a054b48`. Remote tip matched. Keep HNSW experimental.
