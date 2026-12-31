# AETHER  /  Agent runbook
Aranya · Implementation prompts for a lower-cost model · Codex review checkpoints

## Start here

Use [IMPLEMENTATION.md](IMPLEMENTATION.md) for sprint priorities and library choices. Read the current phase only. Ticket acceptance checks below remain mandatory for verification.

Put this runbook and AETHER-Spec.md in the project folder. Paste the following message into the implementing model. If it cannot access files, provide only the named sections and the current task. All work starts unverified.

> Work on AETHER as a single-task implementer. Start with T01 only. Read the operating rules in AETHER-Runbook.md and S1–S3 of AETHER-Spec.md. Treat those documents as the approved product decisions. Inspect the existing workspace before changing it. Preserve unrelated work. Complete the task and its checks, write the handover and stop. Do not implement T02 or publish anything. If this environment differs from my Dell G15, distinguish local observations from checks still required on the laptop.

## Operating rules for every task

- Use the ticket, referenced spec sections, previous handover and directly affected interfaces. Inspect the relevant diff before editing. Avoid repository-wide reads. Do not replace the architecture or introduce a paid dependency.
- First state the expected behaviour and smallest failing example. Add the test, implement the narrow change, run focused checks and then affected integration checks. Keep each ticket independently reversible. Include tests in every ticket's allowed scope.
- Aim for 3,000–6,000 input tokens and a handover under 250 words per ordinary task. These are planning targets. Split an oversized task at a tested interface. After two failed repair attempts, save the failure, smallest reproduction and likely cause. Continue only independent work.
- No training, cloud spend, public deployment, publishing, account changes or destructive cleanup. Keep native components optional. Never fabricate hardware, test results, benchmark numbers or completed tasks. Mark unavailable checks as unrun.
- Update project/STATUS.md and project/HANDOFF.md after each ticket. Record consequential changes in project/DECISIONS.md. Preserve the previous accepted checkpoint. If the model lacks file access, return the proposed changes and explicit unrun checks to the operator.
- A task is accepted only when its stated checks have evidence. A skipped optional experiment may be deferred with a reason. A failed requirement may not be marked complete.

**Reusable next-task prompt**

> Execute only the first unblocked unfinished ticket in the current milestone. Read the operating rules, its referenced spec sections, the latest handover and interfaces it touches. Name the ticket before editing. Implement its deliverable and show evidence for each acceptance check. Keep the public contract stable. Record any missing evidence and the next ticket. Stop at the review gate.

## Phase 1 · Get a working link early

### T01 · Foundation and hardware inventory
Read S1–S3. Own project, docs, package metadata and the test harness. Create the minimal CPU package, development guide, test runner, CI baseline and project records. Check the actual Windows or WSL2 environment, Python, RAM, disk, detected GPU, available VRAM and optional GPU runtime. Do not install drivers or assume 8 GB. Record unknowns. Choose one supported CPU environment first.

**Accept** when a fresh environment can import the package offline after installation, an actual smoke test runs and importing does not initialise a GPU or download weights.

### T02 · Cedar and the provider boundary
Depends on T01. Read S1, S2, S3 and S6. Own demo fixtures, core and providers. Author the versioned handbook, gold questions and expected evidence IDs. Separate held-out families. Implement a deterministic fixture provider with a call counter, controllable delay, timeout and incomplete-response modes. Label its output as synthetic.

**Accept** when student and staff answers differ, v2 changes the student limit, all evidence references resolve, and repeated fixture runs produce identical records apart from IDs and timing.

### T03 · Gateway
Depends on T02. Read S3. Own gateway and client integration tests. Implement only the declared subset with caching disabled. Add bounded requests and safe error mapping. Document supported parameters and defaults.

**Accept** when a pinned client completes a request, disabled mode calls the provider twice for two requests, and bad credentials, unknown options, streaming, timeout and overload yield the documented outcomes.

### T04 · Days 4–5 · Exact cache and invalidation
Depends on T03. Read S3–S4. Own cache and gateway integration. Build the SQLite store, exact fingerprint, partitioning, expiry and generation-based clear. Use a controllable clock. Include a delayed write across a clear.

**Accept** when identical eligible requests call the provider once, each changed scope or option misses, expiry works at the boundary, stale writes cannot repopulate the cache and failed responses never become hits.

### T05 · Days 6–7 · Coalescing and first demonstration
Depends on T04. Read S4 and S6. Own coordination and first replay. Exercise 20 simultaneous identical eligible requests against a delayed fixture. Test a cancelled follower, leader failure, different scopes, retries and a cleared generation. Record an exact-hit demonstration and provider-call chart.

**Accept** when the successful burst calls upstream once, all waiters terminate, the pending table empties and the next retry works. Include a no-cache control. The demo must disclose fixture use.

**Codex gate 1** — Review request isolation, key completeness, stale writes, cancellation and test fidelity. Resolve critical issues before semantic caching.

## Phase 2 · Make the project useful

### T06 · Real local inference
Depends on T03. Read S2, S3 and S6. Own the local provider and setup guide. Choose one small locally runnable quantised instruction model after checking memory, availability and licence. Record revision, template and tokenizer. Keep inference local. Run one question with full evidence and one unanswerable case. Report peak memory and answer quality honestly.

**Accept** when the provider returns actual text with measured token counts and a missing model gives an actionable readiness error. A fixture-only run cannot close this ticket.

### T07 · CPU search oracle
Depends on T04. Read S4–S5 retrieval. Own retrieval and encoder adapter. Implement exhaustive cosine ranking and stable IDs. Pin a sentence encoder. Isolate partitions before ranking. Keep a tiny hand-calculated vector fixture plus a real embedding experiment.

**Accept** when identical, orthogonal and opposite vectors score 1, 0 and −1 within tolerance. Cover ties, invalid vectors, small partitions, stale rows and embedding revision changes.

### T08 · Days 10–11 · Verified reuse
Depends on T05 and T07. Read S4, S5 verification and S6. Own verification and gateway integration. Implement protected-fact checks first, then pretrained pair verification and abstention. Select thresholds on development families and freeze them. Store only original generations. Include a reason for every refusal.

**Accept** when the mandatory negative suite passes even with inflated similarity, at least one reviewed true paraphrase works in development, ambiguous pairs abstain and unavailable verification defaults to a miss. Never force a positive by relaxing a mandatory rule.

### T09 · Days 12–13 · Compression
Depends on T06 and T07. Read S5 compression. Own compression. Start with a reliable passage splitter, evidence map, full-context and head baselines. Use library BM25 scoring and diversity selection under the S5 evidence and budget rules. Include a rule whose exception is in a later paragraph.

**Accept** when instructions and question remain unchanged, retained passages preserve order, linked exceptions survive, final token accounting includes overhead and impossible budgets fail explicitly. Compare actual full and compressed answers on the same examples.

### T10 · End-to-end application demo
Depends on T05, T08 and T09. Read S1 and S6. Connect the local model, cache and compressor. Capture each step of the demo with timing, actual provider calls and reason codes. Show what happens when compression is disabled. Link a short project overview to the replay and exact reproduction notes.

**Accept** when another person can follow the documented steps and see the same decisions with pinned fixtures. Keep real-model observations separate. This is the first target for an internship application link.

**Codex gate 2** — Inspect wrong-answer reuse, protected facts, evaluation leakage, compression fidelity and real versus synthetic output. Freeze the CPU baseline.

## Phase 3 · Systems experiments

### T11 · Eviction study
Depends on T05. Read S5 eviction and S6. Own cache policies and trace replay. Compare FIFO, LRU, LFU and utility per byte at three capacities. Include a hand-worked sequence with a rare expensive answer, frequent cheap answer and oversized item.

**Accept** when the byte limit always holds, no future observations influence decisions, tie-breaking is deterministic and the report shows both hits and generation time avoided.

### T12 · Days 16–17 · Library HNSW comparison
Depends on T07. Read S5 HNSW. Use an optional prebuilt index and its existing bindings. Record seed, thread count and revision. Test insert, query, deletion or filtered rebuild, and persistence. Compare recall, build time, memory and P95 search latency across search breadths. Keep this off the default path if parity or portability is incomplete.

**Accept** when repeated seeds reproduce the index, deleted items stay absent after reload, incompatible files fail clearly and a recall-versus-latency table uses the CPU oracle.

### T13 · Days 18–19 · GPU similarity benchmark
Depends on T07. Read S5 GPU similarity. Benchmark prebuilt PyTorch GPU matrix multiplication against NumPy for batched cosine similarity only. Compare batches of 1, 8 and 32 with 1k and 10k vectors. Include dimensions 127, 384 and 385. Warm up, synchronise and measure at least 30 repetitions per feasible cell. Bound memory ahead of allocation.

**Accept** when CPU parity and awkward shapes pass and the chart separates resident and transfer-inclusive measurements. If the GPU is unavailable, record the missing evidence and keep CPU installation working. Report a GPU loss if that is the result.

### T14 · Days 20–21 · Local distributed cache
Depends on T05 and T07. Read S5 distributed experiment. Own experiments/cluster. Configure and test a packaged hash ring first, then three workers, version checks and one replica. Use fixture inference. Exercise a worker stopping mid-write and returning with stale data.

**Accept** when stale reads are rejected, an unavailable replica results in a safe miss or confirmed fresh answer, and remapping fraction and recovery duration are measured. Label as single-machine simulation.

**Codex gate 3** — Review numerical parity, evaluation fairness, stale replicas and clean CPU installation. Defer broken optional experiments. Preserve the last working demo.

## Phase 4 · Evidence and open-source release

### T15 · Days 22–23 · Evaluation
Depends on T10. Read S6. Own benchmarks and results. Freeze the run manifest before opening the held-out split. Run the six configurations, produce paired comparisons, count errors and analyse the worst three mistakes. If compute is tight, reduce the matched sample for every configuration and disclose it. Never tune on the final split.

**Accept** when all report numbers trace to raw observations, zero denominators display as undefined, failures remain visible and independent examples are distinguished from repetitions.

### T16 · Days 24–25 · Interactive public replay
Depends on T15. Read S1 and S7. Own demo. Create a static interactive walkthrough with selectable requests, original and retained text, decision reasons, upstream calls, quality and timing. Include a comparison toggle, accessible labels, keyboard navigation, mobile layout and links to evidence. Avoid a live public inference backend.

**Accept** when all scenarios work without credentials or a local inference server, every panel labels replay data, and exported assets contain only approved examples. Test on desktop and narrow mobile widths.

### T17 · Python package and contributor experience
Depends on T10. Read S3 and S7. Own packaging, SDK, CI and docs. Expose local service start, client configuration, clear and diagnostic operations. Build a wheel and source distribution. Test the wheel from outside the repository. Verify optional dependencies are absent from the base install. Check name availability before proposing a distribution name.

**Accept** when a clean CPU install runs the offline walkthrough, malformed input is documented and source and wheel contents match the release checklist. Prepare release artifacts locally only.

### T18 · Days 27–28 · Final audit and application link
Depends on T15–T17. Read S7. Resolve release blockers, prepare the README, contribution guide, benchmark report, 60–90 second recording outline, release notes and a one-paragraph application description. List deferred experiments and every unverified environment. Prepare the publication order for the owner, covering repository, demo, package registry and final link checks.

**Accept** when the reviewer can trace every claim, reproduce one CPU demonstration and identify exactly what Aranya implemented and evaluated. Do not invent URLs, achievements or publication status.

## Codex review prompt for each gate

> Review only the current milestone diff, its tests and the named acceptance criteria. Work read-only. Start with the most consequential reproducible defect. For each finding give severity, file and location, failing scenario, observed evidence, expected behaviour and the smallest regression test. Separate untested risk from confirmed failure. Report checks actually run and any checks unavailable. End with pass, conditional pass or blocked, plus the next smallest repair ticket. Do not rewrite working modules or launch an unrelated repository audit.

## Recovery and handover

**Status ledger** — Create one row per T01–T18 with state, owner, dependency, checkpoint, evidence path, blocker and next action. Start all rows pending. Use active, blocked, verified or deferred thereafter. Mark deferred features explicitly in public docs.

**Handover fields** — Ticket and checkpoint, files changed, decisions and rationale, exact checks attempted, pass/fail/skip counts, evidence paths, unresolved risks, next action and smallest required reading list. Record the last known working state before switching models.

**Repair prompt**

> Reproduce only the highest-priority confirmed failure in the handover. Add a regression test that demonstrates it. Fix the smallest responsible area without changing the public contract. Rerun the regression and affected checks. If reproduction fails, explain the discrepancy and stop before speculative edits. Update the evidence and handover.

**Resume after context loss**

> Read project/STATUS.md, project/HANDOFF.md and the current ticket. Compare the actual workspace changes with the last recorded checkpoint. Preserve unrelated edits. Re-run the smallest relevant check before trusting a claimed pass. Resume the first incomplete acceptance criterion. Do not restart completed tasks.

**Final Codex audit**

> Review the release candidate in four bounded passes. First check identity, expiry and invalidation. Then check semantic mistakes and compression losses. Then validate benchmark denominators, splits and chart provenance. Finally inspect the clean install, public demo and package contents. Save findings after each pass. Prioritise release blockers and evidence gaps. Do not publish, edit implementation or declare unrun checks successful.

## If the calendar slips

Protect T01-T10 and T15-T18. Defer optional experiments with reasons at gate 3 if necessary. Keep partial results separate and reserve time for independent reproduction. Continue unfinished validation after the sprint.

Before applying, explain aloud why the staff question misses, when a GPU loses to a CPU, how a stale write is prevented, and where compression loses evidence. Include a measured failure alongside the best result.
