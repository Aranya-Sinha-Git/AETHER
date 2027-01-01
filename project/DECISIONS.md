# Decision log

| ID | Starting decision | Reason or constraint |
|---|---|---|
| D01 | Deliver a CPU-first local package with optional native experiments. | A broken GPU dependency must not block the demo. |
| D02 (superseded by D06) | Use frozen pretrained models and implement core algorithms in-house. | Focus on systems and measured correctness without training costs. |
| D03 (superseded by D06) | Limit custom CUDA to batched cosine similarity and benchmarking. | Owner selected option A. |
| D04 | Use a versioned handbook and a static public replay. | Provide reviewable ground truth and avoid recurring inference costs. |
| D05 | Use a lower-cost model per ticket and Codex at review gates. | Maintain continuity with small context windows. |

Append each material change with date, ticket, choice, reason, evidence, consequences and any superseded ID. Record proposed changes separately until accepted.

## D06 - 2026-12-29 - Planning, T01-T18

Owner requested removing unnecessary hand-built components. Supersedes D02 and D03. Keep pretrained models frozen and keep the batched cosine comparison. Adopt existing libraries and standard operations for generic algorithms, including HNSW and GPU computation. Drop the optional knapsack baseline. Retain AETHER-specific correctness rules, experiments and acceptance evidence. See IMPLEMENTATION.md and S5. This removes the need for C++ bindings and kernel development. Optional backend compatibility still needs testing. The 24-hour schedule is a target and does not waive review gates.

## D07 - 2026-12-29 - T01 CPU packaging

Use CPython 3.13 and stdlib unittest for the first CPU baseline; setuptools 78.1.0 built a wheel locally without network. The fresh environment installed that wheel offline. Source installation with build isolation could not fetch setuptools due to DNS restrictions. No GPU or model dependency is required. The distribution name is provisional; hosted CI remains unverified.

## D08 - 2026-12-29 - GitHub updates

The owner designated https://github.com/Aranya-Sinha-Git/AETHER for routine project updates. Follow AGENTS.md for first sync and verified ticket pushes. This permission excludes releases and deployments. The initial remote lookup failed DNS resolution and the workspace denied git init. Remote history is unknown.

## D09 - 2026-12-29 - T03 synthetic provider boundary

The gateway passes system text and generation settings to a typed provider. Cedar is a deterministic fixture, not a language model: it does not interpret instructions or sample, and counts whitespace-separated words as simulated tokens. It truncates at max_tokens and reports simulated usage, documented separately from real tokenizer counts. T06 must provide a real model and tokenizer. T03 leaves cache modes and administration to T04.

## D10 - 2026-12-29 - T04 exact reuse boundary

Only the built-in Cedar fixture, approved static source and temperature zero are eligible for exact reuse. Scope comes from server-mapped credentials; the SQLite generation and expiry are authoritative. Cache files contain the fixture question and response and must remain local. Expired rows are purged on operations and periodically while the ASGI service is running; stopped service storage and backups need separate management. Real providers require their own reviewed eligibility and revisions before reuse.

## D11 - 2026-12-29 - T05 shared work

Coalescing is restricted to eligible exact requests in the same trusted scope and generation. A shared task has a bounded provider lifetime; individual waiters are shielded and bounded. Followers recheck the scope generation after work and reject invalidated results. Mode off remains an uncoalesced control. The demonstration measures only deterministic fixture calls, not model inference.

## D12 - 2026-12-29 - Gate 1 source, expiry and corruption repairs

Fixture inference uses a per-request source snapshot and rechecks the live source before reuse and delivery; a changed source causes a miss or an explicit error during in-flight work. Coalesced followers validate generation, expiry and record contents against SQLite. Corrupt and legacy records are rejected; fresh inference is used. A canonical unkeyed checksum detects accidental record changes, not an adversary with local write access. SQLite and backups remain local and require appropriate access controls.

## D13 - 2026-12-29 - Gate 1 expiry and timeout follow-up

Revalidate exact hits and coalesced followers after potentially slow work. Give cache writes the originating request's monotonic deadline and discard writes observed late. The CI timeout-recovery test retains the same 20/3 delayed-provider-to-timeout ratio and all assertions while scaling its synthetic times 10x; a controlled slow-cache experiment established that 30 ms includes SQLite work, but did not identify the hosted-run cause. Independent Gate 1 review remains required.

## D14 - 2026-12-29 - Gate 1 publication and responsiveness

Use a separate SQLite guard file to serialize cache API readers and writers across processes until data commit and late-write cleanup finish. Direct SQL access bypasses this guard and is unsupported. Offload SQLite calls to worker threads and apply a request deadline; workers can outlive cancelled waiters briefly, so writes also check their deadline. Recheck fixture source after the final cache validation. This is a local coordination mechanism, not a multi-host claim. A fresh independent review remains required.

## D15 - 2026-12-29 - Guarded replay authorization

Combine the final source check with authoritative generation and expiry validation under the existing SQLite publication guard. The final clock check follows the source fingerprint; an overlapping scope clear waits, so a replay can linearize before that clear. Inference never runs under the guard. Tests synchronize leader and follower explicitly rather than assuming event-loop scheduling order. Hosted CI and independent review remain necessary.

## D16 - 2026-12-29 - Optional local inference

Keep `llama-cpp-python==0.3.38` and the Apache-2.0 Qwen2.5-1.5B Q4_K_M model optional so the fixture-only CPU install remains independent of model downloads and GPU libraries. Pin the GGUF repository revision and verify its SHA-256 outside the checkout. Use the model's built-in tokenizer and chat template for measured token counts. The 0.5B candidate failed the unanswerable demonstration by inventing facts; the 1.5B candidate answered the evidence-backed question and abstained on that near-miss, but two examples do not establish general quality. Inference uses CPU, returns no cache hits, and serializes native work; a timed-out waiter cannot release the model's call slot until its worker finishes.

## D17 - 2026-12-29 - CPU retrieval adapter

Use NumPy exhaustive cosine search with stable-ID ties and filter trusted partition, current source revision and embedding model revision before scoring. Keep the FastEmbed 0.10.0 sentence encoder and tokenizer optional; pin the Apache-2.0 MiniLM ONNX repository revision, verify downloaded files and keep weights outside Git. The adapter rejects inputs beyond the tokenizer's uncapped 256-token limit before inference. A real Cedar query ranked a staff-role near-miss above the student paraphrase, so cosine only nominates candidates; T08 protected-fact checks must prevent replay. The one-query result is not a quality or performance claim.

## D18 - 2026-12-29 - Conservative verified reuse

T08 uses protected-fact equality, a pinned Apache-2.0 DeBERTa NLI adapter, cosine >=0.85, bidirectional entailment >=0.90 and contradiction <=0.05. Enable only four Cedar topics with positive support in the 15-family development split; keep every held-out family closed. The Windows 11 / CPython 3.13.6 run accepted 4 reviewed paraphrases and refused inflated-score near-misses and exceptions across all 15 families. This small fixture split is not a quality estimate; conservative false misses are expected. Store only original generations and reauthorize source, generation and expiry after verification. Current cache eligibility remains limited to deterministic FixtureProvider requests; T10 requires explicit pinned local-model and tokenizer identity before the T06 provider can join the cache path.

## D19 - 2026-12-29 - Evidence-aware compression

T09 uses the pinned BM25S 0.3.18 Lucene implementation and pinned MiniLM embeddings at equal weight, then applies a 0.2 cosine redundancy penalty while preserving source order and explicit rule/exception groups. Resolve every candidate budget with the generation provider's llama.cpp chat formatter and GGUF tokenizer, including the request's output reserve; fail explicitly if the base prompt cannot fit, and retain full evidence when it fits context but compression cannot meet the target. Windows 11 / CPython 3.13.6 paired Qwen runs used 297/716 and 320/717 prompt tokens with the same expected answers as full context; a head baseline missed one late rule. Two curated public fixture questions are a smoke comparison, not answer-quality generalisation evidence. Keep BM25S optional so base CPU installation remains independent.

## D20 - 2026-12-29 - Pinned local reuse and T10 walkthrough

Permit cache reuse only for the exact LocalLlamaProvider class after SHA-256 validation of the pinned Qwen GGUF, exact llama-cpp-python 0.3.38 runtime, embedded tokenizer and chat-template identity, CPU execution, and resolved context, thread and fixed generation settings. Put the identity and complete server-document digest in exact keys and semantic partitions so even an unselected changed passage forces fresh work; arbitrary providers and changed identities bypass. Keep user, version, full system evidence, question and max_tokens in the request key. Add server-owned versioned documentation with explicit `X-Aether-Compression` full/compressed modes, final tokenizer counts, selected passage IDs and clear budget errors. Serialize prompt preparation on a worker thread under the request deadline. Real T10 evidence verified an exact hit, one approved semantic hit, fresh inference after protected-role change, scope/version isolation, 721-to-292 token compression with matching expected answers and 1 provider call for 20 concurrent requests. This one-machine curated run is integration evidence, not a quality or production performance estimate.

## D21 - 2026-12-30 - T11 eviction replay

Keep T11 as a standalone SQLite trace experiment; do not change the production cache's admission or eviction behavior from one curated trace. Compare FIFO, LRU, LFU (resident references) and utility per byte with the same 60 ordered requests at 12,000, 24,000 and 48,000 serialized-record bytes. The utility score is Laplace-smoothed frequency in the preceding 20 events times the mean of three direct pinned LocalLlamaProvider cold-call timings times exponential age freshness (180-second half-life), divided by current serialized record size. Smoothing uses only item IDs seen before the current request. Expire before lookup, skip entries larger than the hard cap and break ties by stable item ID. Raw records include answer, 384-value vector and metadata payload bytes but exclude SQLite page/index overhead. Provider timings exclude ASGI, retrieval, verification and cache lookup; avoided time is a replay estimate for one trace and machine. T11 passed local focused 6/6 and CPU 102/102; Windows CI run 52782239887 passed on commit `86b1b17`, pushed to `main` with remote SHA verified.

## D22 - 2026-12-30 - T12 optional HNSW experiment

Keep FAISS HNSW behind the pinned optional `hnsw` extra and out of production routing. Normalize finite vectors, use stable IDs and recheck source/model identity on every query. Persist the FAISS graph and sidecar identity manifest; load the graph directly when all source revisions still match, and rebuild only when stale rows must be removed. T12's measured three-seed random-vector sweep found no operating point with both >=0.95 recall@10 and lower P95 latency than the exact CPU oracle: at 10k vectors efSearch 256 averaged 0.975 recall and 2.025 ms HNSW versus 1.025 ms exact; at 1k exact was faster at every breadth. Treat these as one-machine synthetic findings, not Cedar retrieval claims. Local focused 4/4 and CPU 106/106 passed. Initial CI run 52787710101 failed before scheduling jobs due to unquoted YAML; follow-up run 52788169703 passed the default CPU and optional HNSW jobs on `a054b48`, with remote tip verified.

## D23 - 2026-12-30 - T13 optional CUDA similarity

Keep PyTorch CUDA out of project dependencies and install pinned `torch==2.16.0+cu135` only in a separate experiment environment for the measured Windows host. Compare NumPy and CUDA on identical normalized FP32 matrices and check both against a float64 CPU oracle at absolute tolerance 1e-4. Report resident matmul, query/result transfer with a resident corpus, and cold full-corpus transfer separately; do not time backend-specific top-k. The 18-cell 1k/10k, 127/384/385-dimension, batch 1/8/32 sweep passed parity, with max error 1.264e-7. Resident CUDA won all 10k cells; full transfer won only one cell. Keep the dependency and path optional; these synthetic one-machine timings do not authorize production GPU routing. Focused GPU tests passed 5/5; the CPU suite passed 107 with four GPU tests skipped. Windows CI run 52793139086 passed both jobs on `36ea938`, remote tip verified.

## D24 - 2026-12-30 - T14 local distributed cache experiment

Keep the experiment under `experiments/cluster` and `uhashring==2.5` behind the optional `cluster` extra. Use one synchronous coordinator, three local worker processes and a 40-vnode consistent hash ring. The coordinator alone owns current generations and commit digests; store only after each configured owner acknowledges, and serve only a current coordinator-authorized digest. Lost acknowledgements, partial writes and stale worker snapshots therefore remain safe misses. The 10,000-partition run remapped 22.86% after adding a fourth worker; primary-load coefficient of variation was 0.0933. One replica adds 100% serialized record payload, excluding IPC/process overhead. Recovery to ping-ready took 0.204 seconds in this run. These are single-machine fixture measurements; coordinator failure and hot partitions remain limitations. Independent Gate 3 review passed for `ba559c8`; concurrent coordinator callers, real-model inference and replicated byte-load skew remain unmeasured.

## D25 - 2026-12-30 - T15 holdout integrity checkpoint

Do not use the existing Cedar held-out split for confirmatory T15 claims in this session: its questions, answers and labels were opened before the T15 manifest was frozen. No evaluation or tuning was run. Keep T08's thresholds frozen. To resume confirmatory evaluation, establish a new independent blind set; otherwise label the run exploratory and report no held-out quality estimate.

## D26 - 2026-12-30 - T15 new blind set and frozen configuration

Preserve D25's invalidated Cedar holdout and use a fresh synthetic blind dataset authored by a separate evaluator after the configuration freeze. Freeze Qwen2.5-1.5B CPU identity/settings, T08's 0.85 cosine / 0.90 bidirectional entailment / 0.05 contradiction thresholds, embedding and verifier revisions, compression settings, six modes, five matched workloads and seeds in `project/t15-run-manifest.json`. The evaluator must provide the dataset digest without exposing labels; record it in `project/t15-data-lock.json` before opening dataset contents. This is an independently authored synthetic set, not external human-reviewed data; retain that limitation in all reports.

## D27 - 2026-12-30 - T15 reject overlapping dataset candidate

The first independent dataset candidate matched three exact main/exception values from the old Cedar data (`10 jobs`, `20 jobs`, `8 jobs`) and was rejected before evaluation. Finalize the scoring and weighted-trace details in manifest v2 before requesting another fresh dataset. Do not use the rejected candidate for any T15 result.

## D28 - 2026-12-30 - T15 final blind dataset locked

The separate evaluator authored a replacement after manifest v2 was frozen. Its digest, the manifest digest and the evaluator's schema/source-cap/zero-overlap checks are recorded in `project/t15-data-lock.json`. The runner must independently verify both hashes and all schema/evidence constraints before using the set. It remains synthetic and not human-reviewed.

## D29 - 2026-12-30 - T15 blind evaluation and negative results

Keep the original Cedar held-out split excluded and preserve manifest v2's T08 thresholds. The fresh, hash-locked synthetic dataset passed independent runner checks (20 families, 160 labelled questions, 80 passages, zero old-value overlap). The primary matched evaluation completed six configurations, five workloads and three repeats with 1,620 observations and no HTTP errors. Report independent family rates separately from repeated request counts. The blind run found no approved semantic cache hits: all five same-family direct/paraphrase pairs had cosine 0.920–0.942 but the unchanged NLI policy returned `nli_ambiguous`. Compression reduced prompt tokens 71.9–76.1%, while exact-match family accuracy fell on mostly-unique and paraphrase-heavy traces. Keep these negative outcomes visible and do not tune on this dataset. The process peak counter was repaired and measured in a separate identical trace repeat; its observations were not pooled. See `docs/T15-EVALUATION.md` and the two T15 evidence files.

## D30 - 2026-12-30 - T15 lock hashes across checkout line endings

Windows CI run 52820877798 failed in the T15 lock validation. The manifest was committed with LF bytes and its frozen hash reflected LF; the replacement blind dataset had been authored with CRLF bytes, while Git stored its content with LF. GitHub's Windows checkout may materialize either line ending form. Do not rewrite the manifest, dataset or frozen lock values. Verify that the locked digest matches the raw file or its LF/CRLF-only equivalent; any other byte change remains a failure. Add a CRLF regression. Local T15 focused 10/10 and CPU 117 passed / 8 optional skips; the fixed CI retry is pending.

## D31 - 2026-12-30 - T15 portable lock validation verified

The line-ending-equivalent digest check passed its CRLF regression locally and all three Windows CI jobs in run 52822347180 for `1438f9a8002fc4155a6d503d5c2056ed3087301e`. `origin/main` matched the commit. No locked dataset or manifest bytes changed. T15 is verified; proceed to the offline T16 replay while preserving T15's negative results.

## D32 - 2026-12-31 - T15 evidence hashes use committed bytes

The first T16 replay audit compared the displayed primary-evidence digest with the Git object and found that the report used a Windows CRLF working-file hash. Update the report table and replay footer to the Git-stored LF blob digests, and keep the prior Windows raw-byte digests in an explicit note. No evaluation observations, labels, thresholds or evidence-file contents changed.

## D33 - 2026-12-31 - T16 replay remains a local static artifact

The replay reads only the curated approved synthetic T15 trace subset from local JavaScript. It has no external asset or inference endpoint, and it labels answers as saved replay data. No public deployment or hosted application link is part of this ticket.

## D34 - 2026-12-31 - T17 CPU package and local commands

Keep NumPy as the only base dependency. Add optional no-model fixture and loopback gateway console commands; model, semantic, retrieval, HNSW and cluster dependencies remain separate extras. The clean installed fixture command verifies exact miss, hit, clear and post-clear miss without network or model use. The distribution name remains unreserved and no package was published. Do not add a license until the owner chooses one; publication stays blocked.

## D35 - 2026-12-31 - T17 package verification complete

T17's wheel/source parity, isolated offline installation, fixture walkthrough, loopback gateway smoke and CPU suite are recorded in `docs/T17-PACKAGING.md`. Commit `30df629cc74840d17a49fc99119886af69a063af` passed Windows CI run 52833622997 and matches `origin/main`. Keep the absent project license as a publication blocker; do not upload the distribution or choose a license without the owner.

## D36 - 2026-12-31 - T18 Gate 4 and publication boundary

T18's README, architecture, support matrix, contribution guidance, issue forms, dependency inventory, changelog, recording outline, application summary and publication checklist are prepared. The independent read-only Gate 4 review found no correctness mismatch and returned CONDITIONAL PASS. Keep T18 blocked for publication readiness: the owner must choose the project license, and exact pinned plus transitive dependency notices must be reviewed for the intended distribution. No package upload, demo deployment or external application submission is authorized by this checkpoint.

## D37 - 2026-12-31 - T18 documentation CI verified

T18 docs and records commit `7bc9eca` was pushed to `main`; remote SHA matched. Windows CI run 52836213470 passed the `test`, `hnsw-optional` and `cluster-optional` jobs for the exact commit. Gate 4 remains conditional and publication remains blocked by the owner license decision and dependency-notice review.

## D38 - 2026-12-31 - T18 final record sync verified

Final T18 record commit `e2ca04b089c0bcf7c10e1d030e01a91f7292cf0b` is on `origin/main`; Windows CI run 52836536223 passed all three jobs for that SHA. Gate 4 remains CONDITIONAL PASS, and publication readiness remains blocked by the owner license choice and complete dependency-notice review.

## D39 - 2026-12-31 - T16 homepage uses recorded requests

Use the recorded T10 accessible-sessions exception for the hero’s reuse rejection and the recorded GPU reservation for the version change. Show upstream calls and tokens per request. Build the prompt inspector from the recorded Cedar passage IDs and the results explorer from frozen T15 aggregates, with one matched synthetic example per workload and configuration. Keep the homepage usable offline and keep the existing full replays available.

## D40 - 2026-12-31 - Keep the public demo separate from the homepage

The homepage explains AETHER, offers the download and installation, and links to the demo. The dedicated demo introduces Cedar as fictional and shows its rules alongside the saved requests, prompt comparison and evaluation results. Older homepage fragment links forward to the same sections of the demo when JavaScript is available. The full recorded walkthrough remains available as a detail page.

## D41 - 2027-01-01 - Bundle the inputs needed by source archive tests

Keep the existing test suite in the source distribution. List the shared test helper, frozen synthetic T15 inputs and runner, and optional cluster implementation explicitly in `MANIFEST.in`. Verify the extracted archive in Windows CI using its built wheel. The wheel continues to contain only the installed package and its metadata.

## D42 - 2027-01-01 - Use aether-local for the Python distribution

Use capability-focused product descriptions and the `aether-local` distribution name for the wheel, source archive and website downloads. Keep the version, Python import and console commands. Use a fresh environment when switching from an earlier download so two distributions do not share installed files. The PyPI JSON endpoint returned HTTP 404 for this name on 2027-01-01. Confirm name availability before registry publication.

## D43 - 2027-01-01 - Place the interactive demo below homepage installation

Keep the introduction, downloads and installation first on the homepage. Render the full demo from one shared template on the homepage and at the existing standalone URL. Homepage links and bookmarks jump directly to the corresponding sections.

## D07 · Hosted provider follow-up

Owner requested online model providers. Configure one provider and model per gateway process and keep provider credentials server-side, separate from the gateway credential. Send prompts only when the owner selects a hosted provider. Hosted responses are not eligible for cache reuse or context compression until immutable provider/model identity and exact tokenizer accounting have been established. Provider readiness reports configuration rather than a network or credential check. Live provider access and model-specific settings require further verification; the website remains a recorded static demo. Retain historical local-experiment descriptions and the existing distribution name for accuracy and compatibility.

## D44 - 2027-01-01 - Describe AETHER as a prompt router

Lead product descriptions with the central decision: return a saved answer only when its scope and validity checks pass; otherwise send the request to inference. Describe prompt compression as a separate local integrated capability. State that the installed gateway supports exact reuse and that hosted-provider mode currently bypasses reuse and compression. Do not imply that the static website routes live requests.
