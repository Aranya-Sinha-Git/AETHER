# T17 · Local package verification

## Environment and commands

Verified on Windows 11 with CPython 3.13.6, pip 25.2, `build==1.6.1` and isolated `setuptools==80.10.2`. The package metadata requires Python `>=3.13,<3.14`. The wheel and source archive were built locally with:

```powershell
.\.venv\Scripts\python.exe -m pip install "build==1.6.1"
.\.venv\Scripts\python.exe -m build --outdir dist
```

Artifacts: `aether_local_experiment-0.1.0-py3-none-any.whl` and `aether_local_experiment-0.1.0.tar.gz`. They are ignored local build outputs; neither was committed or uploaded.

For the outside-checkout test, a new `.venv-t17` was installed from the wheel with `--no-index` and a temporary wheelhouse in `%TEMP%`. The wheelhouse held the pinned NumPy, FastAPI and HTTPX wheels plus their dependencies. From `%TEMP%`, the installed package passed `python -I -c "import aether; print(aether.__file__)"`; the import resolved to `.venv-t17\Lib\site-packages`, not the checkout. `pip check` reported no broken requirements.

## Contents and optional dependencies

The wheel has 17 Python modules, matching every `src/aether/**/*.py` file, plus the `aether-demo` and `aether-serve` console entry points. It contains no test suite, model weights, runtime cache, project evidence or private trace files. The 44-file source archive contains the package, README, build metadata and source tests; it contains no `project/`, `docs/`, model weights, cache database or environment directory.

The clean demo-extra install did not have `llama_cpp`, PyTorch, FastEmbed, ONNX Runtime or FAISS. The optional `demo` extra adds only FastAPI and HTTPX for the no-model walkthrough. The `models`, `retrieval`, `verification`, `hnsw` and `cluster` extras remain separate from the CPU base install.

## Install and runtime checks

From outside the checkout, the installed `aether-demo` command passed all seven checks: health, readiness, first exact miss, identical-request exact hit, scoped clear, fresh miss after clear and the expected provider-call count of two. It reported `fixture_only: true` and `network_or_model_used: false`. `aether-serve --help` passed without loading a model runtime.

After installing the gateway extra, the installed service command was started on loopback with a deliberately missing model path. `/health` returned 200, `/ready` returned 503 as expected, and `DELETE /admin/cache` returned 200 with zero records affected. The process was stopped after the check. No model inference was performed in T17.

The full CPU suite ran with `python -m unittest discover -s tests -q`: 125 total, 117 passed and 8 optional skips. `pip check` passed in both the development and clean wheel environments. The offline walkthrough uses an in-process ASGI transport and did not require a network connection at runtime.

## Distribution status

The PyPI JSON lookup for `aether-local-experiment` returned 404 on 2026-12-31. The name remains provisional and unreserved; the lookup does not reserve the name. No registry upload or publication occurred. The repository currently has no license file, so package publication remains blocked until the owner selects and supplies a project license. Third-party model weights remain outside the wheel and repository.
