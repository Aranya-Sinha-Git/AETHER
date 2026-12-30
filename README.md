# AETHER

**How much local inference can a documentation assistant avoid while still answering from the right user, source version and evidence?** AETHER is a CPU-first middleware experiment built to measure that trade-off. It combines scoped exact caching with conservative semantic verification and evidence compression, then records where those mechanisms save work and where they harm answer quality.

## Try the offline walkthrough

The clean CPU walkthrough uses a deterministic fixture. It needs Python 3.13 and does not download a model or make a network request:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[demo]"
.\.venv\Scripts\aether-demo.exe
```

The command checks health and readiness, a first exact miss, a repeated exact hit, scoped cache clearing, a fresh miss after invalidation, and the provider-call count. It is an installation smoke demonstration, not model output or answer-quality evidence. The wheel workflow is recorded in [T17 packaging evidence](docs/T17-PACKAGING.md).

The [saved interactive replay](demo/index.html) opens locally in a browser. It compares selected scenarios and displays saved cache decisions, source passages, prompt tokens, latency and answer checks. It is synthetic replay data and has no live inference backend or hosted URL.

## What the evaluation found

T15 ran six configurations against five matched synthetic workloads for 1,620 observations, with three measured repeats and zero HTTP errors. The independently authored dataset was small and synthetic; the original Cedar holdout was excluded. The frozen semantic policy approved **zero semantic hits**. Compression reduced generated prompt tokens by **71.9–76.1%**, while exact-match family accuracy fell on two workloads: from 7/20 to 6/20 on mostly unique questions and from 3/5 to 1/5 on paraphrase-heavy questions. A separate instrumentation repeat measured 2,238.3 MiB peak working set; its observations were not pooled with the primary evaluation.

Those results are the point of the experiment: fewer tokens and fewer provider calls are useful only when the answer remains correct. The small family counts do not support a general quality estimate. See the [full protocol and results](docs/T15-EVALUATION.md), [raw primary evidence](project/t15-evaluation-evidence.json), [separate memory repeat](project/t15-memory-repeat-evidence.json), and [local replay](demo/index.html). Do not tune thresholds against this blind dataset.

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

The diagram shows the T10 experimental request path. The packaged `aether-serve` command is narrower: it exposes a loopback gateway with exact caching. Semantic verification and compression require the separately configured T10 integration.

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
- HNSW, CUDA similarity and distributed cache work are optional experiments. The distributed cache used local processes and one coordinator, not a multi-host deployment.
- The verified support boundary is Windows 11 with CPython 3.13.6. Other operating systems and Python versions are unverified; see [the support matrix](docs/SUPPORT.md).
- No hosted demo, package upload or application link exists. The repository has no project license, so publication is blocked pending the owner's license choice.

## Project links

- [T15 evaluation report](docs/T15-EVALUATION.md)
- [Interactive local replay](demo/index.html)
- [Installation and developer guide](docs/DEVELOPMENT.md)
- [Support matrix](docs/SUPPORT.md)
- [Contribution guide](CONTRIBUTING.md)
- [Third-party dependency inventory](THIRD-PARTY-NOTICES.md)
- [Changelog](CHANGELOG.md)
- [Application summary draft](docs/APPLICATION-SUMMARY.md)
- [Recording outline](docs/T18-RECORDING-OUTLINE.md)
- [Final audit and Gate 4 report](docs/FINAL-AUDIT.md)
- [Publication checklist](docs/PUBLICATION-CHECKLIST.md)
- [Project status](project/STATUS.md)
