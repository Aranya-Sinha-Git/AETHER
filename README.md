# AETHER

AETHER is Python middleware that routes documentation questions. In the local integrated flow, it returns a saved answer only when the user, document version, request settings and answer checks show that reuse is safe; otherwise it sends the question to inference. That flow can also select supporting passages to shorten prompts. The packaged `aether-serve` gateway currently provides exact caching; its hosted-provider mode bypasses caching and compression.

## Connect an online model

Install `.[gateway]`, then configure the provider, a model ID available to your account, its API key, and a separate key for the AETHER gateway. For example, in PowerShell:

```powershell
$env:AETHER_API_KEY = '<your gateway key>'
$env:AETHER_PROVIDER = 'openai' # also: anthropic or gemini
$env:AETHER_PROVIDER_MODEL = '<provider model ID>'
$env:OPENAI_API_KEY = '<your OpenAI API key>' # ANTHROPIC_API_KEY or GEMINI_API_KEY for those providers
aether-serve
```

Send a text-only OpenAI-compatible chat completion to `http://127.0.0.1:8000/v1/chat/completions`, using the gateway key as the bearer token and the configured model ID in the request. AETHER supports one user message and an optional system message; streaming, tools and multi-turn conversations are unavailable. Provider API access requires a provider account and may incur charges; ChatGPT or Claude subscriptions do not themselves configure API access. The prompt is sent to the selected provider. `/ready` checks configuration, not credentials or connectivity. Hosted responses bypass AETHER caching and compression until provider identity and exact token counting are reviewed. Provider-specific model settings may be rejected by the upstream API. The packaged website is a recorded demo, not a provider connection interface.

## Try the offline walkthrough

The clean CPU walkthrough uses a deterministic fixture. It needs Python 3.13 and does not download a model or make a network request:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[demo]"
.\.venv\Scripts\aether-demo.exe
```

The walkthrough shows an initial cache miss, an identical question served from cache, and a fresh answer after clearing the cache. It also reports service health and provider calls. For a downloadable wheel, see the [installation page](https://aether-1000.netlify.app/#install).

The recorded replay shows cache decisions, source passages, prompt tokens, latency and answer checks for selected requests. Open the [interactive demo](https://aether-1000.netlify.app/demo) or the [offline replay](demo/index.html).

## What the evaluation found

T15 ran six configurations against five matched synthetic workloads for 1,620 observations, with three measured repeats and zero HTTP errors. The independently authored dataset was small and synthetic; the original Cedar holdout was excluded. The frozen semantic policy approved **zero semantic hits**. Compression reduced generated prompt tokens by **71.9–76.1%**, while exact-match family accuracy fell on two workloads: from 7/20 to 6/20 on mostly unique questions and from 3/5 to 1/5 on paraphrase-heavy questions. A separate instrumentation repeat measured 2,238.3 MiB peak working set; its observations were not pooled with the primary evaluation.

Those results show the trade-off: fewer tokens and fewer provider calls are useful only when the answer remains correct. The small family counts do not support a general quality estimate. See the [full protocol and results](docs/T15-EVALUATION.md), [raw primary evidence](project/t15-evaluation-evidence.json), [separate memory repeat](project/t15-memory-repeat-evidence.json), and [local replay](demo/index.html). Do not tune thresholds against this blind dataset.

| T15 result | Observation |
| --- | ---: |
| Request observations | 1,620 |
| Configurations / workloads | 6 / 5 |
| HTTP errors | 0 |
| Approved semantic hits | 0 |
| Prompt-token reduction with compression | 71.9–76.1% |
| Workloads with lower exact-match family accuracy after compression | 2 |
| Peak process working set, separate repeat | 2,238.3 MiB |

## Architecture

The diagram shows the T10 integrated request path. The packaged `aether-serve` command is narrower: it exposes a loopback gateway with exact caching. Semantic verification and compression require the separately configured T10 integration.

```mermaid
flowchart LR
    C[Client] --> G[Loopback API gateway]
    G --> S[Scope and source-version identity]
    S --> E[Exact SQLite cache]
    E -->|miss| R[Retrieve candidate passages]
    R --> V[Protected-fact and NLI verification]
    V -->|approved reuse| O
    V -->|miss or uncertain| X[Evidence compression and tokenizer recount]
    X --> L[Local llama.cpp model]
    L --> E
    E --> O[Answer, cache reason and usage]
    G --> O
```

Each cache decision is tied to server-owned identity, source content and generation settings. Similarity nominates a candidate; it cannot authorize reuse by itself. When evidence cannot be compared confidently, the request goes to fresh inference. T15 found that this conservative policy produced no semantic hits on its paraphrase opportunities. Compression can reduce prompt size, but T15 also measured answer-quality regressions.

## Reproduce the main checks

On the verified Windows CPU environment, install development dependencies and run the CPU suite:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[dev,compression]"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

For the complete T10 local-model walkthrough, model and tokenizer setup, and exact reproduction commands, follow [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). The T15 report records its frozen manifest, model/runtime revisions, dataset and evidence digests, workload counts, raw results and known failures. Its run used one Windows CPU machine and one quantized model; its repeat count does not increase the number of independent examples.

## Scope and limitations

- The blind evaluation corpus is synthetic, has 20 rule families, and has not had human review.
- The frozen semantic verifier approved no paraphrase reuse in T15. Broader semantic coverage is unproven.
- Compression saved tokens but reduced exact-match family accuracy in two T15 workloads.
- Correct cache behavior cannot correct an incorrect fresh model answer; T15 includes quantity and negation failures.
- The 2,238.3 MiB memory result came from a separate run on one Windows laptop.
- HNSW, CUDA similarity and distributed cache are optional components. The distributed cache used local processes and one coordinator, not a multi-host deployment.
- The verified support boundary is Windows 11 with CPython 3.13.6. Other operating systems and Python versions are unverified; see [the support matrix](docs/SUPPORT.md).

## Project links

- [T15 evaluation report](docs/T15-EVALUATION.md)
- [Interactive demo](https://aether-1000.netlify.app/demo)
- [Installation and developer guide](docs/DEVELOPMENT.md)
- [Support matrix](docs/SUPPORT.md)
- [Contribution guide](CONTRIBUTING.md)
- [Third-party dependency inventory](THIRD-PARTY-NOTICES.md)
- [Changelog](CHANGELOG.md)
- [Application summary](docs/APPLICATION-SUMMARY.md)
- [Recording outline](docs/T18-RECORDING-OUTLINE.md)
- [Final audit and Gate 4 report](docs/FINAL-AUDIT.md)
- [Publication checklist](docs/PUBLICATION-CHECKLIST.md)
- [Project status](project/STATUS.md)
