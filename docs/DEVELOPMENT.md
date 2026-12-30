# Install and develop

The verified baseline is Windows 11, CPython 3.13.6, pip 25.2 and setuptools 78.1.0. The base install is CPU-only and does not load model or GPU packages. Distribution name `aether-local-experiment` returned HTTP 404 from the PyPI JSON API on 2026-12-31; it remains provisional and unreserved. No release has been uploaded.

Create a base environment from a checkout:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m pip check
```

For the no-model fixture walkthrough, install the `demo` extra and run the installed entry point. Activate the environment first, or call its executable directly:

```powershell
.\.venv\Scripts\python.exe -m pip install ".[demo]"
.\.venv\Scripts\aether-demo.exe
```

`aether-demo` uses only an in-process ASGI transport and temporary SQLite files. It checks liveness, readiness, a first exact miss, an identical exact hit, scoped cache clearing and a fresh request after clear. Its provider is the deterministic synthetic Cedar fixture; no model or network request is used. The report explicitly says this is not real inference or a quality benchmark.

For contributor checks, install the CPU test extras and run the documented suite:

```powershell
.\.venv\Scripts\python.exe -m pip install ".[dev,compression]"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

The optional HNSW and local-cluster tests are separate and use the `hnsw` and `cluster` extras. They are not part of the base install or the offline fixture walkthrough.

To build locally, install the pinned build frontend in a build environment and create both release candidates:

```powershell
.\.venv\Scripts\python.exe -m pip install "build==1.6.1"
.\.venv\Scripts\python.exe -m build
```

Install a wheel into a new environment and run it from outside the checkout. Use a local wheelhouse for an offline install; `--no-deps` is safe only when the wheel's pinned NumPy dependency is already installed there. See [the T17 packaging record](T17-PACKAGING.md) for the verified file inventory and commands. Setuptools builds the `aether` package and its console entry points. It does not include model weights, local caches, evaluation traces or private prompts in the wheel.

## Local model service and client

The installed `aether-serve` command needs the `gateway` and `models` extras. The `models` extra is the CPU llama.cpp build; it does not install CUDA. The pinned model file is downloaded separately with the repository's checked downloader and stored outside the checkout. Configure the service in the local shell:

```powershell
.\.venv\Scripts\python.exe -m pip install ".[gateway,models]" --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
$env:AETHER_API_KEY = "<choose a local secret>"
$env:AETHER_MODEL_PATH = Join-Path $env:LOCALAPPDATA "Aether\models\qwen2.5-1.5b-instruct-q4_k_m.gguf"
.\.venv\Scripts\aether-serve.exe
```

The service binds only to `127.0.0.1`. `AETHER_PORT` defaults to `8000`; `AETHER_CACHE_PATH` defaults to `%LOCALAPPDATA%\Aether\cache.sqlite3`; and `AETHER_CACHE_TTL_SECONDS` defaults to `900`. `--model`, `--port` and `--cache` override their corresponding path or port settings. `AETHER_API_KEY` is the local administrator credential for the loopback cache-clear operation; the command never accepts it on the command line. The cache may contain exact request text and answers, so protect that local directory. The service command enables exact caching only. It does not configure semantic reuse or compression; use the documented T10 script for that reviewed integration.

Example with the OpenAI Python SDK (install `.[dev]` for the SDK):

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:8000/v1",
    api_key=os.environ["AETHER_API_KEY"],
)
reply = client.chat.completions.create(
    model="qwen2.5-1.5b-instruct-q4_k_m",
    messages=[
        {"role": "system", "content": "Answer only from the supplied handbook evidence."},
        {"role": "user", "content": "What does the supplied handbook say?"},
    ],
    temperature=0,
)
print(reply.choices[0].message.content)
```

Use the documented JSON chat-completions shape: one user message with an optional system message, non-streaming, and only the supported generation fields. Send the versioned source evidence in the system message unless the configured service supplies compression documents. The default server has no private handbook configured.

`X-Aether-Corpus` selects `v1` or `v2` (default `v1`). `X-Aether-Mode` accepts `off`, `exact` or `verified`; exact is the default when the gateway has a cache. `X-Aether-Compression` accepts `off` or `on` (default `off`). The installed `aether-serve` configures exact cache only, so verified reuse and compression need the separately configured T10 integration.

## Diagnostics, clearing and malformed requests

`GET /health` reports liveness. `GET /ready` reports provider, cache, semantic and compression availability; a missing model leaves the service live but not ready. Clear the configured local identity's exact cache from a loopback shell:

```powershell
Invoke-RestMethod -Method Delete -Uri "http://127.0.0.1:8000/admin/cache" -Headers @{ Authorization = "Bearer $env:AETHER_API_KEY" }
```

The service resolves the clear scope from its configured administrator identity. It does not accept a user or tenant in the request. Common responses are `400` for malformed JSON, generation settings or model; `401` for missing/invalid credentials; `404` for an unknown corpus; `413` for a body over 64 KiB; `422` for unsupported fields, message roles, streaming or mode headers; `429` for capacity overload; `503` for unavailable provider/cache features; and `504` for request timeout. Error bodies include a request ID. Do not put credentials in source files or issue URLs.

## Fixture gateway

For a Python application, install `.[gateway]` and construct `aether.gateway.create_app(FixtureProvider(), api_key=...)` or provide `credentials={secret: (tenant, user, is_admin)}`. Bind to localhost and keep fixture credentials and cache files local. The `aether-demo` command provides the installed, no-network acceptance walkthrough.

The only configured model is `cedar-fixture`. Corpus versions are `v1` (default) and `v2`. Only exact Cedar fixture questions are supported. The fixture is synthetic: it accepts system text and temperature but does not interpret instructions or sample. It counts whitespace-separated words as simulated tokens, without model-specific framing; `max_tokens` truncates that simulated output. Usage reflects those simulated counts, not billing or a real model tokenizer. Defaults are temperature 0 and max_tokens 256. Responses identify truncation with `finish_reason=length`.

Without a cache configured, mode defaults to `off`. To enable exact caching, construct `ExactCache(path, ttl=900)` and pass it as `cache`; exact mode becomes the default. Only the built-in deterministic fixture with temperature zero is eligible. Complete responses are stored; truncated and failed responses bypass writes. `off` disables cache lookup and writes, and stochastic settings bypass it. Responses report cache status and original simulated usage; `aether.upstream_usage` is zero on a hit. A cache error falls back to fresh inference.

For multiple local identities, pass `credentials={secret: (tenant, user, is_admin)}` in server configuration instead of `api_key`. `DELETE /admin/cache` requires an administrator credential from a loopback peer, takes no namespace input, and clears only that identity's resolved tenant/user scope. Keep secrets out of source files. Cache records include fixture questions and answers: protect the SQLite file. Expired records are removed during cache operations and periodically while the ASGI lifespan is running; while the service is stopped, deletion resumes when it starts again. SQLite backups and underlying storage may retain deleted bytes and require separate management. Fixture requests use a per-request source snapshot and recheck the live source before reuse or delivery. Followers also recheck generation and expiry. Corrupt or legacy cache records are rejected and fresh inference is used; legacy records are replaced on a later miss. The unkeyed record checksum detects accidental changes but does not protect against a malicious local writer. Health reports liveness and readiness reports configured feature availability. Eligible same-scope, same-generation misses share bounded provider work. Waiter cancellation does not cancel shared work; a generation change rejects invalidated followers. Mode `off` disables coalescing.

## Synthetic exact-reuse demonstration

Run `.venv\Scripts\python.exe scripts/demo_exact.py`. This uses the deterministic Cedar fixture, not a real model. In the recorded Windows CPython 3.13.6 run, a warm-up preceded three measured, cold-database repetitions per mode; each burst had 20 matching requests and an artificial 0.1-second fixture delay. The raw observations and per-request statuses are in [t05-demo.json](../project/t05-demo.json).

| Mode | Provider calls in each burst | Follow-up |
|---|---:|---|
| off | 20, 20, 20 | bypass |
| exact with coalescing | 1, 1, 1 | exact hit |

These are fixture call counts, not real-inference performance or answer-quality evidence.

The Gate 1 repair demonstration was repeated on Windows CPython 3.13.6 with the same three-repetition fixture setup. Each 20-request burst produced 20 calls in `off` mode and one call in `exact` mode, with zero failed responses; see [gate1-repair-demo.json](../project/gate1-repair-demo.json) for source hashes and raw observations.

Gate 1 expiry repair: exact hits and coalesced followers recheck cache authority and expiry after slow processing. Cache writes check the request's monotonic deadline and avoid retaining a late write. The hosted Windows CI timeout-recovery test previously used a 30 ms budget encompassing inference and SQLite; two CI runs returned 504 on the retry. A local controlled slow-write reproduction also returned 504 after 71 ms and exposed a late cache write. The test now uses 300 ms with a 2 s delayed provider, preserving its delay-to-timeout ratio and success/failure assertions; this is not evidence of the precise hosted-run bottleneck.

Gate 1 concurrency repair: SQLite cache operations execute in worker threads under the request deadline. A cancelled or timed-out request can leave a worker running briefly; writes carry a monotonic deadline and recheck before publication. A separate SQLite guard file (`<cache-path>.guard`) coordinates cache API readers and writers across processes until a late commit is either accepted or removed. Keep both files together and use the cache API from every process; direct SQL reads and writers that bypass the guard are not supported. Fixture source content is checked again after the final cache validation.

Gate 1 replay authorization: final source, generation and expiry validation run under the publication guard, without inference inside the guard. A concurrent clear waits for that validation to finish; a replay may linearize immediately before an overlapping clear. The final expiry clock check runs after source fingerprinting. Existing cache API calls must use the same guard file.

## Optional real local inference (T06)

The fixture remains the zero-dependency default. The optional `models` extra pins `llama-cpp-python==0.3.38`; on Windows CPython 3.13, install the API and model extras with the prebuilt CPU wheel:

```powershell
.\.venv\Scripts\python.exe -m pip install ".[gateway,models]" --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
$modelPath = Join-Path $env:LOCALAPPDATA "Aether\models\qwen2.5-1.5b-instruct-q4_k_m.gguf"
.\.venv\Scripts\python.exe scripts\download_local_model.py --variant 1.5b $modelPath
$env:AETHER_MODEL_PATH = $modelPath
.\.venv\Scripts\python.exe scripts\demo_local_inference.py
```

Set `AETHER_API_KEY` in the local shell before serving; the example process listens only on loopback:

```powershell
$env:AETHER_API_KEY = "<locally configured secret>"
.\.venv\Scripts\aether-serve.exe
```

Call `/v1/chat/completions` with `model` set to `qwen2.5-1.5b-instruct-q4_k_m` and send full source evidence in the optional system message. `/ready` reports model file or runtime setup failures. The installed service keeps an exact cache; the T10 walkthrough below configures the reviewed semantic verification and compression path as well.

T06 uses [Qwen/Qwen2.5-1.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9) at revision `91cad51170dc346986eccefdc2dd33a9da36ead9`, file `qwen2.5-1.5b-instruct-q4_k_m.gguf` (1,117,320,736 bytes, SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`). The model card declares Apache-2.0. llama.cpp reads the model's embedded tokenizer and chat template; AETHER forwards the resulting tokenizer usage counts. The downloader verifies size and hash, refuses to overwrite a different existing file, and defaults to `%LOCALAPPDATA%\Aether\models`; weights stay outside the repository. The inspected Windows 11 laptop has 15.3 GiB RAM (3.3 GiB free immediately before the 1.5B model download), an RTX 4060 with 8 GiB VRAM, and about 32 GiB free on C:. This setup uses the [official llama-cpp-python CPU wheel](https://github.com/abetlen/llama-cpp-python) and does not claim GPU inference. The smaller 0.5B variant (491,400,032 bytes, Apache-2.0) was tested first; it answered the supported question but invented an answer for an unrelated GPA question. The 1.5B variant passed the same two examples; raw output and memory observations are in [t06-inference-evidence.json](../project/t06-inference-evidence.json). This is a small smoke demonstration, not a quality benchmark.

`LocalLlamaProvider` eagerly loads the configured GGUF and reports a missing file or runtime through `/ready` and 503 responses with setup guidance. It uses a 2,048-token context by default and serializes calls to its llama.cpp context. Run the demo with the full versioned Cedar GPU reservation passage as system evidence plus one unrelated unanswerable question. Its output includes generated text, expected-content checks, tokenizer-reported prompt/completion token counts, finish reason, and Windows peak working-set/process pagefile memory. These two examples are a smoke demonstration, not a quality benchmark. Exact and verified reuse are enabled only for the SHA-256-validated pinned Qwen GGUF, `llama-cpp-python==0.3.38`, its embedded tokenizer and chat template, CPU inference, and the resolved context/thread/generation settings. Other model files, runtime revisions and GPU settings bypass reuse.

## Optional CPU retrieval encoder (T07)

Install the retrieval adapter separately, download the pinned Apache-2.0 MiniLM ONNX files into `%LOCALAPPDATA%\Aether\models\all-MiniLM-L6-v2`, then run the curated Cedar ranking example:

```powershell
.venv\Scripts\python.exe -m pip install -e ".[retrieval]"
.venv\Scripts\python.exe scripts\download_retrieval_model.py
.venv\Scripts\python.exe scripts\demo_cpu_search.py
```

The adapter uses FastEmbed 0.10.0 and ONNX Runtime on CPU. It verifies the downloaded model manifest and file hashes, loads only local files, and rejects text above the pinned 256-token limit before FastEmbed can truncate it. The base install does not include FastEmbed or model weights. Cosine results nominate search candidates; they do not establish answer equivalence or permit replay. The observed role near-miss and reproducible command output are recorded in [t07-embedding-evidence.json](../project/t07-embedding-evidence.json).

## Optional evidence compression (T09)

Install the BM25S library, CPU retrieval encoder and local inference runtime, then run the paired answer comparison:

```powershell
.venv\Scripts\python.exe -m pip install -e ".[compression,retrieval,models]" --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
.venv\Scripts\python.exe scripts\download_retrieval_model.py
.venv\Scripts\python.exe scripts\download_local_model.py --variant 1.5b
.venv\Scripts\python.exe scripts\demo_compression.py > project\t09-compression-evidence.json
```

T09 splits versioned Cedar text into stable, source-ordered passages and retains explicitly linked rule and exception groups atomically. BM25S Lucene scores and MiniLM cosine scores each contribute 50%; a 0.2 redundancy penalty favours diverse evidence. Every candidate prompt is recounted with the local generation model's chat template and tokenizer, reserving `max_tokens`. Impossible budgets fail explicitly. The curated run compares full, contiguous-head and selected evidence with the same two real Qwen questions. On Windows 11 / CPython 3.13.6, the selected prompts used 297/320 and 320/320 tokens, saving 58.52% and 55.37% versus full prompts, and produced the same expected answers as full context. The head baseline missed the later maintenance rule and exception in one case. These two public synthetic questions are a smoke comparison, not a held-out quality benchmark; evidence is in [t09-compression-evidence.json](../project/t09-compression-evidence.json).

## Optional verified reuse (T08)

Verified mode combines the pinned MiniLM cosine candidate search with the pinned DeBERTa NLI verifier. Install the optional runtimes, download the model artifacts outside the checkout, then run the development-only evaluation and gateway demonstration:

```powershell
.venv\Scripts\python.exe -m pip install -e ".[retrieval,verification]"
.venv\Scripts\python.exe scripts\download_verification_model.py
.venv\Scripts\python.exe scripts\evaluate_verifier_dev.py
.venv\Scripts\python.exe scripts\demo_verified_reuse.py
```

Set `AETHER_MODEL_ROOT` to select a different local model directory. The NLI adapter uses ONNX Runtime's CPU provider and rejects pairs beyond its 512-token input limit. The model weights are not included in the package or repository. T08 evidence records pinned revisions, thresholds, development observations and the demonstration output in [t08-verification-evidence.json](../project/t08-verification-evidence.json) and [t08-gateway-demo.json](../project/t08-gateway-demo.json).

Opt in per request with `X-Aether-Mode: verified`; `exact` remains the configured default. The verifier requires matching protected facts, cosine at least 0.85, bidirectional NLI entailment at least 0.90, and contradiction no greater than 0.05. Only four Cedar topics with development paraphrase support are enabled. On the 15-family development split, four reviewed paraphrases passed and all inflated-similarity near-misses and exceptions were refused. This small synthetic split is not held-out quality evidence. Many semantically plausible pairs conservatively miss.

T08 originally enabled reuse only for the deterministic Cedar fixture. T10 adds local cache eligibility behind the verified identity described above; model identity, resolved settings, user scope, version and full system context are part of the cache partition. The local gateway demo uses the pinned MiniLM and DeBERTa models. Their weights stay outside the repository.

## End-to-end local demonstration (T10)

Install the optional CPU packages, download the pinned Qwen, MiniLM and DeBERTa model files to the local model directory, then run the full application walkthrough:

```powershell
.venv\Scripts\python.exe -m pip install -e ".[dev,models,retrieval,verification,compression]" --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
.venv\Scripts\python.exe scripts\download_local_model.py --variant 1.5b
.venv\Scripts\python.exe scripts\download_retrieval_model.py
.venv\Scripts\python.exe scripts\download_verification_model.py
.venv\Scripts\python.exe scripts\demo_t10.py > project\t10-end-to-end-evidence.json
```

The gateway accepts `X-Aether-Compression: off` for the full server-owned document and `on` for BM25S/MiniLM evidence selection. Responses expose the strategy, selected passage IDs, exact prompt count and budget under `aether.context`. `X-Aether-Mode: off` also disables compression and cache coordination. The script checks a fresh answer, exact hit, verified paraphrase, protected-role refusal, user and version isolation, full versus compressed answers, and 20 concurrent identical requests.

On Windows 11 / CPython 3.13.6 with the CPU Qwen model, the run verified an exact hit and one semantic hit, rejected the student-to-accessible-session role change for fresh inference, and isolated a second user and v2. The maintenance answer used 721 prompt tokens in full context and 292 after compression (59.5% fewer) with matching expected content. Twenty simultaneous requests made one provider call. The complete raw result is [t10-end-to-end-evidence.json](../project/t10-end-to-end-evidence.json). These curated public Cedar observations are integration evidence, not held-out quality or production performance claims.

## Cache eviction study (T11)

Run the deterministic SQLite replay on the same 60-request synthetic trace for FIFO, LRU, LFU and utility per byte at three serialized-payload capacities:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p test_eviction.py -v
.venv\Scripts\python.exe scripts\measure_t11_generation_costs.py
.venv\Scripts\python.exe scripts\study_eviction.py
```

The cost measurement requires the pinned local Qwen model and `llama-cpp-python`; it performs one warm-up and three direct provider timings for each of six synthetic items. The committed cost file lets the trace replay run without the optional model. Entry sizes use the current cache-record serializer, including answer text, the 384-value embedding and metadata. SQLite page, index and allocator overhead is outside the payload cap. Utility is the Laplace-smoothed request frequency over the preceding 20 trace events, times measured direct provider latency and a 180-second exponential freshness half-life, divided by payload bytes. Smoothing uses only item IDs observed before the current request; victim selection uses no current or future request when calculating frequency. Ties resolve by stable item ID. Expired entries are removed before lookup and oversized entries are skipped.

The trace is synthetic and deterministic. Direct latency samples come from one Windows CPU machine and measure the provider boundary, excluding ASGI, retrieval, verification and cache lookup. The avoided-time measure weights hits by each item's average measured direct provider time; it is a replay estimate for this one trace and machine. Raw timed samples are in [t11-generation-costs.json](../project/t11-generation-costs.json); request-level outcomes, eviction decisions and summaries are in [t11-eviction-study.json](../project/t11-eviction-study.json).

## Optional FAISS HNSW comparison (T12)

The HNSW experiment uses the prebuilt CPU FAISS wheel only through the optional `hnsw` extra. It does not change the default CPU install or wire approximate results into cache authorization:

```powershell
.venv\Scripts\python.exe -m pip install --only-binary=:all: -e ".[hnsw]"
.venv\Scripts\python.exe -m unittest discover -s tests -p test_hnsw.py -v
.venv\Scripts\python.exe scripts\benchmark_hnsw.py
```

The adapter uses `IndexHNSWFlat` with normalized float32 vectors, stable external IDs and source/model revision checks. Deletion rebuilds from retained rows. The benchmark records seeds, one thread, build time, index-file and process working-set memory, recall@10, P95 latency at five `efSearch` values, repeated-build results, and save/reload behavior. Full raw query samples and limitations are in [t12-hnsw-evidence.json](../project/t12-hnsw-evidence.json). FAISS is MIT licensed; its pinned 1.16.1 CPython 3.13 Windows x64 wheel was used locally.

Three fixed-seed random-vector corpora were measured at each size. The values below are means across those seeds; latency is P95 in milliseconds, and the exact baseline is repeated for each `efSearch` because it does not depend on search breadth.

| Vectors | efSearch | Recall@10 | HNSW P95 ms | Exact CPU P95 ms |
|---:|---:|---:|---:|---:|
| 1,000 | 16 | 0.730 | 0.090 | 0.064 |
| 1,000 | 32 | 0.897 | 0.075 | 0.064 |
| 1,000 | 64 | 0.983 | 0.096 | 0.064 |
| 1,000 | 128 | 1.000 | 0.160 | 0.064 |
| 1,000 | 256 | 1.000 | 0.209 | 0.064 |
| 10,000 | 16 | 0.294 | 0.287 | 1.025 |
| 10,000 | 32 | 0.469 | 0.440 | 1.025 |
| 10,000 | 64 | 0.665 | 0.663 | 1.025 |
| 10,000 | 128 | 0.862 | 1.114 | 1.025 |
| 10,000 | 256 | 0.975 | 2.025 | 1.025 |

At 1,000 vectors exact search was faster at every breadth. At 10,000 vectors HNSW was faster only at low recall; reaching 0.95 recall required `efSearch=256`, where HNSW was about twice as slow as exact search. Mean build time was 92 ms at 1,000 vectors and 7.34 s at 10,000. Serialized indexes were 1.81 MB and 18.08 MB, with noisy mean process working-set increases of 2.14 MB and 18.68 MB. The synthetic random corpus, small query sample and single Windows CPU do not establish application retrieval behavior. Keep HNSW experimental and do not route production requests through it.

## GPU similarity experiment (T13)

Keep the CUDA wheel outside the default project dependencies. This local run used Python 3.13.6, an RTX 4060 Laptop GPU, NVIDIA driver 621.47 and CUDA 13.5. PyTorch 2.16.0 publishes a CPython 3.13 Windows wheel on the [official CUDA 13.5 index](https://download.pytorch.org/whl/cu135/torch/); use the [PyTorch install selector](https://docs.pytorch.org/get-started/) to choose a matching build on other systems.

In PowerShell, create the ignored GPU environment and install the pinned prebuilt wheel separately from AETHER:

```powershell
python -m venv .venv-t13
.venv-t13\Scripts\python.exe -m pip install --only-binary=:all: -e .
.venv-t13\Scripts\python.exe -m pip install --only-binary=:all: "torch==2.16.0+cu135" --index-url https://download.pytorch.org/whl/cu135 --extra-index-url https://pypi.org/simple
.venv-t13\Scripts\python.exe -m unittest discover -s tests -p test_gpu_similarity.py -v
.venv-t13\Scripts\python.exe scripts\benchmark_gpu_similarity.py
```

The sweep uses the same fixed-seed normalized FP32 inputs for NumPy and CUDA at 1k and 10k corpus rows, dimensions 127/384/385 and query batches 1/8/32. Each cell has five warm-ups and 30 timed repetitions. TF32 is disabled. Both outputs are checked against a float64 CPU cosine oracle at absolute tolerance `1e-4`. The memory estimate is checked against 512 MiB and half the currently free device memory before GPU tensor allocation. Resident CUDA timing includes only device matmul; query-transfer timing transfers each query and the score result while keeping the corpus resident; full-transfer timing copies corpus and queries each repetition and copies scores back. The benchmark does not time top-k selection. Raw samples, hashes, memory checks and environment are in [t13-gpu-evidence.json](../project/t13-gpu-evidence.json); the P95 chart separates all four paths in [t13-gpu-similarity.svg](../project/t13-gpu-similarity.svg).

All 18 cells passed oracle parity; the maximum CUDA error was `1.264e-7`. The resident CUDA path beat NumPy in 6/9 cells at 1k and 9/9 at 10k. With the corpus resident but query/results transferred, CUDA beat NumPy in 5/9 cells at 1k and 9/9 at 10k. Copying the full corpus for every operation helped in only 1/18 cells: 10k vectors, dimension 384, batch 32. P95 ranges were 0.009–0.389 ms for NumPy versus 0.056–0.093 ms for resident CUDA at 1k, and 0.167–2.739 ms versus 0.062–0.103 ms at 10k. These are one-machine synthetic matrix results. Keep GPU execution optional; the default `.venv` remained without Torch and its 111-test CPU suite passed with four GPU tests skipped.

## Local distributed cache experiment (T14)

The coordinator and workers are a development-only experiment. The coordinator owns each partition's current generation and the write-commit digest. Three local worker processes use the pinned `uhashring==2.5` consistent hash ring with 40 virtual nodes per worker; writes require an acknowledgement from the primary and one distinct replica. Worker records are never replayed unless the coordinator confirms their generation, version and digest. A lost acknowledgement or worker failure leaves uncommitted bytes as a safe miss. This experiment uses `FixtureProvider`, not real model inference.

Install and run the optional cluster checks and reproducible demonstration in PowerShell:

```powershell
python -m pip install -e ".[cluster]"
python -m unittest discover -s tests -p test_cluster_cache.py -v
python scripts\demo_t14_cluster.py
```

The demonstration compares primary ownership for 10,000 fixed partition IDs before and after adding a fourth worker, reports partition load skew, exercises an identical-request hit, a lost acknowledgement, a replica crash after storing a new version, stale rejoin and successful recovery, and measures serialized payload replication overhead. On Windows 11 / CPython 3.13.6 with uhashring 2.5, adding worker D remapped 2,286/10,000 partitions (22.86%); primary-load coefficient of variation was 0.0933. Recovery took 0.204 seconds to a successful worker ping. One replica stored 211 bytes for a 211-byte primary record (100% serialized-payload overhead), excluding IPC and process memory. Five fixture calls covered the fresh requests; the identical request was a hit. Lost acknowledgement, interrupted write, old generation and stale rejoin all remained misses.

This is a single-machine simulation with one coordinator. The coordinator is a single point of failure, hot partitions can concentrate work, local multiprocessing does not establish multi-host behaviour, and fixture results say nothing about real-model latency.
