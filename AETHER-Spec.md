# AETHER  /  Product and engineering specification
Aranya Sinha · Proposed 0.1 · 24-hour sprint target, validation may continue · Target incremental spend ₹0

**Core question.** Which documentation questions can safely use a saved answer, and when inference is needed, how many input tokens can we save without returning an answer to the wrong question?

## S1 · Product and demo

Build Python middleware and an HTTP gateway for developers answering questions about versioned documentation. Its central decision is whether a request can use a valid saved answer or must go to inference. Start with a fictional campus computing service called Cedar. Write the short handbook yourself so every fact, exception and version is auditable. Use English, single-turn questions and public demo content. AETHER is a working name. Check package and repository names before release.

**The first 60 seconds of the demo**

| Action | Expected observation |
|---|---|
| Load handbook v1. Students may reserve a GPU for 2 hours, staff for 6. | Cold cache and visible source |
| Ask “How long can a student reserve a GPU?” | Miss, source passage, model call and measured input tokens |
| Repeat verbatim | Exact hit and unchanged upstream call count |
| Ask “What is the GPU booking time limit for students?” | Candidate and verification decision. A conservative miss is valid. |
| Change students to staff | Refuse reuse even if similarity is high. Show which constraint changed. |
| Switch to v2, where students get 3 hours. Repeat the first question. | Miss in the new document version |
| Open the compression view | Highlight retained evidence and show actual before/after tokens and answers |

Provide a sample integration, readable failure messages, an opt-out and a way to clear a namespace. The gateway supports local inference and an owner-selected hosted provider. Hosted-provider requests currently bypass answer reuse and compression until provider identity and exact tokenizer accounting are established; provider access may incur charges. The public site replays measured, sanitised traces and does not run live inference. Label replay and live modes continuously. No user accounts, training, general chat memory or production availability promise.

**Release boundary.** Ship the CPU gateway, exact and verified semantic caching, extractive compression, tests, evidence report, Python package and demo first. Library-backed HNSW, GPU similarity and three-node routing are separately testable components. Keep unfinished components off the default path. Do not sacrifice evidence collection to complete an extension.

## S2 · Components and ownership

| Repository area | Responsibility and boundary |
|---|---|
| src/aether/gateway | Request parsing, scope resolution, limits, response mapping |
| src/aether/core | Shared request, decision, cache entry and trace definitions. No model loading. |
| src/aether/providers | Deterministic fixture provider, local llama.cpp adapter, tokenizer and pinned pretrained model adapters |
| src/aether/cache | Scoped key construction, SQLite store, expiry, invalidation, single-flight coordination and eviction |
| src/aether/retrieval | CPU exhaustive reference, candidate IDs and optional HNSW adapter |
| src/aether/verification | Protected facts, verification scores, thresholds and refusal reasons |
| src/aether/compression | Passage boundaries, ranking, budget selection, provenance |
| benchmarks/backends | Optional library-backed HNSW and GPU similarity comparisons |
| experiments/cluster | Three local cache workers and coordinator, independent of model serving |
| tests and benchmarks | Unit, integration, adversarial and replay suites, manifests and raw results |
| demo, docs and project | Static replay site, guides, decision records, progress and handover |

Use Python, FastAPI, SQLite and NumPy for the CPU path. Pick one pinned pretrained sentence encoder and one pretrained pair verifier. Record model revision, dimension, maximum length, tokenizer, score meaning and licence. Reject truncated comparisons. Start with a small quantised local instruction model. Use a fixture provider for offline CI. Make approximate search, GPU, demo and model dependencies optional. Prefer one serving process initially. Use a bounded worker queue for blocking inference.

**Request order.** Validate and resolve trusted scope. Decide eligibility. Try exact lookup. On an eligible miss, coalesce identical work within the same scope and recheck after taking ownership. Search the original question within the matching partition. Revalidate candidates against authoritative rows. If verification fails, select context only when explicitly enabled. Generate, validate completion and atomically store the result with its original evidence. Return the response, then release waiters on every exit. Never turn a reused answer into a new semantic anchor.

## S3 · Public contract

Support a documented subset of OpenAI-style chat completions. Confirm compatibility against a pinned client in integration tests before advertising it.

| Operation | Contract |
|---|---|
| POST /v1/chat/completions | Require a configured model and one final text user message. Allow one preceding system message. Support temperature, max_tokens and non-streaming mode. Document defaults. Accept documentation as a server-resolved corpus and version via the optional X-Aether-Corpus header. Unknown versions fail explicitly. |
| Response | Return a fresh request ID, object type, creation time, model, one assistant choice, finish reason and documented usage semantics. Carry the original completion's usage separately from actual upstream usage on replay. Never bill a hit as new inference. |
| Diagnostics | X-Aether-Cache reports exact, semantic, miss or bypass. X-Aether-Request-Id links to a local trace. X-Aether-Reason uses a stable category. No raw prompts or other users’ candidate IDs in headers. |
| X-Aether-Mode | off disables lookup, writes, compression and coalescing. exact enables deterministic exact reuse. verified opts into semantic checks for approved corpora. Compression is a separate opt-in. Default to exact for eligible requests. |
| GET /health and GET /ready | Separate process liveness from configured provider readiness. Report unavailable optional features separately. |
| DELETE /admin/cache | Local authenticated administrator only. Invalidate the resolved scope, advance its generation and report affected count. No arbitrary namespace input. |

Reject malformed requests with 400, invalid credentials with 401, unknown corpus with 404, oversized bodies with 413, unsupported features with 422, saturation with 429, unavailable provider with 503 and timeouts with 504. Include a stable error category, safe explanation and request ID. Reject streams, tools, images, unknown generation options and multi-turn input explicitly in 0.1. Bind locally by default. Resolve identity from server configuration or mapped credentials. Never trust a client-supplied tenant name.

**Records.** Each entry needs a unique ID, trusted user and tenant scope, invalidation generation, full exact fingerprint, partition fingerprint, original question, response, model and document revisions, evidence IDs, creation and expiry times, byte cost, generation duration and reuse counters. Keep prompts local and retention bounded. Operational traces contain only request ID, run ID, decision, reason, stage durations, candidate scores, token counts and provider-call count. Export only curated demo data.

## S4 · Correctness policy

1. Partition by tenant, user, generation, exact system instructions, source content digest and version, model revision, resolved generation settings, cache policy, compression settings, tokenizer and retrieval model revisions. Include the original ordered messages in the exact key. Preserve punctuation, case, whitespace and numbers. Use a standard digest over an unambiguous serialization. Semantic matching may vary only the final question.
2. Permit reuse only for opted-in deterministic settings and approved static content. Bypass personal, time-sensitive, high-stakes, stochastic or out-of-domain requests. On ambiguity, skip reuse. Store only successful complete responses. Keep truncated completions, errors and stale in-flight writes out. Set a short configurable TTL, such as 15 minutes, with no renewal on hits.
3. Use the store as authority. Missing vectors can cause misses. Stale vectors must never authorise a hit. Recheck generation and expiry on reads and writes, including after slow verification. Invalidation must prevent old work from repopulating the new generation. Avoid sharing waiters across generations.
4. Use a single leader per eligible exact fingerprint. Followers have bounded waits. Cancellation, timeout and failure must clear the pending record. Count followers separately from hits. A cache outage falls back to uncached inference. A verifier outage disables semantic hits. A tokenizer failure keeps the original context if it fits, otherwise reject explicitly.
5. Cover these mandatory misses with deterministic tests. Change role, number, unit, date, currency, named entity, quoted identifier, negation, comparison direction, instruction, model revision, user, corpus version and expiry one at a time. Include a same-scope positive control. Run at least one test with a deliberately overconfident similarity score.

## S5 · Algorithms and experiments

**Retrieval.** Use NumPy for normalisation, matrix multiplication and stable ordering. L2-normalise finite nonzero vectors. The dot product of normalised vectors gives cosine similarity. Reject dimension mismatches, nonfinite values and zero norms. Rank by decreasing score then stable ID. Begin with exhaustive search and five candidates or fewer if the partition is smaller. Use the same vectors for all comparisons.

**Verification.** First compare protected facts in the question, including role, quantities, units, names, negation and relation direction. Treat uncertain extraction as a refusal on risky pairs. Require an adequate cosine score and a pretrained verifier with documented equivalence semantics. For entailment models require support in both directions and reject contradiction. Do not interpret relevance alone as equivalence. Reject conflicting plausible candidates. Use stricter thresholds for ambiguous queries, or abstain. Select thresholds on development data only, freeze them and record why each candidate failed. No model training. Disable semantic reuse outside evaluated categories.

**Compression.** Split only the designated reference document into stable passage IDs. Preserve the system instructions, question, necessary headings, exceptions and dependent passages. Count tokens with the generation tokenizer including template overhead and output reserve. Use a BM25 library for lexical relevance and combine with normalised embedding similarity. Start with equal weights. Use a library diversity selector where compatible, or NumPy operations to subtract a redundancy penalty based on maximum similarity to retained text. Apply the token budget to evidence groups. Keep linked rules and exceptions together. Restore original order and recount the final prompt. If evidence is uncertain or the compressed prompt is longer, use the original when it fits. Otherwise return a clear context-limit error. Never silently truncate. Compare full context, head truncation, BM25 and diversity-aware selection.

**Eviction.** Start with a fixed byte budget and use library policies or SQLite ordering for FIFO, LRU and LFU with deterministic ties. Expire stale rows first. Use a SQL expression or vectorised arithmetic to compare with a proposed utility per byte equal to estimated reuse probability times measured cold generation time times a freshness factor, divided by stored bytes. Estimate reuse from prior requests only, for example a rolling frequency with smoothing. Use exponential decay with a half-life chosen on development traces. Evict the smallest utility first. Include response, vector and metadata sizes consistently. Separate index memory from entry accounting. Skip oversized entries. Compare against LRU on identical traces. Do not claim novelty without a literature review.

**HNSW.** Use a packaged HNSW backend with reproducible builds, stable external IDs and save/load. Keep authoritative deletion and revision checks outside the index. Rebuild from valid rows if the backend lacks deletion. Compare against exhaustive top-k at 1k and 10k vectors, then 100k only with measured headroom. Sweep search breadth. Keep exhaustive search as the fallback.

**GPU similarity.** Use PyTorch matrix multiplication for batched FP32 cosine similarity on normalised vectors. Keep top-k selection common across comparisons. Compare NumPy CPU and PyTorch GPU with the same inputs. Test odd dimensions and uneven batch sizes. Check results against a high-precision CPU oracle within a declared absolute tolerance, initially 0.0001. Report resident-device timing and end-to-end timing including transfers and synchronisation separately. Use prebuilt packages. No kernel development or compilation.

**Distributed experiment.** Use one coordinator and three local processes with a library-provided consistent hash ring and virtual nodes. Use standard multiprocessing and IPC. Route by partition so semantic neighbours stay together. Replicate to the next distinct worker. Keep current generation and committed versions at the coordinator. Serve only confirmed current replicas. When uncertain, miss. Test a lost acknowledgement, worker loss, stale rejoin and ring changes. Measure remapping, replication overhead, recovery time and load skew. Document the coordinator as a single point of failure and the hot-partition limitation. No multi-host claims.

## S6 · Evidence plan

**Data.** Write at least 20 Cedar rules with two versions and gold passage IDs. For each rule author a direct question, paraphrase, near-miss and exception. Split by rule family before choosing thresholds. Keep an untouched test set. Expand with independently reviewed answer-reuse pairs. A duplicate-question label is only a proxy. Label whether the specific stored answer still answers the new question under the same context. Keep ambiguous cases separate. Optional external candidates include PAWS for word-order changes and SQuAD for evidence retention. Verify redistribution terms before inclusion. Keep external downloads outside default CI.

**Comparison.** Replay the same ordered trace against no optimisation, exact only, cosine only in offline evaluation, verified caching only, compression only and both together. Hold provider, request sequence, model settings and input data constant. Include mostly unique, paraphrase-heavy, repeated exact, skewed popularity and changing-version traffic. Run cold and warm separately. Clear state between configurations. Run at least three measured repeats per configuration after warm-up. Use a cheap fixture for concurrency and real local inference for quality and latency claims. Separate these charts.

| Measure | Definition and interpretation |
|---|---|
| Wrong reuse | Incorrect semantic hits divided by all reviewed semantic hits. Zero hits means undefined. Report raw counts and a 95% interval alongside coverage. |
| Useful coverage | Correct semantic hits divided by all eligible requests with a reusable answer already present. Include conservative misses. |
| Call avoidance | One minus actual upstream calls divided by calls in the unoptimised matched trace. Break down exact, semantic and coalesced savings. |
| Compression | One minus total compressed prompt tokens divided by original prompt tokens on matched generated requests. Report cache savings separately. |
| Answer quality | Paired exact match or token F1 against gold answers plus a manual check of exceptions, negation and evidence retention. Compare with full context. |
| Latency | Client wall-clock P50 and P95 by path, throughput, sample count, errors and peak RAM/VRAM. Include verification overhead on misses. |
| Recall at k | Mean fraction of exhaustive top-k IDs recovered, using the same valid candidate count and tie convention. |

**Interpretation.** Aim for under 1% wrong reuse, 40% fewer input tokens with at most 3 percentage points of quality loss, and 95% recall at 10. These are hypotheses. Even 0 errors in 50 accepted pairs is too little evidence for a sub-1% claim. With zero errors, the approximate one-sided 95% upper bound is 3 divided by independent observations. Do not count repeated replays as independent. Report misses and failures. Keep verified mode off the default path if evidence is weak.

**Reproducibility.** Save commit, data split digest, seeds, model IDs and revisions, thresholds, configuration, machine and operating system, power mode, driver and runtime versions, batch sizes, warm-ups, repetitions and raw observations. Every headline number links to its run. Record time saved in seconds and tokens avoided. Currency estimates require an explicit hypothetical tariff. Never present them as actual spending.

## S7 · Publication criteria

A clean CPU environment can install the built wheel and run the offline demo without CUDA, model downloads or credentials. A separate local guide covers real inference. The README opens with the question, a short replay, one measured comparison, limitations and install path. Include an architecture diagram, reproducibility guide, support matrix, contribution guide, issue templates, licence choice, third-party notices, changelog and known limitations. Check distribution name ownership and package contents before preparing a release. Keep secrets, model weights, private traces and unlicensed data out of all artifacts. Publication and account changes remain separate owner actions.

**Critical release failures** include cross-user reuse, stale answers after invalidation, an unhandled mandatory near-miss, silent loss of protected instructions, a broken clean install or numbers without evidence. If a feature fails, disable it and document the reduced scope. Never silently weaken tests.
