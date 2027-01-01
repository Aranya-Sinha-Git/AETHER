# T17 · Local package verification

## Environment and commands

Verified on Windows 11 with CPython 3.13.6, pip 25.2, `build==1.6.1` and isolated `setuptools==80.10.2`. The package metadata requires Python `>=3.13,<3.14`. The wheel and source archive were built locally with:

```powershell
.\.venv\Scripts\python.exe -m pip install "build==1.6.1"
.\.venv\Scripts\python.exe -m build --outdir dist
```

The build produced a local version 0.1.0 wheel and source archive. Both archives are ignored by Git.

For the outside-checkout test, a new `.venv-t17` was installed from the wheel with `--no-index` and a temporary wheelhouse in `%TEMP%`. The wheelhouse held the pinned NumPy, FastAPI and HTTPX wheels plus their dependencies. From `%TEMP%`, the installed package passed `python -I -c "import aether; print(aether.__file__)"`; the import resolved to `.venv-t17\Lib\site-packages`, not the checkout. `pip check` reported no broken requirements.

## Contents and optional dependencies

The wheel has 17 Python modules, matching every `src/aether/**/*.py` file, plus the `aether-demo` and `aether-serve` console entry points. It contains no test suite, model weights, runtime cache, project evidence or private trace files. The original 44-file source archive contained the package, README, build metadata and source tests. The T18 follow-up below records the rebuilt archive.

The clean demo-extra install did not have `llama_cpp`, PyTorch, FastEmbed, ONNX Runtime or FAISS. The optional `demo` extra adds only FastAPI and HTTPX for the no-model walkthrough. The `models`, `retrieval`, `verification`, `hnsw` and `cluster` extras remain separate from the CPU base install.

## Install and runtime checks

From outside the checkout, the installed `aether-demo` command passed all seven checks: health, readiness, first exact miss, identical-request exact hit, scoped clear, fresh miss after clear and the expected provider-call count of two. It reported `fixture_only: true` and `network_or_model_used: false`. `aether-serve --help` passed without loading a model runtime.

After installing the gateway extra, the installed service command was started on loopback with a deliberately missing model path. `/health` returned 200, `/ready` returned 503 as expected, and `DELETE /admin/cache` returned 200 with zero records affected. The process was stopped after the check. No model inference was performed in T17.

The full CPU suite ran with `python -m unittest discover -s tests -q`: 125 total, 117 passed and 8 optional skips. `pip check` passed in both the development and clean wheel environments. The offline walkthrough uses an in-process ASGI transport and did not require a network connection at runtime.

## T18 source archive verification · 2027-01-01

The rebuilt source distribution has 53 files. It includes the shared test helper, the T15 evaluation runner and its three frozen synthetic inputs, and the implementation imported by the optional cluster tests. The archive contains no recorded benchmark outputs, model weights, cache databases or environments. All 17 wheel modules match the checkout.

On Windows 11 with CPython 3.13.6 and `build==1.6.1`, `python -m build` built the wheel from the source archive. In a fresh environment outside the checkout, install that wheel with `python -m pip install --only-binary=:all: "<wheel-path>[dev,compression,cluster,hnsw]"`, then run `python -m unittest discover -s tests -q` from the extracted archive. The suite passed 121 tests with four CUDA skips and zero failures. The focused CUDA suite passed 5/5 separately from the extracted archive on an RTX 4060 Laptop GPU using the existing CUDA runtime and the rebuilt package. `python -m pip check` was clean, and the installed `aether-demo` passed 7/7.

The Windows `sdist` CI job builds both distributions, installs the wheel and runs the bundled suite from the extracted archive. The source archive verified in this repair had SHA-256 `861c279536de30c895deacec140adc7c2e7d3b36a44f4bc0a8d81a76e4e7a7fe`.

## aether-local download artifacts · 2027-01-01

The local download filenames are `aether_local-0.1.0-py3-none-any.whl` and `aether_local-0.1.0.tar.gz`. Installing the rebuilt wheel in a fresh Windows 11 / CPython 3.13.6 environment and testing from the extracted source archive passed 121 tests with four CUDA skips. The installed walkthrough passed 7/7 and `python -m pip check` reported no broken requirements. The two file digests are in the rebuilt site's `SHA256SUMS.txt`.

## Distribution status

The Python distribution is `aether-local`. See the [publication checklist](PUBLICATION-CHECKLIST.md) for registry and licensing requirements.
