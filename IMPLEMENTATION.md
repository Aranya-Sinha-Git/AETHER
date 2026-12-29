# AETHER implementation and testing plan

Updated 2026-12-29 · Start at **T01** · [Status](project/STATUS.md) · [Handover](project/HANDOFF.md)

The 24-hour target is a reproducible CPU demo through T10. Treat later work as stretch goals. The [spec](AETHER-Spec.md) defines behaviour, the [runbook](AETHER-Runbook.md) defines dependencies and full acceptance checks, and [D06](project/DECISIONS.md) records the owner's library-first decision. This plan does not authorise a batch, parallel edits, installations outside the project environment or publication.

## Working agreement

1. Follow [AGENTS.md](AGENTS.md). Check the ledger and workspace. Select the first unblocked ticket in the current phase unless explicitly assigned one. State the expected result, files and smallest failing example.
2. Write that example first. Use a positive control and a near-miss. Run the focused test, make the smallest change, then run affected integration checks. Run the full offline CPU suite at each gate.
3. Log commands, environment, pass/fail/skip counts, missing evidence and next action in the existing records. Keep the handover under 250 words. Leave unverified work open. Stop after one ticket unless assigned a batch.
4. Stop at T05, T10, T14 and T18 for the independent read-only review in the runbook. Reproduce findings with regression tests before repairs. Never advance past a critical unresolved issue.

## Phase 1 · Hours 0-6 · Prove exact reuse

| Window | Ticket and implementation | First checks |
|---|---|---|
| 0-1 | T01. Inspect Windows, Python, RAM, disk, GPU and tools. Choose one supported CPU environment. Set up pyproject.toml, src/aether, tests, .gitignore, development guide and CI. Preserve existing records. | Install in a fresh venv and import offline from outside the repository. Prove the smoke test runs without loading GPU libraries or fetching models. |
| 1-2 | T02. Author Cedar v1/v2 with at least 20 rules, gold passage IDs and four question types per rule. Split by family before tuning. Add a deterministic synthetic provider with counters and fault controls. | Verify all references, deterministic replay, student 2h vs staff 6h, student v2 3h, delayed, incomplete and timed-out responses. |
| 2-3 | T03. Use FastAPI, Pydantic and standard HTTP tooling for the S3 gateway. Keep caching off. | Test a pinned client, two requests yielding two calls, health vs readiness and every S3 error including overload. |
| 3-4 | T04. Use sqlite3, deterministic serialization and hashlib. Store exact keys, revision, expiry and generation. Inject a clock. | Two identical requests yield one call. Vary each scope field independently. Test expiry at the boundary, failed answers and a delayed write across clear. |
| 4-5 | T05. Use asyncio tasks, cancellation shielding and bounded waits for same-scope requests. Record a labelled fixture demo. | Compare 20 concurrent requests with coalescing on and off. Expect 1 vs 20 calls under sufficient capacity. Check leader failure, cancellation, timeout, clear, retry and zero pending tasks. |
| 5-6 | Gate 1 | Audit isolation, stale writes, cleanup and the no-cache control. |

**Proposed T01 commands** in Windows PowerShell, after choosing a compatible Python and defining a dev extra. Adapt and document the actual commands in the development guide. Use a new environment path if .venv already exists.

```powershell
python -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install ".[dev]"
& $python -m pytest tests/test_smoke.py -q
Push-Location $env:TEMP
try { & $python -I -c "import aether; print(aether.__file__)" } finally { Pop-Location }
& $python -m pytest -q
```

Check each exit code. Run the import under offline conditions. Add smoke assertions for unwanted network and GPU activity. Keep real-model and GPU checks separate from default pytest discovery.

## Phase 2 · Hours 6-14 · Prove safe semantic reuse

| Window | Ticket and implementation | First checks |
|---|---|---|
| 6-9 | T06 after T03. Use a supported llama.cpp runtime and its tokenizer. Pin a small licensed quantised model after checking memory. T07 after T04. Use a frozen sentence encoder and NumPy exhaustive cosine search within each partition. | T06 requires real output, token counts, peak memory, an unanswerable case and missing-model readiness error. T07 checks 1/0/-1 scores, ties, invalid vectors, small partitions, stale IDs, revision changes and real embeddings. |
| 9-12 | T08 after T05 and T07. Combine protected-fact checks with a pretrained pair verifier. Freeze thresholds on development families. T09 after T06 and T07. Use packaged BM25, embedding similarity and diversity selection over linked passage groups. | T08 must reject every S4 near-miss even at inflated similarity, abstain on ambiguity or outage and accept a reviewed paraphrase. T09 tests late exceptions, order, unchanged question and instructions, template overhead, impossible budgets and paired real answers. |
| 12-13 | T10. Integrate the S1 walkthrough and save reproducible commands and traces. | Replay student, exact repeat, paraphrase, staff and v2. Toggle compression. Compare calls, token counts, reasons and timings. Separate synthetic decisions from real observations. |
| 13-14 | Gate 2 | Independently reproduce the demo. Check leakage, unsafe hits and lost evidence. Freeze the CPU baseline. |

## Phase 3 · Hours 14-19 · Optional experiments

Use hours 14-18 only for experiments that fit. Reuse the frozen CPU baseline. Keep backends optional. Mark unfinished work deferred with the reason and remaining checks. At hour 18 reserve an hour for gate 3, including review of deferrals and the clean CPU install.

| Ticket | Reuse | Required evidence |
|---|---|---|
| T11 | SQLite ordering and expressions for FIFO, LRU, LFU and S5 utility per byte | Identical traces at three capacities, deterministic ties, no future information, hard byte cap, oversized items, hits and generation time avoided. |
| T12 | Prebuilt HNSW backend such as FAISS with supported bindings | Repeated seeds, filtered deletion or rebuild, save/reload, incompatible files, CPU recall@10, build time, memory and P95 across search breadths. |
| T13 | Prebuilt PyTorch GPU matrix multiplication | Compare with NumPy at batches 1/8/32, sizes 1k/10k and dimensions 127/384/385. Use S5 tolerance, warm-up, synchronisation and at least 30 measured repeats per feasible cell. Separate resident and transfer-inclusive time. |
| T14 | Packaged consistent hashing, multiprocessing and standard IPC | Simulate three local workers and one replica. Test lost acknowledgement, mid-write loss, stale return and ring changes. Measure remapping, recovery, load skew and replication overhead. |

## Phase 4 · Hours 19-24 · Evidence and release preparation

| Window | Ticket and implementation | Checks |
|---|---|---|
| 19-22 | T15. Freeze the manifest before opening held-out families. Replay baseline, exact, offline cosine-only, verified, compression and combined modes. | Match inputs across all six configurations and five S6 workloads. Separate cold and warm runs. Measure at least three repeats after warm-up. Preserve raw failures, review the worst three errors and report undefined ratios correctly. |
| 19-22 | T16 after T15. Use a static replay and existing chart tools. T17 after T10. Use standard Python build tools and the existing client. | Check keyboard, desktop, mobile, replay labels, privacy and offline playback. Build wheel and sdist. Install the wheel outside the checkout and reproduce the CPU walkthrough. |
| 22-24 | T18 after T15-T17. Prepare README, architecture, support matrix, notices, evidence, limitations, release notes and recording outline. Gate 4 follows. | Independently trace claims to raw data, reproduce one CPU run and check S7. Keep release artifacts local. |

Treat S6 targets as hypotheses. Report errors, coverage and confidence intervals together. Repeated runs do not increase the number of independent examples. If time expires, save the last working checkpoint and exact next test. Protect T01-T10 and T15-T18 before optional experiments.

## Choosing dependencies

Use the standard library first. Add a dependency only for the active ticket. Evaluate wheel availability, supported Python versions, licence, memory and offline behaviour before pinning. Suggested packages are candidates pending checks. Keep model, index, GPU and demo dependencies separate from the base install.

- Reuse existing inference, embedding, pair scoring, tokenization, ranking, indexing, concurrency, benchmarking and chart primitives. For example, evaluate sentence-transformers for model adapters and rank-bm25 for lexical scoring.
- Keep AETHER responsible for trusted scope, eligibility, freshness, cancellation semantics, protected facts, abstention, linked evidence, final budget checks, fixtures and matched evaluation. Libraries cannot decide which answer is safe to replay for Cedar.
- If a package lacks a required guarantee, document the gap and add the smallest adapter or defer an optional experiment. Never replace a missing backend with an unplanned engine rewrite or a synthetic performance claim.
