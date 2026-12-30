# Support and verification matrix

This matrix separates the environment that was tested from configurations that only have optional code paths. “Unverified” means the project has no reproduced result for that environment.

| Area | Environment | Status | Evidence and boundary |
| --- | --- | --- | --- |
| Base package and fixture CLI | Windows 11, CPython 3.13.6, CPU | Verified | T17 wheel installed offline outside the checkout; `aether-demo` passed 7/7; `pip check` clean. |
| Gateway and exact cache | Windows 11, CPython 3.13.6, loopback | Verified | T17 service smoke: health 200, missing-model readiness 503, cache clear 200. T17 service uses exact cache only. |
| Real local model | Windows 11, CPython 3.13.6, Ryzen 7 7840HS, 16 GiB RAM, Qwen2.5-1.5B quantized GGUF, llama-cpp-python 0.3.38, CPU | Verified for curated demos and T15 run | Model file is downloaded separately and is not in the package. The evaluation is one small synthetic corpus, not a general quality estimate. |
| Retrieval and verification | Same Windows host, pinned MiniLM and DeBERTa ONNX artifacts | Verified in T07–T10 and T15 | T15 approved zero semantic hits; keep the conservative thresholds unchanged for that dataset. |
| Compression | Same Windows host, BM25S and pinned local tokenizer | Verified as an experiment | T15 saved 71.9–76.1% prompt tokens and lost exact-match family accuracy on two workloads. |
| HNSW | Windows 11, CPython 3.13.6, FAISS CPU 1.16.1 | Optional experiment verified | Synthetic vector sweeps; no measured operating point combined at least 0.95 recall with lower P95 than exact search. Not used for authorization. |
| CUDA similarity | Windows 11, RTX 4060 Laptop, CUDA 13.5, isolated PyTorch environment | Optional experiment verified | T13 numerical parity and fixed-seed synthetic timing only. GPU inference is not part of T15. |
| Distributed cache | Windows 11, local worker processes and one coordinator | Optional experiment verified | T14 is a single-machine simulation. Multi-host behavior and coordinator failure are unverified. |
| Linux and macOS | Any version | Unverified | No acceptance run is recorded. |
| Other Python versions | Python below 3.13 or 3.14 and later | Unsupported by package metadata or unverified | `pyproject.toml` currently requires `>=3.13,<3.14`. |

## Installation boundary

The base install pins NumPy and does not install CUDA or model weights. The `demo` extra is for the deterministic in-process walkthrough. Gateway, model, retrieval, verification, compression, HNSW and cluster dependencies are separate extras. See [the install guide](DEVELOPMENT.md) and [T17 packaging record](T17-PACKAGING.md).

## Reporting a support issue

Please include the operating system, Python version, install command, selected extras and sanitized error text. Do not attach credentials, private prompts, customer documents, cache databases or model weights. Use the issue forms in the repository; report evaluation problems separately from installation problems.
