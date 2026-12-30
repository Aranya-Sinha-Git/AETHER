# Third-party dependency inventory

AETHER does not vendor the dependencies listed below. This inventory records direct package pins from `pyproject.toml`; it is not a complete license review or a substitute for any upstream notice. Transitive dependencies and separately downloaded model artifacts must be reviewed before release.

The license column reflects the upstream PyPI metadata for the pinned version checked on 2026-12-31. A missing license field or classifier is marked for review instead of inferred. Upstream metadata can change; verify the exact release artifacts and their included license files before redistribution.

| Distribution | Pinned version | AETHER extra | PyPI license metadata | Upstream project |
| --- | --- | --- | --- | --- |
| NumPy | 2.6.0 | base | Not declared; review upstream | [numpy.org](https://numpy.org) |
| FastAPI | 0.170.1 | gateway, demo, dev | Not declared; review upstream | [fastapi/fastapi](https://github.com/fastapi/fastapi) |
| Uvicorn | 0.58.0 | gateway, dev | Not declared; review upstream | [Kludex/uvicorn](https://github.com/Kludex/uvicorn) |
| HTTPX | 0.29.0 | demo, dev | BSD license classifier | [encode/httpx](https://github.com/encode/httpx) |
| OpenAI Python SDK | 3.76.1 | dev | Apache license classifier | [openai/openai-python](https://github.com/openai/openai-python) |
| llama-cpp-python | 0.3.38 | models | MIT | [abetlen/llama-cpp-python](https://github.com/abetlen/llama-cpp-python) |
| FastEmbed | 0.10.0 | retrieval | Not declared; review upstream | [qdrant/fastembed](https://github.com/qdrant/fastembed) |
| Tokenizers | 0.23.3 | retrieval, verification | Apache license classifier | [huggingface/tokenizers](https://github.com/huggingface/tokenizers) |
| ONNX Runtime | 1.32.0 | verification | MIT | [microsoft/onnxruntime](https://github.com/microsoft/onnxruntime) |
| BM25S | 0.3.18 | compression | MIT license classifier | [xhluca/bm25s](https://github.com/xhluca/bm25s) |
| FAISS CPU | 1.16.1 | hnsw | Not declared; review upstream | [facebookresearch/faiss](https://github.com/facebookresearch/faiss) |
| uhashring | 2.5 | cluster | BSD license classifier | [ultrabug/uhashring](https://github.com/ultrabug/uhashring) |

The pinned package versions and extras are defined in [pyproject.toml](pyproject.toml). The wheel inventory in [T17 packaging evidence](docs/T17-PACKAGING.md) confirms that model weights, evaluation records, caches and tests are not in the wheel. The T10/T15 model and encoder artifacts are downloaded separately; their licenses and redistribution rights are outside this dependency table.

## Release review still required

- Resolve every `review upstream` entry against the exact pinned source or wheel and include required notices if distributing those artifacts.
- Inspect the complete transitive dependency graph for each release extra.
- Check model, tokenizer and dataset terms separately from Python package licenses.
- Add the project's own `LICENSE` only after the owner selects it.

No license choice is implied by this inventory. Package publication is blocked until the owner completes these decisions.
